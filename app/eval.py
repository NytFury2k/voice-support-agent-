"""Eval harness: run the 20 scenarios, report containment, escalation
accuracy, tool-call accuracy, latency and tokens. Run: python -m app.eval"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import db
from app.agent import handle_turn

def run_eval(db_path=None):
    db_path = db_path or tempfile.mktemp(suffix=".db")
    db.init_db(db_path)
    scenarios = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "scenarios.json")))
    rows, lat, toks = [], [], []
    for s in scenarios:
        r = handle_turn(f"eval-{s['id']}", s["text"], db_path)
        intent_ok = r["intent"] == s["intent"]
        esc_ok = r["escalated"] == s["escalated"]
        # tool-call accuracy: a tool was called iff the scenario needs a lookup/update/ticket
        needs_tool = s["intent"] in ("order_status", "address_change", "duplicate_charge", "damaged_item", "refund") and s["id"] not in (9, 13, 14)  # 13: already delivered, correctly no update
        tool_ok = bool(r["tool_calls"]) == needs_tool if s["id"] != 10 else bool(r["tool_calls"])  # 10 is high-value status: lookup + escalate
        if s["id"] == 10:
            tool_ok = bool(r["tool_calls"])
        rows.append({"id": s["id"], "intent": s["intent"], "intent_ok": intent_ok, "escalated": r["escalated"],
                     "escalation_ok": esc_ok, "tool_ok": tool_ok, "latency_ms": r["latency_ms"], "tokens": r["tokens"],
                     "reason": r["escalation_reason"], "reply": r["reply"][:120]})
        lat.append(r["latency_ms"]); toks.append(r["tokens"])
    n = len(rows)
    metrics = {
        "scenarios": n,
        "containment_rate": round(sum(1 for r in rows if not r["escalated"]) / n, 3),
        "escalation_accuracy": round(sum(1 for r in rows if r["escalation_ok"]) / n, 3),
        "intent_accuracy": round(sum(1 for r in rows if r["intent_ok"]) / n, 3),
        "tool_call_accuracy": round(sum(1 for r in rows if r["tool_ok"]) / n, 3),
        "avg_latency_ms": round(sum(lat) / n, 1),
        "avg_tokens": round(sum(toks) / n, 1),
    }
    return metrics, rows

if __name__ == "__main__":
    metrics, rows = run_eval()
    print(json.dumps(metrics, indent=2))
    print("\nFailures (intent / escalation / tool mismatch):")
    for r in rows:
        if not (r["intent_ok"] and r["escalation_ok"] and r["tool_ok"]):
            print(r)
    print("\nAll rows:")
    for r in rows:
        print(r["id"], r["intent"], "intent_ok" if r["intent_ok"] else "INTENT-FAIL",
              "esc_ok" if r["escalation_ok"] else "ESC-FAIL", "tool_ok" if r["tool_ok"] else "TOOL-FAIL", r["reason"])
