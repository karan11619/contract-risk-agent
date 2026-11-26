"""
baseline.py - a simple rule-based reviewer with NO AI.

Why have this?
  1. Demo mode: the app works even before you have an API key.
  2. Evaluation: comparing the AI agent against a simple baseline shows whether
     the AI actually adds value. This comparison is a key result for your report.
  3. Fallback: if the AI fails on one clause, the agent uses this instead.

It finds clauses with keyword search and judges risk with regular expressions
("patterns") listed in the playbook. It cannot understand meaning or context.
"""
import re

from .document import split_into_sections
from .playbook import load_playbook
from .report import overall_risk
from .tools import ContractTools

MIN_SCORE = 2.0


def _best_sentence(text, patterns):
    sentences = [s for s in re.split(r"(?<=[.;])\s+|\n", text) if not s.strip().isupper()] or [text]
    for p in patterns:
        for s in sentences:
            if re.search(p, s, re.I) and len(s.strip()) > 15:
                return s.strip()
    return sentences[0].strip()


def baseline_finding(tools, clause):
    hits = tools.search_contract(" ".join(clause["search_queries"]), top_k=1)["results"]
    base = {"clause_type": clause["id"], "status": "not_found", "risk": "none", "section_id": "",
            "excerpt": "", "reason": "No matching clause found by keyword search.", "suggestion": ""}
    if not hits or hits[0]["score"] < MIN_SCORE:
        return base
    section = tools.by_id[hits[0]["section_id"]]
    text = section["text"]
    if not any(re.search(p, text, re.I) for p in clause["detect_patterns"]):
        return base
    risk, matched = "low", None
    for level in ("high", "medium"):
        for p in clause.get(f"{level}_patterns", []):
            if re.search(p, text, re.I):
                risk, matched = level, p
                break
        if matched:
            break
    excerpt = _best_sentence(text, [matched] if matched else clause["detect_patterns"])
    reason = (f"Matched risk pattern '{matched}'." if matched else "No risk patterns matched.")
    return {**base, "status": "found", "risk": risk, "section_id": section["id"], "excerpt": excerpt,
            "reason": reason, "suggestion": "Review this clause." if risk != "low" else ""}


def run_baseline(contract_text, reviewing_for=""):
    playbook = load_playbook()
    sections = split_into_sections(contract_text)
    tools = ContractTools(sections, playbook)
    findings = [dict(baseline_finding(tools, c), name=c["name"]) for c in playbook]
    flagged = [f["name"] for f in findings if f["risk"] in ("high", "medium")]
    return {
        "mode": "Demo (rule-based, no AI)",
        "info": {"contract_type": "Contract", "parties": [], "reviewing_for": reviewing_for or "the signing party"},
        "sections": sections,
        "findings": findings,
        "summary": "Rule-based scan (no AI). Clauses flagged for attention: " + (", ".join(flagged) or "none") + ".",
        "overall_risk": overall_risk(findings),
        "usage": {"model": "none", "llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0},
        "trace": [{"kind": "info", "text": "Keyword search + pattern rules, no AI model used."}],
    }
