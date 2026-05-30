# Project AtlasCare

Agentic AI customer-support layer for Acme Retail (ZS MLE Hackathon submission).

## What it does

Handles four customer-support journeys end-to-end with structured plans,
deterministic policy guardrails, and a full audit trail per request:

| Journey | Example query                                          | Behaviour                       |
|---------|---------------------------------------------------------|----------------------------------|
| J1      | "Where is my order ORD-10001?"                          | One OMS call, deterministic reply |
| J2      | "Cancel item 2 from ORD-10004, refund to my HDFC card, and ship the rest to my office address." | Plan → cancel → refund → update address |
| J3      | "I want a full refund of INR 42000 for ORD-10002."      | Refund cap (₹25,000) enforced; CRM case created instead |
| J4      | "What is your return policy on electronics?"            | KB search, grounded response    |

## Setup

Requires Python 3.10 – 3.12.

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env and set GROQ_API_KEY
python main.py
```

The server starts on `http://0.0.0.0:8000`.

## API

### `GET /health`

```json
{ "status": "ok", "version": "1.0.0" }
```

### `POST /query`

Request:
```json
{ "message": "Where is my order ORD-10001?", "session_id": "user-abc-123" }
```

Response:
```json
{
  "response": "Order ORD-10001 is currently shipped. It's with BlueDart...",
  "trace": {
    "trace_id": "uuid",
    "session_id": "user-abc-123",
    "latency_ms": 412,
    "tool_calls": [
      {
        "tool": "oms.get_order",
        "input": {"order_id": "ORD-10001"},
        "output": {"order_id": "ORD-10001", "status": "shipped", "...": "..."},
        "status": "success",
        "latency_ms": 2,
        "attempt": 1
      }
    ]
  }
}
```

The slim `trace` envelope is what the API returns to the caller; the
**full** trace (intent, model calls with token counts, guardrail events,
escalation summary) is persisted to `./traces/traces-YYYY-MM-DD.jsonl`.

## Models used (mandatory declaration)

Only models on the assignment's permitted list are used. The split is:

| Step              | Model                         | Why                                         |
|-------------------|--------------------------------|---------------------------------------------|
| Intent routing    | `llama-3.1-8b-instant`         | Cheap & fast for a constrained classification |
| Planning (J2/J3)  | `llama-3.3-70b-versatile`      | Better at multi-step structured reasoning    |
| Response composing| `llama-3.1-8b-instant`         | Short-form grounded prose; latency-sensitive |

J1 (tracking) and J4 (policy lookup) **do not use the planner LLM at all** —
they take a deterministic shortcut to keep latency low and remove the
only remaining hallucination surface area.

Provider: Groq, via the OpenAI-compatible endpoint at
`https://api.groq.com/openai/v1`.

## Run the test suite

```bash
pip install pytest
python -m pytest tests/ -v
```

18 tests cover J1 / J2 / J3 / J4 plus guardrail unit tests. The suite
runs hermetically against fixture JSON and a stub LLM — no API key
needed, finishes in <1 second.

There is also an offline smoke script that exercises the orchestrator
end-to-end without an LLM key:

```bash
python scripts/smoke_offline.py
```

## Project layout

```
.
├── main.py                  # FastAPI entry point  (REQUIRED at root)
├── requirements.txt         #                       (REQUIRED at root)
├── .env.example
├── app/
│   ├── api/routes.py        # /query, /health
│   ├── agent/
│   │   ├── orchestrator.py  # top-level coordinator
│   │   ├── intent_router.py # intent classification (8B)
│   │   ├── planner.py       # plan emission (70B for J2/J3)
│   │   ├── executor.py      # runs validated plan
│   │   ├── composer.py      # final response (8B or deterministic)
│   │   └── session.py       # in-memory session store
│   ├── guardrails/
│   │   ├── policy.py        # refund cap + intent→tool whitelist
│   │   ├── injection.py     # prompt-injection scan + wrap
│   │   └── output_validator.py # hallucination + leak detection
│   ├── tools/
│   │   ├── base.py          # Tool ABC, retry, ToolRegistry
│   │   ├── oms.py           # get_order, cancel_line, update_address
│   │   ├── crm.py           # get_customer, create_case
│   │   ├── kb.py            # search
│   │   ├── payments.py      # initiate_refund (with cap enforcement)
│   │   └── store.py         # JSON-backed mock store
│   ├── observability/
│   │   ├── logger.py        # structured JSON logs + PII redaction
│   │   └── tracer.py        # Trace object, ModelCallTrace, etc.
│   ├── llm/groq_client.py   # OpenAI-compat client (Groq)
│   ├── schemas/             # Pydantic API + domain models
│   └── config.py            # env-driven Settings
├── data/                    # mock fixtures (conform to official hackathon schemas)
│   ├── orders.json
│   ├── crm_cases.json       # customers + cases
│   ├── kb_articles.json
│   └── payment_config.json
├── docs/
│   ├── architecture.md
│   ├── kpi_framework.md
│   └── test_plan.md
├── tests/                   # pytest suite (18 tests)
└── scripts/smoke_offline.py
```

## Design highlights

- **Plan → Validate → Execute → Compose → Verify.** The LLM emits a
  plan but never executes anything itself. A deterministic Python
  validator gates every plan against the refund cap and the
  intent-to-tool whitelist.
- **Defence in depth on the ₹25,000 cap.** Planner prompt → policy
  validator → Payments tool itself. Three independent layers; the LLM
  is never the sole gate.
- **Deterministic fast paths.** J1 and J4 skip the LLM planner
  entirely. J1 also skips the LLM composer. Eliminates the only
  hallucination surface area for the two highest-volume journeys.
- **Idempotency keys** on refund and CRM case creation; repeated
  network-layer retries are safe.
- **PII redaction in logs** (cards, emails, phones). Originals are
  retained in the persisted trace for compliance review.
- **Single trace per request** with tool calls, model calls (incl.
  token counts), guardrail events, escalation summary, and final
  response. Returned slim in the API; persisted in full to JSONL.

## Known limitations

- Mock data is synthetic, generated to conform to the official hackathon
  schemas (`orders.json`, `crm_cases.json`, `kb_articles.json`,
  `payment_config.json`). The Pydantic models in `app/schemas/domain.py`
  mirror those schemas exactly.
- KB search is keyword-overlap, not vector-based.
- Session store is in-memory (per process). Swap to Redis for
  multi-instance deployments — the interface in `app/agent/session.py`
  is shaped to make that drop-in.
- Authn / authz is out of scope; customer_id is taken from prior tool
  outputs (orders carry it) or session context. The executor resolves
  any `null` customer_id the planner emits before passing to a tool.
  In production this would be replaced by an authenticated session.
- No automated red-team eval set (see `docs/test_plan.md` § 4 for the
  pre-launch checklist).
