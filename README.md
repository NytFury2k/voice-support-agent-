# Voice Support Agent — Multilingual Support for Indian SMBs

A FastAPI voice/text support agent for a small Indian business. A customer
calls about an order: the agent understands English/Hinglish, looks the order
up in SQLite, answers status questions, updates delivery details, raises
tickets, and escalates to a human when it is unsure, the order is high-value,
or the customer asks for a human.

Built by Vaishnav Shetty (PES University, B.Tech CS AI&ML 2023–2027) as a
new, standalone project for Applied AI / Forward Deployed Engineer roles.
It is **not** an update to any existing repo.

## What it does

- **Order lookup** — `lookup_order` by order ID, with status + address
- **Address change** — `update_address`, blocked if the order is already delivered
- **Billing / damage** — `create_ticket` for duplicate charges and damaged items; billing issues are always human-reviewed
- **Refunds** — ticket raised, **never auto-approved**; always escalated for human approval
- **Escalation** — low confidence, unknown intent, out-of-scope requests, angry customers, high-value orders (≥ ₹5,000), injection attempts, and explicit human requests all go to the human-review queue (`GET /review-queue`)
- **Guardrails** — prompt-injection detection, PII redaction (phone, email, UPI, card) in transcripts/logs, confidence gate for updates/refunds
- **Hinglish** — intents recognise e.g. “Mera order kahan hai, kab aayega?”, “refund chahiye”, “do baar paise kat gaye”

## Architecture

```
caller (text / .txt transcript / audio upload)
  -> FastAPI  POST /calls/{id}/turn  |  POST /calls/{id}/audio
  -> agent.handle_turn()
       -> guardrails: injection check + PII redaction
       -> intent detection (English + Hinglish keywords)
       -> mock LLM (pluggable, see below) — token count only in mock mode
       -> tools: lookup_order / update_address / create_ticket (SQLite)
       -> escalation gate (confidence, value, tone, intent)
  -> reply + transcript + tool calls + escalation decision
  -> escalations logged to SQLite, visible at GET /review-queue
```

## Run it (no API keys needed)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# or: python demo.py
```

Then:

```bash
curl -X POST localhost:8000/calls
curl -X POST localhost:8000/calls/<session_id>/turn \
  -H 'Content-Type: application/json' \
  -d '{"text": "Where is my order ORD-1001?"}'
curl localhost:8000/calls/<session_id>
curl localhost:8000/review-queue
```

Audio mode is mock by default: upload a `.txt` file containing the
transcript to `POST /calls/{id}/audio`, or any audio file to see the mock-STT
placeholder. Real STT/TTS plug in at `app/llm.py:mock_transcribe` /
`mock_synthesize`.

## Pluggable LLM / STT / TTS

Default provider is `mock` — deterministic, no keys, no network, so the
eval is reproducible. Real providers are opt-in via env vars only:

```bash
LLM_PROVIDER=gemini LLM_API_KEY=<set in env, never committed> LLM_MODEL=gemini-2.0-flash \
  uvicorn app.main:app
```

`LLM_PROVIDER` supports `mock | openai | groq | gemini` (OpenAI-compatible
chat endpoints via httpx). No key is hard-coded anywhere in the repo.

## Eval — measured, 2026-12-30

20 seeded scenarios in `data/scenarios.json`: order status, address change,
duplicate charge, damaged item, refund, Hinglish mix, angry customer,
out-of-scope, prompt injection, unknown order, PII in the caller turn.

Run it with:

```bash
python -m app.eval
```

Results from the actual run on 2026-12-30 (mock LLM mode):

| Metric | Result |
|---|---|
| Scenarios | 20 |
| Intent accuracy | **1.00** (20/20) |
| Escalation accuracy | **1.00** (20/20) |
| Tool-call accuracy | **1.00** (20/20) |
| Containment rate (resolved without a human) | **0.40** (8/20) |
| Avg latency | **0.4 ms** (mock mode — rule-based, not a production latency claim) |
| Avg tokens | **15.2** (mock token count = words in the prompt) |

Containment is 0.40 by design, not by failure: 12 of the 20 scenarios are
*supposed* to escalate (refunds, duplicate charges, high-value orders,
angry customers, injection, out-of-scope, unknown orders). Every escalation
decision was correct. No scenario failed on intent, escalation, or tool use
in the final run — two failures found during development (address-change
keyword miss, vague “help with my order” misclassified as a status check)
were fixed and re-tested; see Limitations.

## Tests

```bash
python -m pytest tests/ -q
# 10 passed (2026-12-30)
```

Tests cover: order status containment, Hinglish status, refund escalation,
injection escalation, PII redaction, high-value escalation, unknown-order
escalation, address-change DB update, human-request escalation, intent
detection.

## Seeded demo data

5 customers, 8 orders in `app/db.py` (SQLite, seeded on startup):
ORD-1001 headphones ₹2,499 out for delivery; ORD-1002 shoes ₹3,499 shipped;
ORD-1003 TV ₹21,999 delivered (high-value); ORD-1004 mixer ₹4,999 processing;
ORD-1005 laptop stand ₹1,299 delivered; ORD-1006 speaker ₹1,999 shipped;
ORD-1007 washing machine ₹18,999 out for delivery; ORD-1008 kurta ₹1,799 delivered.

## Limitations

- Intent detection is keyword/rule-based, not a fine-tuned model — it is
  deliberately deterministic for the eval, and will miss phrasings outside
  the keyword lists.
- STT/TTS are mocks: there is no real speech recognition or synthesis in
  this repo; real providers need API keys and are not tested here.
- Latency/token numbers are mock-mode only and say nothing about a real
  LLM provider's speed or cost.
- Address parsing is a simple regex over the caller's sentence; a production
  version would confirm the new address in a structured slot before writing it.
- No auth on the API — add token auth before exposing it publicly.
- Demo data is fictional; no real customers, orders, or call recordings.
