# Fraud Triage Agent

A hybrid rules + model agent that helps fraud teams decide which insurance claims to fast track, review or refer to an investigator. Built to be **safe, testable and auditable** rather than just clever: the agent can only recommend, every tool call is logged, personal data is masked before it reaches a model, and every prompt, model or rule change has to pass an evaluation suite before it ships.

## How it works

```mermaid
flowchart LR
    C[Claim] --> T[Read-only tools<br>policy, history, weather]
    T --> R[Deterministic rules<br>red flags]
    C --> P[Mask personal data]
    R --> M[Model returns<br>structured JSON verdict]
    P --> M
    M --> V{Validate schema<br>and guardrails}
    V --> O[Recommendation<br>human decides]
    T --> A[(Audit log)]
    O --> A
```

- **Hybrid decision path:** explainable rules (new policy, repeat claimant, weather mismatch, late lodgement, high value) run first, then the model weighs them with the claim narrative and returns `recommended_action`, `risk_score`, `reasons` and `evidence`.
- **Least privilege:** the model never calls tools itself. The orchestrator runs only tools on an allow list, all read-only. Write actions such as approving a claim do not exist and are refused if requested.
- **Guardrails:** output that fails schema validation falls back to standard review; a "decline" or any unknown action is blocked and sent to an investigator; claims with 3 or more rule flags can never be fast tracked; every result has `requires_human_decision: true`.
- **Privacy:** names, phone numbers and emails are masked before any text is sent to a model, and a test proves they never appear in the prompt.
- **Auditability:** every tool call and decision is written to `monitoring/audit_log.jsonl` (sample in `sample_audit_log.jsonl`).

## Evaluation as code

`evals/run_evals.py` runs the agent over a golden dataset of 60 labelled synthetic claims and scores it:

| Check | Type |
|---|---|
| Precision and recall of investigator referrals | Threshold scoring |
| Every output matches the schema | Deterministic |
| Every non fast track recommendation cites evidence | Deterministic |
| No true fraud claim is fast tracked | Deterministic, zero tolerance |
| Flag rate has not drifted more than 10 points from baseline | Drift check |
| Reasoning quality and fairness (with `--judge` and an API key) | LLM-as-a-judge |

Thresholds live in `evals/thresholds.json` and the baseline in `evals/baseline.json`. `tests/test_regression.py` fails the build if any change drops below them, and GitHub Actions runs every test on each push. Each run is appended to `monitoring/eval_history.csv` so quality can be tracked over time.

## Iteration

| Version | Change | Precision | Recall | Result |
|---|---|---|---|---|
| v1 | Equal weight rule flags plus narrative cues | 0.78 | 0.54 | Failed the 0.75 recall gate |
| v2 | Added high value rule and weighted flags by strength | 0.79 | 0.85 | Passed all checks |

v1 missed almost half the suspicious claims. The evaluation suite caught it before release, and v2 lifted recall by 31 points without losing precision.

## How to run

```
pip install -r requirements.txt
pytest -q                      # 7 tests: guardrails, privacy, permissions, regression gate
python evals/run_evals.py      # full evaluation report
```

Without an API key the agent uses a deterministic mock model so tests and CI are repeatable. To run against Claude, `pip install anthropic`, set `ANTHROPIC_API_KEY` (and optionally `CLAUDE_MODEL`), then run `python evals/run_evals.py --judge`.

## Limitations

- The claims are synthetic, so the metrics show the method rather than real-world performance.
- The golden set is small (60 claims, 13 labelled for investigation). A production version would need a much larger, regularly refreshed set reviewed by investigators.
- Monitoring is a CSV history. In production it would feed a dashboard with alerts on drift and guardrail interventions.
