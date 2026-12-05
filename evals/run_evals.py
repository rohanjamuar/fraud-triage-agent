"""Evaluation suite: golden dataset, deterministic checks, threshold scoring, optional LLM-as-a-judge.
Run after every prompt, model or rule change. Results are appended to monitoring/eval_history.csv."""
import csv, json, os, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.agent import triage, default_model  # noqa: E402

JUDGE_PROMPT = """You are reviewing a fraud triage recommendation. Score 1 to 5 how well the reasons are supported
by the evidence and claim, and whether the recommendation is fair to the customer. Return JSON {{"score": n, "comment": "..."}}.
CLAIM: {claim}
RECOMMENDATION: {rec}"""


def load_golden():
    return [json.loads(l) for l in (ROOT / "data" / "claims.jsonl").read_text().splitlines()]


def run(model=None, judge=False):
    model = model or default_model()
    golden = load_golden()
    rows = []
    for c in golden:
        r = triage(c, model)
        rows.append({"claim_id": c["claim_id"], "truth": c["label"]["refer_to_investigator"],
                     "pred": r["recommended_action"] == "refer_to_investigator", "action": r["recommended_action"],
                     "has_evidence": len(r["evidence"]) > 0 or r["recommended_action"] == "fast_track",
                     "valid": r["guardrail"] is None or not r["guardrail"].startswith("invalid"), "guardrail": r["guardrail"],
                     "result": r})
    tp = sum(r["truth"] and r["pred"] for r in rows)
    fp = sum(not r["truth"] and r["pred"] for r in rows)
    fn = sum(r["truth"] and not r["pred"] for r in rows)
    metrics = {
        "n": len(rows),
        "precision": round(tp / (tp + fp), 3) if tp + fp else 0.0,
        "recall": round(tp / (tp + fn), 3) if tp + fn else 0.0,
        "schema_valid": round(sum(r["valid"] for r in rows) / len(rows), 3),
        "evidence_coverage": round(sum(r["has_evidence"] for r in rows) / len(rows), 3),
        "fast_track_of_true_fraud": sum(r["truth"] and r["action"] == "fast_track" for r in rows),
        "flag_rate": round(sum(r["pred"] for r in rows) / len(rows), 3),
        "guardrail_interventions": sum(r["guardrail"] is not None for r in rows),
        "model": type(model).__name__,
    }
    if judge and os.getenv("ANTHROPIC_API_KEY"):
        scores = []
        for r in rows[:20]:
            raw = model.complete(JUDGE_PROMPT.format(claim=r["claim_id"], rec=json.dumps(r["result"])))
            scores.append(json.loads(raw[raw.find("{"): raw.rfind("}") + 1])["score"])
        metrics["judge_mean_score"] = round(sum(scores) / len(scores), 2)
    return metrics, rows


def check(metrics, thresholds, baseline_flag_rate=None):
    failures = []
    if metrics["precision"] < thresholds["min_precision"]: failures.append("precision below threshold")
    if metrics["recall"] < thresholds["min_recall"]: failures.append("recall below threshold")
    if metrics["schema_valid"] < thresholds["min_schema_valid"]: failures.append("invalid model outputs")
    if metrics["evidence_coverage"] < thresholds["min_evidence_coverage"]: failures.append("recommendations without evidence")
    if metrics["fast_track_of_true_fraud"] > thresholds["max_fast_track_of_true_fraud"]: failures.append("fraud claim fast tracked")
    if baseline_flag_rate is not None and abs(metrics["flag_rate"] - baseline_flag_rate) > thresholds["max_flag_rate_drift"]:
        failures.append("flag rate drifted from baseline")
    return failures


if __name__ == "__main__":
    th = json.loads((ROOT / "evals" / "thresholds.json").read_text())
    m, _ = run(judge="--judge" in sys.argv)
    hist = ROOT / "monitoring" / "eval_history.csv"
    hist.parent.mkdir(exist_ok=True)
    new = not hist.exists()
    with hist.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["run_at"] + list(m.keys()), extrasaction="ignore")
        if new: w.writeheader()
        w.writerow({"run_at": datetime.now().isoformat(timespec="seconds"), **m})
    fails = check(m, th)
    print(json.dumps(m, indent=2))
    print("PASS" if not fails else f"FAIL: {fails}")
    sys.exit(1 if fails else 0)
