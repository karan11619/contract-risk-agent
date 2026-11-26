"""
app.py - the web interface (built with Streamlit).
Start it with:  streamlit run app.py   (or double-click run.bat on Windows)
"""
import json
import subprocess
import sys
from pathlib import Path

import streamlit as st

from agent.baseline import run_baseline
from agent.document import load_text
from agent.llm import get_settings, is_configured
from agent.report import RISK_ICON, build_report

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "data" / "samples"
LABELS = json.loads((ROOT / "data" / "labels.json").read_text(encoding="utf-8"))

st.set_page_config(page_title="Contract Risk Review Agent", page_icon="📄", layout="wide")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("⚙️ Settings")
    settings = get_settings()
    if is_configured():
        st.success(f"AI model ready: {settings['provider']} / {settings['model']}")
        mode = st.radio("Reviewer", ["AI agent", "Demo mode (rules, no AI)"])
    else:
        st.warning("No API key found in the .env file, so only Demo mode is available. See README.md, step 3.")
        mode = "Demo mode (rules, no AI)"
    st.caption("Demo mode uses simple keyword rules. The AI agent reads, searches and reasons like a reviewer.")
    st.divider()
    st.caption("Capstone project - Agentic AI. Not legal advice.")

st.title("📄 Contract Risk Review Agent")
st.write("Upload a contract. The agent finds 8 key clause types, judges the risk of each for your side, "
         "and you approve its findings before the final report is produced.")

tab_review, tab_eval, tab_how = st.tabs(["Review a contract", "Evaluation", "How it works"])

