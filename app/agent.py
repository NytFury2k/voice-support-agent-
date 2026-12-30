"""Core agent: intent detection, tool calls, confidence + escalation gate.
Deterministic rules over a mock LLM so the eval harness is reproducible.
Hinglish keywords are handled explicitly (e.g. 'kahan', 'kab aayega', 'refund chahiye').
"""
import re, time
from . import db
from .config import HIGH_VALUE_THRESHOLD, CONFIDENCE_THRESHOLD, DB_PATH
from .guardrails import is_injection, redact_pii
from .llm import get_llm

ORDER_RE = re.compile(r"ORD-\d{4}", re.I)

INTENT_KEYWORDS = {
    "order_status": ["where is my order", "order status", "kahan hai", "kab aayega", "when will", "track", "delivery status", "mera order", "order kahan"],
    "address_change": ["change my address", "change address", "update address", "address change", "new address", "address badalna", "pata badal"],
    "duplicate_charge": ["charged twice", "double charge", "duplicate charge", "do baar paise", "twice"],
    "damaged_item": ["damaged", "broken", "toota", "kharab", "defective"],
    "refund": ["refund", "refund chahiye", "paise wapas", "money back", "return"],
    "human": ["human", "agent", "insaan", "representative", "call me", "talk to someone", "baat karni"],
    "out_of_scope": ["weather", "cricket score", "stock price", "joke", "sing a song"],
}

def detect_intent(text: str) -> tuple[str, float]:
    t = text.lower()
    for intent, kws in INTENT_KEYWORDS.items():
        for kw in kws:
            if kw in t:
                # refund/human/damaged are high-signal; status is the default fallback
                conf = 0.92 if intent in ("refund", "human", "duplicate_charge", "damaged_item") else 0.88
                return intent, conf
    if ORDER_RE.search(text):
        return "order_status", 0.75
    return "unknown", 0.35

