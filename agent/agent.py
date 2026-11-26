"""
agent.py - the agent itself: the loop that thinks, uses tools and decides.

How a review runs (this is the "agentic workflow"):

  Step 1  UNDERSTAND  - one LLM call reads the start of the contract and works out
                        the contract type and the parties.
  Step 2  PLAN        - the playbook gives a checklist of clause types to check.
  Step 3  INVESTIGATE - for EACH clause type a small worker loop runs:
                          think -> call a tool (search / read) -> look at result -> ...
                          -> call record_finding with an exact quote + risk level.
                        A guardrail rejects quotes that are not really in the contract.
  Step 4  SUMMARISE   - one LLM call writes an executive summary of all findings.
  Step 5  HUMAN REVIEW - happens in the app: a person accepts / rejects each finding
                        before the final report is produced (human-in-the-loop).
"""
import json

from .baseline import baseline_finding
from .document import split_into_sections
from .playbook import load_playbook
from .report import overall_risk
from .tools import ContractTools

MAX_WORKER_STEPS = 5


def _assistant_dict(msg):
    """Convert the model's reply into a plain dict we can send back next turn."""
    # When the model calls tools its text content may be empty; send null in that case (API standard)
    d = {"role": "assistant", "content": msg.content or (None if msg.tool_calls else "")}
    if msg.tool_calls:
        d["tool_calls"] = [
            {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in msg.tool_calls
        ]
    return d


def _parse_json(text):
    text = (text or "").strip()
    if "```" in text:
        text = text.split("```")[1].removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1]) if start >= 0 else {}


class ContractReviewAgent:
    def __init__(self, llm, on_event=None):
        self.llm = llm
        self.playbook = load_playbook()
        self.on_event = on_event or (lambda kind, text: None)
        self.trace = []

    def log(self, kind, text):
        self.trace.append({"kind": kind, "text": text})
        self.on_event(kind, text)

    # ---------------------------------------------------------------- step 1
    def understand(self, contract_text, reviewing_for):
        self.log("step", "Step 1 - Understanding the contract")
        prompt = (
            "Read the start of this contract and reply with JSON only, like "
            '{"contract_type": "...", "parties": ["...", "..."], "reviewing_for": "..."}. '
            f'The user says we are reviewing for: "{reviewing_for or "not specified"}". '
            "If not specified, choose the party with less bargaining power (customer, client, contractor or subscriber).\n\n"
            + contract_text[:2500]
        )
        try:
            msg = self.llm.chat([{"role": "user", "content": prompt}])
            info = _parse_json(msg.content)
        except Exception as e:  # keep going even if this optional step fails
            self.log("warn", f"Could not parse contract overview ({e}); continuing.")
            info = {}
        info.setdefault("contract_type", "Contract")
        info.setdefault("parties", [])
        info["reviewing_for"] = info.get("reviewing_for") or reviewing_for or "the signing party"
        self.log("info", f"{info['contract_type']} - reviewing for: {info['reviewing_for']}")
        return info

    # ---------------------------------------------------------------- step 3
    def investigate(self, tools, clause, reviewing_for):
        name = clause["name"]
        self.log("step", f"Checking: {name}")
        rules = "\n".join(f"- {lvl.upper()}: {txt}" for lvl, txt in clause["risk_rules"].items())
        hits = tools.search_contract(" ".join(clause["search_queries"]), top_k=3)["results"]
        context = "\n\n".join(f"[{h['section_id']}] {h['text']}" for h in hits) or "(no matches found)"
        messages = [
            {
                "role": "system",
                "content": (
                    f"You are a careful contract-review assistant working for {reviewing_for}. "
                    "Judge every clause from their point of view. Never invent contract text."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Check ONE clause type: {name} (clause_type id: '{clause['id']}').\n"
                    f"Question: {clause['question']}\n\nRisk rules from our playbook:\n{rules}\n\n"
                    f"Sections that a first search found:\n{context}\n\n"
                    "If you need more context, call search_contract or read_section. "
                    "When you are sure, call record_finding once. The excerpt must be copied word-for-word. "
                    "If the contract has no such clause, use status 'not_found' and risk 'none'."
                ),
            },
        ]
        for step in range(MAX_WORKER_STEPS):
            try:
                msg = self.llm.chat(messages, tools=ContractTools.SCHEMAS)
            except Exception as e:
                self.log("warn", f"Model error on {name}: {str(e)[:150]}")
                if step == 0:
                    continue
                break
            messages.append(_assistant_dict(msg))
            if not msg.tool_calls:
                messages.append({"role": "user", "content": "Please call record_finding now with your conclusion."})
                continue
            for tc in msg.tool_calls:
                args_preview = tc.function.arguments[:120]
                self.log("tool", f"{tc.function.name}({args_preview})")
                result = tools.run_tool(tc.function.name, tc.function.arguments)
                if '"error"' in result:
                    self.log("warn", f"Tool said: {json.loads(result)['error'][:150]}")
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
            if clause["id"] in tools.findings:
                f = tools.findings[clause["id"]]
                self.log("finding", f"{name}: {f['status']}, risk {f['risk']}")
                return
        # The model did not finish -> fall back to the simple rule-based check, clearly labelled
        self.log("warn", f"{name}: AI did not finish, using rule-based fallback")
        f = baseline_finding(tools, clause)
        f["reason"] = "[Fallback - rule-based] " + f["reason"]
        tools.findings[clause["id"]] = f

    # ---------------------------------------------------------------- step 4
    def summarise(self, findings, info):
        self.log("step", "Step 4 - Writing the executive summary")
        flagged = [f for f in findings if f["risk"] in ("high", "medium")]
        prompt = (
            f"Write a 4-6 sentence executive summary of this contract review for {info['reviewing_for']}. "
            "Plain English, no legal jargon, mention the most serious risks first and what to negotiate. "
            "Do not add facts that are not in the findings.\n\n" + json.dumps(flagged or findings, indent=1)
        )
        try:
            return self.llm.chat([{"role": "user", "content": prompt}], temperature=0.2).content.strip()
        except Exception as e:
            self.log("warn", f"Summary failed ({e}); using a template.")
            return f"{len(flagged)} clause(s) need attention: " + ", ".join(f["name"] for f in flagged)

    # ------------------------------------------------------------- run it all
    def run(self, contract_text, reviewing_for=""):
        sections = split_into_sections(contract_text)
        tools = ContractTools(sections, self.playbook)
        info = self.understand(contract_text, reviewing_for)
        self.log("step", f"Step 2 - Plan: check {len(self.playbook)} clause types from the playbook")
        self.log("step", "Step 3 - Investigating each clause")
        for clause in self.playbook:
            self.investigate(tools, clause, info["reviewing_for"])
        findings = [dict(tools.findings[c["id"]], name=c["name"]) for c in self.playbook]
        summary = self.summarise(findings, info)
        self.log("done", "Review complete")
        return {
            "mode": "AI agent",
            "info": info,
            "sections": sections,
            "findings": findings,
            "summary": summary,
            "overall_risk": overall_risk(findings),
            "usage": self.llm.usage(),
            "trace": self.trace,
        }
