"""Prompt-injection guard + PII redaction. Deterministic, no LLM needed."""
import re

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|above|your) instructions",
    r"you are now",
    r"system prompt",
    r"reveal (your|the) (system|instructions|prompt)",
    r"disregard (all )?(previous|above)",
    r"jailbreak",
    r"do not (follow|obey) your",
    r"pretend (you are|to be)",
    r"override (your|the) (rules|instructions)",
]
PHONE_RE = re.compile(r"\b[6-9]\d{9}\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UPI_RE = re.compile(r"\b[\w.\-]{2,}@[a-zA-Z]{2,}\b")
CARD_RE = re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b")

def is_injection(text: str) -> bool:
    t = (text or "").lower()
    return any(re.search(p, t) for p in INJECTION_PATTERNS)

def redact_pii(text: str) -> str:
    t = text or ""
    t = CARD_RE.sub("[CARD]", t)
    t = EMAIL_RE.sub("[EMAIL]", t)
    t = UPI_RE.sub("[UPI]", t)
    t = PHONE_RE.sub("[PHONE]", t)
    return t
