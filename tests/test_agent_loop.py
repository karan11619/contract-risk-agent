"""
Offline test of the agent loop using a FAKE model (no API key, no internet).
The fake model behaves like a real one: it searches, sometimes invents a quote
(the guardrail must reject it), sometimes forgets to call a tool, then records a finding.

Run:  python -m pytest tests -q      (or simply: python tests/test_agent_loop.py)
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.agent import ContractReviewAgent  # noqa: E402
from agent.report import build_report  # noqa: E402

SAMPLE = (Path(__file__).resolve().parent.parent / "data/samples/3_freelance_developer_agreement.txt").read_text()


def call(name, args, i):
    return NS(id=f"call_{i}", function=NS(name=name, arguments=json.dumps(args)))


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None, temperature=0):
        self.calls += 1
        if not tools:  # understand / summarise steps
            if "JSON" in messages[-1]["content"]:
                return NS(content='{"contract_type": "Contractor agreement", "parties": ["Company", "Contractor"], "reviewing_for": "Contractor"}', tool_calls=None)
            return NS(content="Summary: several high-risk clauses.", tool_calls=None)
        task = messages[1]["content"]
        clause_id = task.split("clause_type id: '")[1].split("'")[0]
        n_assistant = sum(m["role"] == "assistant" for m in messages)
        if clause_id == "auto_renewal":
            return NS(content=None, tool_calls=[call("record_finding", {"clause_type": "auto_renewal", "status": "not_found", "risk": "none", "excerpt": "", "reason": "No renewal clause."}, 1)])
        if clause_id == "non_compete" and n_assistant == 0:
            return NS(content="I think it is high risk.", tool_calls=None)  # forgot to call a tool
        if clause_id == "termination" and n_assistant == 0:
            return NS(content=None, tool_calls=[call("search_contract", {"query": "terminate notice"}, 2)])
        if clause_id == "termination" and n_assistant == 1:
            # invented quote -> guardrail must reject
            return NS(content=None, tool_calls=[call("record_finding", {"clause_type": "termination", "status": "found", "risk": "high", "section_id": "C5", "excerpt": "Company can fire the contractor whenever it likes.", "reason": "x"}, 3)])
        if clause_id == "ip_ownership":
            return NS(content=None, tool_calls=[call("does_not_exist", {}, 9)])  # never finishes -> fallback
        # default: quote the first sentence of the top search hit
        hit = json.loads(json.dumps(task)).split("] ", 1)[1].split("\n")[0]
        return NS(content=None, tool_calls=[call("record_finding", {"clause_type": clause_id, "status": "found", "risk": "high", "section_id": "C1", "excerpt": hit, "reason": "test"}, 4)])

    def usage(self):
        return {"model": "fake", "llm_calls": self.calls, "prompt_tokens": 0, "completion_tokens": 0}


def test_agent_loop():
    events = []
    result = ContractReviewAgent(FakeLLM(), on_event=lambda k, t: events.append((k, t))).run(SAMPLE, "Contractor")
    f = {x["clause_type"]: x for x in result["findings"]}
    assert len(f) == 8
    assert f["auto_renewal"]["status"] == "not_found"
    assert any("not an exact quote" in t for _, t in events), "guardrail should reject invented quote"
    assert f["termination"]["excerpt"] and "fire the contractor" not in f["termination"]["excerpt"]
    assert f["ip_ownership"]["reason"].startswith("[Fallback")
    assert f["non_compete"]["status"] == "found"  # recovered after the nudge
    report = build_report(result, {"termination": {"decision": "Reject", "note": "ok for us"}}, "test.txt")
    assert "Reject" in report and "Executive summary" in report
    print("All agent-loop checks passed.", result["overall_risk"], result["usage"])


if __name__ == "__main__":
    test_agent_loop()
