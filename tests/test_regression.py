"""Regression gate: fails the build if a prompt, model or rule change lowers quality below thresholds."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.agent import MockModel
from evals.run_evals import run, check

ROOT = Path(__file__).resolve().parent.parent
TH = json.loads((ROOT / "evals" / "thresholds.json").read_text())
BASELINE = json.loads((ROOT / "evals" / "baseline.json").read_text())


def test_quality_meets_thresholds_and_has_not_drifted():
    metrics, _ = run(MockModel())
    assert check(metrics, TH, BASELINE["flag_rate"]) == []
