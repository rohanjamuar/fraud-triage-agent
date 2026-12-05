"""Read-only tools with an explicit permission registry and an audit log.

The model never calls tools itself. The orchestrator runs only tools on the allow list,
and every call is written to the audit log with what was asked and what came back.
"""
import json, time
from pathlib import Path

REF = json.loads((Path(__file__).resolve().parent.parent / "data" / "reference.json").read_text())
AUDIT_PATH = Path(__file__).resolve().parent.parent / "monitoring" / "audit_log.jsonl"


def get_policy(policy_id: str) -> dict:
    return REF["policies"][policy_id]


def get_claims_history(policy_id: str) -> dict:
    return REF["claims_history"][policy_id]


def get_weather(suburb: str, loss_date: str) -> dict:
    return REF["weather"].get(f"{suburb}|{loss_date}", {"severe_weather": False})


# least privilege: read tools only. Anything that changes a claim is deliberately absent.
ALLOWED_TOOLS = {"get_policy": get_policy, "get_claims_history": get_claims_history, "get_weather": get_weather}


class PermissionDenied(Exception):
    pass


def call_tool(name: str, claim_id: str, **kwargs) -> dict:
    if name not in ALLOWED_TOOLS:
        audit({"event": "tool_denied", "tool": name, "claim_id": claim_id})
        raise PermissionDenied(f"Tool '{name}' is not on the allow list")
    result = ALLOWED_TOOLS[name](**kwargs)
    audit({"event": "tool_call", "tool": name, "claim_id": claim_id, "args": kwargs, "result": result})
    return result


def audit(record: dict) -> None:
    AUDIT_PATH.parent.mkdir(exist_ok=True)
    with AUDIT_PATH.open("a") as f:
        f.write(json.dumps({"ts": round(time.time(), 3), **record}) + "\n")