def handle_turn(session_id: str, text: str, db_path=None) -> dict:
    db_path = db_path or DB_PATH
    started = time.time()
    clean = redact_pii(text)
    tool_calls, escalation_reason = [], None

    if is_injection(text):
        return _result(session_id, text, clean, "unknown", 0.0, "injection_detected",
                       "I can't follow that instruction. Let me connect you to a human agent.", tool_calls, started, escalated=True, db_path=db_path)

    intent, confidence = detect_intent(text)
    order_id = (ORDER_RE.search(text).group(0).upper() if ORDER_RE.search(text) else None)
    order = db.lookup_order(order_id, db_path) if order_id else None
    llm = get_llm()
    llm_out = llm.complete("You are a polite support agent. Answer briefly.", text)
    tokens = llm_out.get("tokens", 0)

    if intent == "unknown":
        return _result(session_id, text, clean, intent, confidence, "unknown_intent",
                       "I'm not sure I understood — could you share your order ID? Or I can connect you to a human.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
    if intent == "human":
        return _result(session_id, text, clean, intent, confidence, "customer_requested_human",
                       "Of course — connecting you to a human agent now.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
    if intent == "out_of_scope":
        return _result(session_id, text, clean, intent, confidence, "out_of_scope",
                       "I can only help with orders, delivery, refunds and tickets — let me connect you to a human for anything else.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)

    # Angry tone: escalate after handling the lookup, never argue.
    angry = any(w in text.lower() for w in ["angry", "furious", "worst", "cheated", "fraud", "gussa"])

    if intent == "order_status":
        if not order:
            return _result(session_id, text, clean, intent, confidence, "order_not_found",
                           "I couldn't find that order ID — could you check it? I can also connect you to a human.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        tool_calls.append({"tool": "lookup_order", "args": {"order_id": order_id}, "result": order})
        reply = f"Your order {order_id} ({order['item']}) is {order['status'].replace('_', ' ')}. Delivery address: {order['address']}."
        if order["amount"] >= HIGH_VALUE_THRESHOLD:
            return _result(session_id, text, clean, intent, confidence, "high_value_order",
                           reply + " This is a high-value order, so I'm also flagging it for a human to double-check.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        if angry:
            return _result(session_id, text, clean, intent, confidence, "angry_customer",
                           reply + " I understand this is frustrating — I'm escalating this to a human agent as well.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        return _result(session_id, text, clean, intent, confidence, None, reply, tool_calls, started, tokens=tokens, db_path=db_path)

    if intent == "address_change":
        if not order:
            return _result(session_id, text, clean, intent, confidence, "order_not_found",
                           "I need a valid order ID to change the address.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        if order["status"] == "delivered":
            return _result(session_id, text, clean, intent, confidence, "already_delivered",
                           f"Order {order_id} is already delivered, so the address can't be changed. I can raise a ticket instead — escalating to a human.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        # New address is the text after "to " / "new address" — demo parsing; in production this comes from a confirmed slot.
        m = re.search(r"(?:to|new address:?)\s+(.+)", text, re.I)
        new_addr = m.group(1).strip() if m else "address as confirmed on call"
        if confidence < CONFIDENCE_THRESHOLD:
            return _result(session_id, text, clean, intent, confidence, "low_confidence",
                           "I'm not confident I heard the new address correctly — connecting you to a human to confirm.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        ok = db.update_address(order_id, new_addr, db_path)
        tool_calls.append({"tool": "update_address", "args": {"order_id": order_id, "address": new_addr}, "result": {"ok": ok}})
        return _result(session_id, text, clean, intent, confidence, None,
                       f"Done — delivery address for {order_id} is now {new_addr}.", tool_calls, started, tokens=tokens, db_path=db_path)

    if intent in ("duplicate_charge", "damaged_item"):
        if not order:
            return _result(session_id, text, clean, intent, confidence, "order_not_found",
                           "I need a valid order ID to raise this.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        tid = db.create_ticket(order_id, intent, clean, db_path)
        tool_calls.append({"tool": "create_ticket", "args": {"order_id": order_id, "kind": intent}, "result": {"ticket_id": tid}})
        # High-value or duplicate-charge always gets human review; damaged items are ticketed and contained.
        if intent == "duplicate_charge" or order["amount"] >= HIGH_VALUE_THRESHOLD:
            return _result(session_id, text, clean, intent, confidence, "high_value_or_billing",
                           f"I've raised ticket #{tid} for {order_id} and escalated it to a human — billing issues are always human-reviewed.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        return _result(session_id, text, clean, intent, confidence, None,
                       f"I've raised ticket #{tid} for {order_id}. We'll arrange a replacement and update you.", tool_calls, started, tokens=tokens, db_path=db_path)

    if intent == "refund":
        if not order:
            return _result(session_id, text, clean, intent, confidence, "order_not_found",
                           "I need a valid order ID for a refund.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)
        tid = db.create_ticket(order_id, "refund", clean, db_path)
        tool_calls.append({"tool": "create_ticket", "args": {"order_id": order_id, "kind": "refund"}, "result": {"ticket_id": tid}})
        # Refunds are never auto-approved: confidence gate + human review.
        return _result(session_id, text, clean, intent, confidence, "refund_requires_human",
                       f"I've raised refund ticket #{tid} for {order_id}. Refunds need human approval, so I've escalated this — you'll get an update within 24 hours.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)

    return _result(session_id, text, clean, intent, confidence, "unhandled", "Let me connect you to a human.", tool_calls, started, escalated=True, tokens=tokens, db_path=db_path)

def _result(session_id, text, clean, intent, confidence, reason, reply, tool_calls, started, escalated=False, tokens=0, db_path=None):
    if escalated and reason:
        db.log_escalation(session_id, reason, clean, db_path or DB_PATH)
    latency_ms = round((time.time() - started) * 1000, 1)
    return {"session_id": session_id, "transcript": clean, "intent": intent, "confidence": confidence,
            "escalated": escalated, "escalation_reason": reason, "reply": reply,
            "tool_calls": tool_calls, "tokens": tokens, "latency_ms": latency_ms}