# ------------------------------------------------------------- review tab
with tab_review:
    col1, col2 = st.columns([2, 1])
    with col1:
        source = st.radio("Contract", ["Use a sample contract", "Upload my own"], horizontal=True)
        contract_name, file_bytes, default_party = None, None, ""
        if source == "Use a sample contract":
            files = sorted(p.name for p in SAMPLES.glob("*.txt"))
            contract_name = st.selectbox("Sample", files)
            file_bytes = (SAMPLES / contract_name).read_bytes()
            default_party = LABELS.get(contract_name, {}).get("reviewing_for", "")
        else:
            up = st.file_uploader("Upload a .pdf or .txt contract", type=["pdf", "txt"])
            if up:
                contract_name, file_bytes = up.name, up.getvalue()
    with col2:
        reviewing_for = st.text_input("Reviewing for (your side)", value=default_party,
                                      help="e.g. 'Customer' or 'Contractor'. Risk is judged from this party's point of view.")

    run = st.button("▶ Run review", type="primary", disabled=file_bytes is None)

    if run and file_bytes:
        try:
            text = load_text(file_bytes, contract_name)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        for k in [k for k in st.session_state if k.startswith(("dec_", "note_"))]:
            del st.session_state[k]
        if mode == "AI agent":
            from agent.agent import ContractReviewAgent
            from agent.llm import LLM

            icons = {"step": "🧭", "tool": "🔧", "finding": "✅", "warn": "⚠️", "info": "ℹ️", "done": "🏁"}
            with st.status("The agent is working... (free AI tiers can take 1-4 minutes)", expanded=True) as status:
                def show(kind, msg):
                    status.write(f"{icons.get(kind, '•')} {msg}")
                try:
                    result = ContractReviewAgent(LLM(), on_event=show).run(text, reviewing_for)
                    status.update(label="Review complete", state="complete", expanded=False)
                except Exception as e:
                    status.update(label="The agent stopped with an error", state="error")
                    st.error(f"{type(e).__name__}: {e}")
                    st.info("Check your API key and model name in .env (run: python check_setup.py), or use Demo mode.")
                    st.stop()
        else:
            result = run_baseline(text, reviewing_for)
        st.session_state["result"], st.session_state["contract_name"] = result, contract_name

    result = st.session_state.get("result")
    if result:
        st.divider()
        st.subheader(f"Results: {st.session_state['contract_name']}")
        findings = result["findings"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall risk", result["overall_risk"])
        m2.metric("High-risk clauses", sum(f["risk"] == "high" for f in findings))
        m3.metric("Medium-risk clauses", sum(f["risk"] == "medium" for f in findings))
        m4.metric("AI calls used", result["usage"]["llm_calls"])
        st.info(result["summary"])

        st.markdown("#### Step 5 - Human review: accept or reject each finding")
        order = {"high": 0, "medium": 1, "low": 2, "none": 3}
        for f in sorted(findings, key=lambda f: order[f["risk"]]):
            with st.container(border=True):
                left, right = st.columns([3, 1])
                with left:
                    st.markdown(f"**{f['name']}** — {RISK_ICON[f['risk']]}"
                                + (f"  ·  section {f['section_id']}" if f["section_id"] else ""))
                    if f["excerpt"]:
                        st.markdown(f"> {f['excerpt']}")
                    st.write(f"**Why:** {f['reason']}")
                    if f.get("suggestion"):
                        st.write(f"**Suggested change:** {f['suggestion']}")
                with right:
                    st.radio("Decision", ["Accept", "Reject"], key=f"dec_{f['clause_type']}", horizontal=True)
                    st.text_input("Note (optional)", key=f"note_{f['clause_type']}")

        decisions = {f["clause_type"]: {"decision": st.session_state.get(f"dec_{f['clause_type']}", "Accept"),
                                        "note": st.session_state.get(f"note_{f['clause_type']}", "")}
                     for f in findings}
        report = build_report(result, decisions, st.session_state["contract_name"])
        st.download_button("⬇ Download final report (.md)", report,
                           file_name=Path(st.session_state["contract_name"]).stem + "_risk_report.md")
        with st.expander("Preview report"):
            st.markdown(report)
        with st.expander("Agent trace - every step the agent took"):
            for t in result["trace"]:
                st.text(f"[{t['kind']}] {t['text']}")
            st.json(result["usage"])

# ------------------------------------------------------------ evaluation tab
with tab_eval:
    st.write("Compares the AI agent with the rule-based baseline on 7 hand-labelled contracts. "
             "Contracts 1-4 are the development set; 5-7 are a held-out test set.")
    c1, c2 = st.columns(2)
    if c1.button("Run baseline evaluation (instant)"):
        subprocess.run([sys.executable, str(ROOT / "evaluate.py"), "--baseline"], cwd=ROOT)
    if c2.button("Run full evaluation with AI (slow: ~5-15 min on free tiers)", disabled=not is_configured()):
        with st.spinner("Reviewing 7 contracts with the AI agent..."):
            subprocess.run([sys.executable, str(ROOT / "evaluate.py")], cwd=ROOT)
    results_file = ROOT / "results" / "evaluation_results.md"
    if results_file.exists():
        st.markdown(results_file.read_text(encoding="utf-8"))
    else:
        st.caption("No results yet - click a button above.")

# ------------------------------------------------------------ how-it-works tab
with tab_how:
    st.markdown("""
**The agent's workflow**

1. **Understand** - the AI reads the start of the contract and identifies the contract type and parties.
2. **Plan** - the *playbook* (`data/playbook.json`) gives a checklist of 8 clause types and the risk rules for each.
3. **Investigate** - for each clause type the agent runs a loop: *think → use a tool → read the result → repeat*.
   Its tools are `search_contract` (keyword search, the retrieval part of RAG), `read_section`, and `record_finding`.
   A **guardrail** rejects any quote that is not really in the contract, so the agent cannot make up text.
4. **Summarise** - the AI writes a plain-English executive summary.
5. **Human-in-the-loop** - you accept or reject each finding; only then is the final report produced.

**Why a baseline?** Demo mode is a simple rule-based reviewer. Comparing against it shows what the AI adds.
""")
