"""report.py - overall risk score and the final Markdown report."""
from datetime import date

RISK_ICON = {"high": "🔴 High", "medium": "🟠 Medium", "low": "🟢 Low", "none": "⚪ Not present"}


def overall_risk(findings):
    highs = sum(f["risk"] == "high" for f in findings)
    mediums = sum(f["risk"] == "medium" for f in findings)
    if highs >= 2:
        return "High"
    if highs == 1 or mediums >= 2:
        return "Medium"
    return "Low"


def build_report(result, decisions, contract_name):
    """decisions: {clause_type: {"decision": "Accept"/"Reject", "note": str}} from the human reviewer."""
    accepted = [f for f in result["findings"] if decisions.get(f["clause_type"], {}).get("decision") != "Reject"]
    lines = [
        f"# Contract Risk Review: {contract_name}",
        "",
        f"- **Date:** {date.today().isoformat()}",
        f"- **Contract type:** {result['info'].get('contract_type', '')}",
        f"- **Reviewed for:** {result['info'].get('reviewing_for', '')}",
        f"- **Overall risk (after human review):** {overall_risk(accepted)}",
        f"- **Reviewed by:** {result['mode']} + human reviewer",
        "",
        "## Executive summary",
        "",
        result["summary"],
        "",
        "## Findings",
        "",
        "| Clause | Risk | Section | Reviewer decision |",
        "|---|---|---|---|",
    ]
    for f in result["findings"]:
        d = decisions.get(f["clause_type"], {})
        lines.append(f"| {f['name']} | {RISK_ICON[f['risk']]} | {f['section_id'] or '-'} | {d.get('decision', 'Accept')} |")
    lines += ["", "## Details", ""]
    for f in result["findings"]:
        d = decisions.get(f["clause_type"], {})
        lines += [f"### {f['name']} - {RISK_ICON[f['risk']]}", ""]
        if f["excerpt"]:
            lines += [f"> {f['excerpt']}", ""]
        lines += [f"**Why:** {f['reason']}", ""]
        if f.get("suggestion"):
            lines += [f"**Suggested change:** {f['suggestion']}", ""]
        lines += [f"**Reviewer decision:** {d.get('decision', 'Accept')}"]
        if d.get("note"):
            lines += [f" - note: {d['note']}"]
        lines += [""]
    lines += ["---", "*This report was produced by an AI agent and checked by a human. It is not legal advice.*"]
    return "\n".join(lines)
