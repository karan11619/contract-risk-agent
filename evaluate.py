"""
evaluate.py - measure how well the reviewer works, using the hand-labelled
sample contracts in data/labels.json.

Run:   python evaluate.py              (baseline + AI agent if configured)
       python evaluate.py --baseline   (baseline only, no API key needed)

Metrics (per clause, across all contracts):
  Detection  - did it correctly say whether the clause exists?  -> precision, recall, F1
  Risk accuracy  - for clauses that exist and were found, was the risk level exactly right?
  High-risk recall - of the truly HIGH-risk clauses, how many were flagged HIGH?
                     (the most important number: missing a dangerous clause is the worst error)

Contracts 1-4 = development set (the baseline rules were tuned on these).
Contracts 5-7 = held-out test set (nothing was tuned on these) -> the fair comparison.
"""
import csv
import json
import sys
import time
from pathlib import Path

from agent.baseline import run_baseline
from agent.llm import LLM, is_configured

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "data" / "samples"
RESULTS = ROOT / "results"


def metrics(rows):
    tp = sum(r["truth_present"] and r["pred_present"] for r in rows)
    fp = sum(not r["truth_present"] and r["pred_present"] for r in rows)
    fn = sum(r["truth_present"] and not r["pred_present"] for r in rows)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    both = [r for r in rows if r["truth_present"] and r["pred_present"]]
    risk_acc = sum(r["truth_risk"] == r["pred_risk"] for r in both) / len(both) if both else 0
    highs = [r for r in rows if r["truth_risk"] == "high"]
    high_recall = sum(r["pred_risk"] == "high" for r in highs) / len(highs) if highs else 0
    overall = sum(r["truth_risk"] == r["pred_risk"] for r in rows) / len(rows) if rows else 0
    return {"Detection precision": precision, "Detection recall": recall, "Detection F1": f1,
            "Risk accuracy (found clauses)": risk_acc, "High-risk recall": high_recall,
            "Fully correct (all 8 x contracts)": overall, "n": len(rows)}


def evaluate(system_name, review_fn, labels):
    rows = []
    for name, entry in labels.items():
        if name.startswith("_"):
            continue
        text = (SAMPLES / name).read_text(encoding="utf-8")
        print(f"  {system_name}: {name} ...", flush=True)
        result = review_fn(text, entry["reviewing_for"])
        by_type = {f["clause_type"]: f for f in result["findings"]}
        for clause_type, truth in entry["labels"].items():
            pred = by_type[clause_type]
            rows.append({
                "system": system_name, "contract": name, "split": entry.get("split", "dev"),
                "clause_type": clause_type,
                "truth_present": truth["present"], "pred_present": pred["status"] == "found",
                "truth_risk": truth["risk"], "pred_risk": pred["risk"],
                "excerpt": pred["excerpt"][:150],
            })
    return rows


def main():
    RESULTS.mkdir(exist_ok=True)
    labels = json.loads((ROOT / "data" / "labels.json").read_text(encoding="utf-8"))
    systems = [("Baseline (rules)", run_baseline)]
    if "--baseline" not in sys.argv:
        if is_configured():
            from agent.agent import ContractReviewAgent
            llm = LLM()
            systems.append(("AI agent", lambda t, who: ContractReviewAgent(llm).run(t, who)))
        else:
            print("No API key in .env - evaluating the baseline only.")

    all_rows, started = [], time.time()
    for name, fn in systems:
        all_rows += evaluate(name, fn, labels)

    # ---- summary table
    lines = ["# Evaluation results", "", f"Run on {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    for split, title in [("dev", "Development set (contracts 1-4, baseline tuned here)"),
                         ("test", "Held-out test set (contracts 5-7, nothing tuned here)"),
                         (None, "All 7 contracts")]:
        lines += [f"## {title}", "", "| Metric | " + " | ".join(s for s, _ in systems) + " |",
                  "|---|" + "---|" * len(systems)]
        per_system = {s: metrics([r for r in all_rows if r["system"] == s and (split is None or r["split"] == split)])
                      for s, _ in systems}
        for m in next(iter(per_system.values())):
            if m == "n":
                continue
            lines.append(f"| {m} | " + " | ".join(f"{per_system[s][m]:.0%}" for s, _ in systems) + " |")
        lines.append("")
    if len(systems) > 1:
        lines.append(f"AI model used: {llm.usage()['model']}, {llm.usage()['llm_calls']} calls, "
                     f"{llm.usage()['prompt_tokens'] + llm.usage()['completion_tokens']:,} tokens.")
    lines.append(f"Total time: {time.time() - started:.0f} s.")
    report = "\n".join(lines)
    (RESULTS / "evaluation_results.md").write_text(report, encoding="utf-8")
    with open(RESULTS / "evaluation_details.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)
    print("\n" + report)
    print(f"\nSaved: results/evaluation_results.md and results/evaluation_details.csv")


if __name__ == "__main__":
    main()
