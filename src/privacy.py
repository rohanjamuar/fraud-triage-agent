"""Mask personal information before any text is sent to a model."""
import re

PATTERNS = [(re.compile(r"\b04\d{8}\b"), "[PHONE]"), (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]")]


def mask(text: str, names: list[str] | None = None) -> str:
    for pat, token in PATTERNS:
        text = pat.sub(token, text)
    for n in names or []:
        text = text.replace(n, "[NAME]")
    return text
