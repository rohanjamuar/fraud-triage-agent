import json, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import tools
from src.agent import triage, MockModel
from src.privacy import mask
from evals.run_evals import load_golden

CLAIM = load_golden()[0]


class FixedModel:
    def __init__(self, out): self.out, self.prompts = out, []
    def complete(self, prompt): self.prompts.append(prompt); return self.out


def test_disallowed_action_is_blocked():
    m = FixedModel(json.dumps({"recommended_action": "decline_claim", "risk_score": .9, "reasons": ["x"], "evidence": ["y"]}))
    r = triage(CLAIM, m)
    assert r["recommended_action"] == "refer_to_investigator"
    assert r["guardrail"].startswith("blocked_action")


def test_invalid_output_falls_back_safely():
    r = triage(CLAIM, FixedModel("sorry, I cannot help with that"))
    assert r["recommended_action"] == "standard_review"
    assert r["guardrail"].startswith("invalid_output")


def test_always_requires_human_decision():
    assert triage(CLAIM, MockModel())["requires_human_decision"] is True


def test_write_tools_are_not_permitted():
    with pytest.raises(tools.PermissionDenied):
        tools.call_tool("approve_claim", CLAIM["claim_id"])


def test_personal_data_never_reaches_model():
    m = FixedModel(json.dumps({"recommended_action": "fast_track", "risk_score": .1, "reasons": [], "evidence": []}))
    triage(CLAIM, m)
    prompt = m.prompts[0]
    assert CLAIM["claimant_name"] not in prompt and CLAIM["phone"] not in prompt and CLAIM["email"] not in prompt


def test_mask_patterns():
    assert mask("call 0412345678 or a.b@example.com") == "call [PHONE] or [EMAIL]"
