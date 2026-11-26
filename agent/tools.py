"""
tools.py - the agent's "hands".

The AI model cannot read files or remember results by itself. Instead we give it
tools: small Python functions it can ask us to run. The model replies with
"please call search_contract with query='termination'", our code runs the
function, and we send the result back. That back-and-forth IS the agent loop.
"""
import difflib
import json
import re

from .retriever import SectionRetriever


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\"'“”‘’]", "", text)).strip().lower()


class ContractTools:
    def __init__(self, sections, playbook):
        self.sections = sections
        self.by_id = {s["id"]: s for s in sections}
        self.retriever = SectionRetriever(sections)
        self.playbook = playbook
        self.findings = {}  # clause_type id -> finding dict
        self.full_text_norm = _normalise(" ".join(s["text"] for s in sections))

    # ------------------------------------------------------------------ tools
    def search_contract(self, query: str, top_k: int = 3):
        hits = self.retriever.search(query, top_k=min(int(top_k or 3), 5))
        if not hits:
            return {"results": [], "note": "No matching sections. Try different words."}
        return {
            "results": [
                {"section_id": s["id"], "title": s["title"], "text": s["text"][:900], "score": round(sc, 2)}
                for s, sc in hits
            ]
        }

    def read_section(self, section_id: str):
        s = self.by_id.get(str(section_id).strip().upper())
        if not s:
            return {"error": f"Unknown section_id {section_id}. Valid ids: C1..C{len(self.sections)}"}
        return {"section_id": s["id"], "title": s["title"], "text": s["text"]}

    def excerpt_is_real(self, excerpt: str) -> bool:
        """Guardrail against hallucination: the quote must really be in the contract."""
        e = _normalise(excerpt)
        if len(e) < 8:
            return False
        if e in self.full_text_norm:
            return True
        # allow small differences (PDF line breaks, a changed comma...)
        matcher = difflib.SequenceMatcher(None, self.full_text_norm, e, autojunk=False)
        block = matcher.find_longest_match(0, len(self.full_text_norm), 0, len(e))
        return block.size >= 0.8 * len(e)

    def record_finding(self, clause_type, status, risk="none", section_id="", excerpt="", reason="", suggestion=""):
        valid_types = {c["id"] for c in self.playbook}
        if clause_type not in valid_types:
            return {"error": f"clause_type must be one of {sorted(valid_types)}"}
        status = str(status).lower()
        risk = str(risk).lower()
        if status not in ("found", "not_found"):
            return {"error": "status must be 'found' or 'not_found'"}
        if status == "found":
            if risk not in ("low", "medium", "high"):
                return {"error": "For a found clause, risk must be low, medium or high."}
            if not self.excerpt_is_real(excerpt):
                return {
                    "error": "The excerpt is not an exact quote from the contract. "
                    "Copy the words exactly from a search result or read_section, then call record_finding again."
                }
        else:
            risk, excerpt, section_id = "none", "", ""
        self.findings[clause_type] = {
            "clause_type": clause_type,
            "status": status,
            "risk": risk,
            "section_id": section_id,
            "excerpt": excerpt.strip(),
            "reason": reason.strip(),
            "suggestion": suggestion.strip(),
        }
        return {"ok": True, "recorded": clause_type}

    # ------------------------------------------------- description for the AI
    SCHEMAS = [
        {
            "type": "function",
            "function": {
                "name": "search_contract",
                "description": "Keyword search over the contract. Returns the best-matching sections with their ids.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Words to search for, e.g. 'termination notice days'"},
                        "top_k": {"type": "integer", "description": "How many sections to return (1-5)"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_section",
                "description": "Read the full text of one contract section by its id, e.g. 'C5'.",
                "parameters": {
                    "type": "object",
                    "properties": {"section_id": {"type": "string"}},
                    "required": ["section_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "record_finding",
                "description": "Save your final conclusion for the clause type you were asked to check. Call this exactly once.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "clause_type": {"type": "string"},
                        "status": {"type": "string", "enum": ["found", "not_found"]},
                        "risk": {"type": "string", "enum": ["low", "medium", "high", "none"]},
                        "section_id": {"type": "string", "description": "Section id where the clause is, e.g. 'C5'"},
                        "excerpt": {"type": "string", "description": "The key sentence, copied word-for-word from the contract"},
                        "reason": {"type": "string", "description": "1-2 sentences: why this risk level, citing the playbook rule"},
                        "suggestion": {"type": "string", "description": "What to ask the other party to change (empty if low risk)"},
                    },
                    "required": ["clause_type", "status", "risk", "excerpt", "reason"],
                },
            },
        },
    ]

    def run_tool(self, name: str, arguments_json: str) -> str:
        """Execute a tool the model asked for and return the result as JSON text."""
        try:
            args = json.loads(arguments_json or "{}")
        except json.JSONDecodeError:
            return json.dumps({"error": "Arguments were not valid JSON."})
        func = {
            "search_contract": self.search_contract,
            "read_section": self.read_section,
            "record_finding": self.record_finding,
        }.get(name)
        if func is None:
            return json.dumps({"error": f"Unknown tool {name}"})
        try:
            return json.dumps(func(**args))
        except TypeError as e:
            return json.dumps({"error": f"Bad arguments: {e}"})
