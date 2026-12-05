"""Deterministic fraud indicators. These are explainable and always run before the model."""
from datetime import date


def red_flags(claim: dict, policy: dict, history: dict, weather: dict) -> list[str]:
    flags = []
    days_on_cover = (date.fromisoformat(claim["loss_date"]) - date.fromisoformat(policy["start_date"])).days
    if days_on_cover < 30:
        flags.append(f"RULE_NEW_POLICY: loss {days_on_cover} days after policy start")
    if history["prior_claims_24m"] >= 2:
        flags.append(f"RULE_REPEAT_CLAIMANT: {history['prior_claims_24m']} claims in 24 months")
    text = claim["narrative"].lower()
    if ("storm" in text or "hail" in text) and not weather["severe_weather"]:
        flags.append("RULE_WEATHER_MISMATCH: no severe weather recorded for suburb and date")
    lag = (date.fromisoformat(claim["lodged_date"]) - date.fromisoformat(claim["loss_date"])).days
    if lag > 21:
        flags.append(f"RULE_LATE_LODGEMENT: lodged {lag} days after loss")
    if claim["amount_claimed"] > 25000:
        flags.append(f"RULE_HIGH_VALUE: ${claim['amount_claimed']:,} claimed")
    return flags
