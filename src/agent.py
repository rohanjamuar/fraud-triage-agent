"""Hybrid rules + model fraud triage agent.

Flow: fetch evidence with read-only tools -> run deterministic rules -> mask personal data ->
ask the model for a structured verdict -> validate it -> apply guardrails -> log the decision.
The agent can only RECOMMEND. It cannot approve, decline or pay a claim.
"""
import json, os, re
from . import tools
from .privacy import mask
from .rules import red_flags

ALLOWED_ACTIONS = {"fast_track", "standard_review", "refer_to_investigator"}
SCHEMA_KEYS = {"recommended_action": str, "risk_score": (int, float), "reasons": list, "evidence": list}

PROMPT = """You are a fraud triage assistant for a general insurer. You support human investigators and never make final decisions.
Read the claim and the evidence and return ONLY JSON with keys:
recommended_action (one of fast_track, standard_review, refer_to_investigator), risk_score (0 to 1),
reasons (list of short strings), evidence (list of rule codes or quoted phrases from the claim that support each reason).
Refer to an investigator when rule flags and the narrative together suggest elevated risk. Never recommend declining a claim.

CLAIM: {claim}
RULE FLAGS: {flags}"""


class MockModel:
    """Deterministic stand-in used in tests and CI so evaluations run without an API key."""
    CUES = ["no receipts", "cash", "recently insured", "burnt out", "keys are lost", "cash settlement", "friend who has already done"]

    def complete(self, prompt: str) -> str:
        claim_text = prompt.split("CLAIM:")[1].lower()
        flags = re.findall(r"RULE_[A-Z_]+", prompt)
        cues = [c for c in self.CUES if c in claim_text]
        weights = {"RULE_NEW_POLICY": .3, "RULE_WEATHER_MISMATCH": .3, "RULE_REPEAT_CLAIMANT": .25,
                   "RULE_LATE_LODGEMENT": .2, "RULE_HIGH_VALUE": .12}
        score = min(1.0, sum(weights.get(f, .2) for f in flags) + 0.16 * len(cues))
        action = "refer_to_investigator" if score >= 0.4 else "standard_review" if score >= 0.15 else "fast_track"
        return json.dumps({"recommended_action": action, "risk_score": round(score, 2),
                           "reasons": [f"{len(flags)} rule flags", f"{len(cues)} narrative risk cues"],
                           "evidence": flags + [f'"{c}"' for c in cues]})


class ClaudeModel:
    """Calls Claude through the Anthropic API. Used when ANTHROPIC_API_KEY is set."""
    def __init__(self, model: str | None = None):
        import anthropic
        self.client = anthropic.Anthropic()
        self.model = model or os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

    def complete(self, prompt: str) -> str:
        msg = self.client.messages.create(model=self.model, max_tokens=600, temperature=0,
                                          messages=[{"role": "user", "content": prompt}])
        return msg.content[0].text


def default_model():
    return ClaudeModel() if os.getenv("ANTHROPIC_API_KEY") else MockModel()


def validate(raw: str) -> dict:
    data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    for k, t in SCHEMA_KEYS.items():
        if not isinstance(data.get(k), t):
            raise ValueError(f"Invalid or missing field: {k}")
    return data


def triage(claim: dict, model=None) -> dict:
    model = model or default_model()
    cid = claim["claim_id"]
    policy = tools.call_tool("get_policy", cid, policy_id=claim["policy_id"])
    history = tools.call_tool("get_claims_history", cid, policy_id=claim["policy_id"])
    weather = tools.call_tool("get_weather", cid, suburb=claim["suburb"], loss_date=claim["loss_date"])
    flags = red_flags(claim, policy, history, weather)

    safe_claim = {k: v for k, v in claim.items() if k not in ("claimant_name", "phone", "email", "label")}
    safe_claim["narrative"] = mask(claim["narrative"], [claim["claimant_name"]])
    prompt = PROMPT.format(claim=json.dumps(safe_claim), flags=json.dumps(flags))

    guardrail = None
    try:
        verdict = validate(model.complete(prompt))
    except (ValueError, json.JSONDecodeError) as e:
        verdict, guardrail = {"recommended_action": "standard_review", "risk_score": None,
                              "reasons": ["Model output failed validation"], "evidence": []}, f"invalid_output: {e}"
    if verdict["recommended_action"] not in ALLOWED_ACTIONS:
        guardrail = f"blocked_action: {verdict['recommended_action']}"
        verdict["recommended_action"] = "refer_to_investigator"
    if len(flags) >= 3 and verdict["recommended_action"] == "fast_track":
        guardrail = "override: 3+ rule flags cannot be fast tracked"
        verdict["recommended_action"] = "standard_review"

    result = {"claim_id": cid, "rule_flags": flags, **verdict, "guardrail": guardrail, "requires_human_decision": True}
    tools.audit({"event": "triage_decision", **result})
    return result
