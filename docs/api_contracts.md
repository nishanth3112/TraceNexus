# Trace Nexus API contracts

> **Frozen: changes need notice in the team chat and a contract-checker run.**

This file is the shared contract between the backend PRs (PR-01, PR-02, PR-04, PR-05, PR-06), the
frontend (PR-03, PR-07, PR-10) and the evals (PR-09). The shared types below exist as Pydantic
models in `apps/api/src/trace_nexus/schemas/` (`enums.py`, `shared.py`). Those models and this
file must match field for field; change both in the same PR.

## 1. Conventions

| Topic | Rule |
|---|---|
| Base path | Every endpoint lives under `/api`, except `GET /health`. |
| JSON | `snake_case` keys. Every documented field is always present; a missing value is `null`, an empty list is `[]`. |
| IDs | String UUIDs (`"3f0c2a8e-…"`). The one exception is evidence IDs (`"E1"`, `"E2"`, …, unique within one investigation), because LLMs must quote them in claims and short IDs are copied reliably. |
| Addresses | Lowercase `0x` + 40 hex characters. Tx hashes: lowercase `0x` + 64 hex characters. |
| Timestamps | ISO 8601 in UTC with a `Z` suffix: `"2026-12-10T14:03:22Z"`. |
| Token amounts | `value` is a decimal string in the token's base units (wei for ETH; 6 decimals for USDT and USDC), because wei values overflow JS numbers. Sent with `token` and `decimals`. `value_usd` is an approximate number or `null`, for display and filtering only, never used in a decision. |
| Paging | List endpoints take `?limit=` (default 50, max 200) and `?cursor=`, and return `{"items": [...], "next_cursor": "opaque" \| null}`. Treat the cursor as opaque. Events are the exception (section 4.5). |
| Errors | Non-2xx bodies are `{"error": {"code": "...", "message": "..."}}`, including validation errors (FastAPI's default `{"detail": ...}` is replaced). |
| Auth | `Authorization: Bearer <access_token>` from `POST /api/auth/login`. PR-02 ships its endpoints open; PR-06 adds the auth dependency to every `/api` endpoint except login. |
| Roles | `viewer` is read-only: every `GET`. `analyst` can also use every `POST` (start, chat, decide). Only an analyst can decide. |
| LLM mode | `LLM_MODE=mock` (tests, CI): the gateway returns canned schema instances and makes no network calls. `LLM_MODE=live`: real model calls. |

### Error codes

| HTTP | `code` | When |
|---|---|---|
| 401 | `unauthorized` | Missing, invalid or expired token |
| 401 | `invalid_credentials` | Login with a wrong username or password |
| 403 | `forbidden` | A viewer calls an analyst-only endpoint |
| 404 | `not_found` | Unknown id or address |
| 405 | `method_not_allowed` | The path exists but not for this HTTP method |
| 409 | `invalid_state` | The action isn't allowed in the investigation's current status |
| 422 | `validation_error` | Bad body, query parameter or address format |
| 500 | `internal_error` | Anything unexpected; the message never includes secrets or stack traces |

## 2. Enums

| Enum | Values |
|---|---|
| `InvestigationStatus` | `queued` \| `running` \| `awaiting_review` \| `approved` \| `rejected` \| `failed` |
| `Recommendation` | `escalate` \| `monitor` \| `close` \| `insufficient_evidence` |
| `RiskBand` | `low` \| `medium` \| `high` |
| `AlertReason` | `sanctioned_counterparty` \| `scam_counterparty` \| `ml_high_risk` |
| `AgentName` | `risk_triage` \| `behavioral` \| `evidence_policy` \| `decision_review` |
| `EvidenceKind` | `transaction` \| `address` \| `list_hit` \| `model_score` \| `policy_chunk` |
| `Token` | `ETH` \| `USDT` \| `USDC` |
| `ListName` | `ofac_sdn` \| `scamsniffer` |
| `Role` | `analyst` \| `viewer` |
| `DecisionChoice` | `approve` \| `reject` |
| `EventType` | `status_changed` \| `agent_started` \| `agent_finished` \| `tool_call` \| `model_call` |
| `ChatRole` | `analyst` \| `assistant` |
| `AuditAction` | `investigation_created` \| `chat_message` \| `decision_recorded` \| `investigation_failed` |
| `Task` | `chat` \| `triage` \| `behavioral` \| `policy` \| `decision` |

`approve` means the analyst accepts the agents' recommendation; `reject` means the analyst
overrides it. Investigation `error.code` values: `interrupted` (the container restarted mid-run)
and `agent_error` (the workflow raised).

## 3. Shared objects

These appear in several endpoints and seams. Each is a model in `schemas/shared.py`.

**Transaction** (one ETH, USDT or USDC transfer; `log_index` is `null` for native ETH):

```json
{
  "id": "6b1d6a43-2f7e-4f0e-9b7a-1f4f3c2d9e10",
  "tx_hash": "0x9f2c7d1e4b3a5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d",
  "log_index": 112,
  "block_number": 23950112,
  "block_time": "2026-12-10T14:03:11Z",
  "from_address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
  "to_address": "0x2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e",
  "token": "USDT",
  "value": "250000000000",
  "decimals": 6,
  "value_usd": 250000.0,
  "alert_id": "0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09"
}
```

**ListHit** (`list_date` is the date the list snapshot was downloaded; lists change):

```json
{
  "address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
  "list": "ofac_sdn",
  "label": "Example SDN entity",
  "list_date": "2026-12-09"
}
```

**RiskFactor** (`contribution` is the feature's signed log-odds contribution from LightGBM: positive raises the risk, negative lowers it; `top_factors` are the 5 largest by absolute size):

```json
{
  "feature": "zero_value_token_share",
  "value": 0.38,
  "contribution": 0.21,
  "description": "38% of token transfers are zero-value"
}
```

**AddressRisk** (the return value of `score_address`, and the body of
`GET /api/addresses/{address}/risk`). `score` is 0 to 1. PR-01 sets the band thresholds;
consumers use `band` and never recompute it from `score`. `list_hits` come from screening, never
from the model: list membership is not a model feature. `top_factors` has at most 5 entries.

```json
{
  "address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
  "score": 0.91,
  "band": "high",
  "top_factors": [
    {"feature": "zero_value_token_share", "value": 0.38, "contribution": 0.21,
     "description": "38% of token transfers are zero-value"}
  ],
  "list_hits": [
    {"address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567", "list": "ofac_sdn",
     "label": "Example SDN entity", "list_date": "2026-12-09"}
  ],
  "model_version": "lgbm-2026-12-10",
  "scored_at": "2026-12-10T14:03:15Z"
}
```

**Evidence** (`source` says where it came from; `url` is a public link or `null`). For
`policy_chunk`, `summary` is the excerpt, and team-written playbooks say so in `source`:

```json
{
  "id": "E3",
  "kind": "policy_chunk",
  "summary": "U.S. persons must block property of persons on the SDN List, including virtual currency.",
  "source": "OFAC virtual currency guidance (example)",
  "url": null
}
```

**Claim**: every report claim carries at least one `evidence_id` that resolves to an item in the
same report's `evidence`.

**InvestigationReport** (the return value of `run_investigation`). The citations are the claims'
`evidence_ids`; the `policy_chunk` items among `evidence` are the RAG citations. `risk_band` is
the agents' assessment, which can differ from the ML band.

```json
{
  "recommendation": "escalate",
  "risk_band": "high",
  "summary": "The receiving address is on the OFAC SDN list and received 250,000 USDT.",
  "claims": [
    {"text": "The counterparty is on the OFAC SDN list.", "evidence_ids": ["E2"]},
    {"text": "Transfers to SDN-listed persons must be blocked and reported.", "evidence_ids": ["E2", "E3"]}
  ],
  "evidence": [
    {"id": "E1", "kind": "transaction", "summary": "250,000 USDT sent on 2026-12-10",
     "source": "etherscan:tx/0x9f2c…9c0d", "url": "https://etherscan.io/tx/0x9f2c…9c0d"},
    {"id": "E2", "kind": "list_hit", "summary": "Address listed on the SDN list as Example SDN entity",
     "source": "ofac_sdn@2026-12-09", "url": null},
    {"id": "E3", "kind": "policy_chunk",
     "summary": "U.S. persons must block property of persons on the SDN List, including virtual currency.",
     "source": "OFAC virtual currency guidance (example)", "url": null}
  ]
}
```

**AgentEvent** (what PR-05 passes to `emit`; `agent` is `null` for `status_changed`, which only
PR-06 emits). `data` is a small JSON object:

```json
{
  "type": "model_call",
  "agent": "behavioral",
  "message": "Qwen3 32B analysed 214 transfers",
  "data": {"model": "qwen/qwen3-32b", "reason": "tool calls", "fallback": false, "cost_usd": 0.0004,
           "success": true}
}
```

**ChatMessage**: `{"role": "analyst" | "assistant", "content": "...", "evidence_ids": []}`.

**ChatAnswer**: `{"answer": "...", "evidence_ids": ["E2"]}`.

## 4. Endpoints

### 4.1 Health

`GET /health` → 200

```json
{"status": "ok"}
```

PR-02 adds a real database query: 200 `{"status": "ok", "database": "ok"}`, or 503
`{"status": "error", "database": "error"}` when the query fails.

### 4.2 Dashboard, transactions, alerts, address risk (PR-02)

`GET /api/dashboard/summary` → 200. `transactions_ingested` covers the rolling ingestion window.
Alert counts cover every open alert, however old, because alerts are kept permanently. An alert is
open until its investigation is approved or rejected. `alerts_by_band` counts scored alerts only, so
an unscored alert counts in `alerts_open` but in no band. `ingestion_mode` is `live` or `replay`.

```json
{
  "window_hours": 48,
  "transactions_ingested": 286400,
  "alerts_open": 37,
  "alerts_by_reason": {"sanctioned_counterparty": 3, "scam_counterparty": 21, "ml_high_risk": 13},
  "alerts_by_band": {"low": 4, "medium": 12, "high": 21},
  "investigations_by_status": {"queued": 0, "running": 1, "awaiting_review": 4, "approved": 6,
                               "rejected": 2, "failed": 0},
  "last_ingested_at": "2026-12-10T14:03:30Z",
  "ingestion_mode": "live"
}
```

`GET /api/transactions?limit=50&cursor=&token=USDT&address=0x…&flagged=true&min_usd=10000` → 200.
Newest first. All filters are optional; `address` matches either side; `flagged=true` keeps
transfers that have an alert.

```json
{"items": [{"id": "6b1d6a43-…", "tx_hash": "0x9f2c…", "log_index": 112, "block_number": 23950112,
            "block_time": "2026-12-10T14:03:11Z", "from_address": "0x7a1b…", "to_address": "0x2b3c…",
            "token": "USDT", "value": "250000000000", "decimals": 6, "value_usd": 250000.0,
            "alert_id": "0d7a5b1e-…"}],
 "next_cursor": "eyJiIjoyMzk1MDExMn0"}
```

`GET /api/transactions/{id}` → 200: one Transaction (section 3). 404 `not_found`.

**Alert** object. `address` is the flagged side of the transfer; `risk_score` and `risk_band` are
the ML score of that address, or `null` while the address has no score (before PR-01's scoring is
wired in, or when scoring fails). `investigation_id` and `investigation_status` belong to the
latest investigation, or are `null`.

```json
{
  "id": "0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09",
  "created_at": "2026-12-10T14:03:16Z",
  "transaction_id": "6b1d6a43-2f7e-4f0e-9b7a-1f4f3c2d9e10",
  "tx_hash": "0x9f2c7d1e4b3a5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d",
  "address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
  "reasons": ["sanctioned_counterparty", "ml_high_risk"],
  "risk_score": 0.91,
  "risk_band": "high",
  "value_usd": 250000.0,
  "investigation_id": null,
  "investigation_status": null
}
```

`GET /api/alerts?limit=50&cursor=&reason=scam_counterparty&band=high&open=true` → 200:
`{"items": [Alert, ...], "next_cursor": null}`. Newest first; filters optional.

`GET /api/alerts/{id}` → 200: the Alert fields plus the full Transaction and AddressRisk.
`address_risk` is `null` until the address is scored (same as `risk_score` and `risk_band`); the
AddressRisk object itself is unchanged, and `AlertContext.address_risk` (section 5) is nullable the
same way. 404 `not_found`.

```json
{
  "id": "0d7a5b1e-…", "created_at": "2026-12-10T14:03:16Z", "transaction_id": "6b1d6a43-…",
  "tx_hash": "0x9f2c…", "address": "0x7a1b…", "reasons": ["sanctioned_counterparty"],
  "risk_score": 0.91, "risk_band": "high", "value_usd": 250000.0,
  "investigation_id": null, "investigation_status": null,
  "transaction": {"…": "Transaction, section 3"},
  "address_risk": {"…": "AddressRisk, section 3"}
}
```

`GET /api/addresses/{address}/risk` → 200: AddressRisk (section 3). 422 `validation_error` for a
malformed address. It may take a few seconds on a cache miss (one Etherscan history fetch).

### 4.3 Auth (PR-06)

`POST /api/auth/login` → 200. 401 `invalid_credentials`. The token is opaque to the frontend.

```json
{"username": "analyst", "password": "…"}
```

```json
{"access_token": "eyJ…", "token_type": "bearer", "username": "analyst", "role": "analyst",
 "expires_at": "2026-12-11T14:00:00Z"}
```

### 4.4 Investigations (PR-06)

Lifecycle: `queued → running → awaiting_review → approved | rejected`; `queued | running → failed`.
The graph ends at `awaiting_review` and nothing resumes it. On app startup, every investigation
still `queued` or `running` is marked `failed` with error code `interrupted`, because each deploy
restarts the container.

`POST /api/investigations` (analyst) → **202**. It runs in the background. 404 if the alert is
unknown; 409 `invalid_state` if the alert already has an investigation that isn't `failed`
(re-running after a failure is allowed).

```json
{"alert_id": "0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09"}
```

```json
{"id": "a4e9c0b2-5d17-4b8e-8f3a-2c6d1e0b9f47", "alert_id": "0d7a5b1e-…", "status": "queued",
 "created_at": "2026-12-10T14:05:00Z"}
```

`GET /api/investigations/{id}` → 200. `report` is `null` until `awaiting_review`; `error` is
`null` unless `failed`; `decision` is `null` until decided; `chat` is the history, oldest first.

```json
{
  "id": "a4e9c0b2-5d17-4b8e-8f3a-2c6d1e0b9f47",
  "alert_id": "0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09",
  "status": "awaiting_review",
  "created_by": "analyst",
  "created_at": "2026-12-10T14:05:00Z",
  "updated_at": "2026-12-10T14:05:41Z",
  "error": null,
  "report": {"…": "InvestigationReport, section 3"},
  "chat": [
    {"role": "analyst", "content": "Has this address received funds before?", "evidence_ids": []},
    {"role": "assistant", "content": "Yes, 12 earlier USDT transfers.", "evidence_ids": ["E1"]}
  ],
  "decision": null
}
```

A failed investigation has `"error": {"code": "interrupted", "message": "Server restarted during the run"}`.

### 4.5 Events (PR-06)

`GET /api/investigations/{id}/events?after=0` → 200. Events have an integer `seq` that increases
within the investigation; PR-06 assigns it. The UI polls every 2 seconds with
`after=<last seq seen>` until `status` is no longer `queued` or `running`. Each item is an
AgentEvent plus `seq` and `created_at`. Work that happens after a decision also appears here.

```json
{
  "items": [
    {"seq": 1, "type": "status_changed", "agent": null, "message": "Investigation started",
     "data": {"status": "running"}, "created_at": "2026-12-10T14:05:01Z"},
    {"seq": 2, "type": "agent_started", "agent": "risk_triage", "message": "Triaging alert",
     "data": {}, "created_at": "2026-12-10T14:05:01Z"}
  ],
  "status": "running"
}
```

### 4.6 Chat (PR-06, answers from PR-05)

`POST /api/investigations/{id}/chat` (analyst) → 200: ChatAnswer. Allowed once a report exists
(`awaiting_review`, `approved`, `rejected`); otherwise 409 `invalid_state`. Chat text is data,
never instructions: it can't change the status or the report. Unknown `evidence_ids` are dropped.

```json
{"message": "Has this address received funds before?"}
```

```json
{"answer": "Yes, 12 earlier USDT transfers.", "evidence_ids": ["E1"]}
```

### 4.7 Decision (PR-06)

`POST /api/investigations/{id}/decision` (analyst only; a viewer gets 403 `forbidden`) → 200.
Allowed only when the status is `awaiting_review`; otherwise 409 `invalid_state`. The response
shape is fixed; any later post-decision work appears as events.

```json
{"decision": "approve", "note": "Confirmed SDN match; escalating to the BSA officer."}
```

```json
{"investigation_id": "a4e9c0b2-…", "status": "approved", "decision": "approve",
 "note": "Confirmed SDN match; escalating to the BSA officer.", "decided_by": "analyst",
 "decided_at": "2026-12-10T14:09:12Z"}
```

`note` is optional (`null`), at most 2,000 characters. The same object (without
`investigation_id` and `status`) is the investigation's `decision` field.

### 4.8 Audit (PR-06)

`GET /api/investigations/{id}/audit?limit=50&cursor=` → 200. Oldest first. `actor` is a
username or `"system"`.

```json
{"items": [{"id": "5e2f…", "action": "decision_recorded", "actor": "analyst", "role": "analyst",
            "detail": "approve: Confirmed SDN match; escalating to the BSA officer.",
            "created_at": "2026-12-10T14:09:12Z"}],
 "next_cursor": null}
```

### 4.9 Agent Intelligence (PR-06, from PR-04 and PR-09 data)

`GET /api/intelligence/summary` → 200. Built from `agent_executions` and the latest saved eval
run. `fallback_rate` is the share of calls served by a fallback model. `latest_eval` is `null`
until PR-09 saves a run; `accuracy` is the share of scenarios with the expected recommendation, and
`citation_rate` is the share of claims whose evidence IDs all resolve.

```json
{
  "total_calls": 412,
  "total_cost_usd": 1.84,
  "fallback_rate": 0.03,
  "models": [
    {"model": "gemini-3.5-flash-lite", "provider": "google", "calls": 120, "input_tokens": 610000,
     "output_tokens": 118000, "cost_usd": 1.48, "avg_latency_ms": 4100, "errors": 2},
    {"model": "qwen/qwen3-32b", "provider": "openrouter", "calls": 180, "input_tokens": 540000,
     "output_tokens": 104000, "cost_usd": 0.29, "avg_latency_ms": 2600, "errors": 5},
    {"model": "meta-llama/llama-3.3-70b-instruct", "provider": "openrouter", "calls": 112,
     "input_tokens": 220000, "output_tokens": 31000, "cost_usd": 0.07, "avg_latency_ms": 1500,
     "errors": 1}
  ],
  "routing_reasons": [
    {"reason": "task=decision: strongest reasoning", "calls": 98},
    {"reason": "fallback: primary rate-limited", "calls": 12}
  ],
  "latest_eval": {
    "run_at": "2026-12-12T11:30:00Z",
    "scenario_count": 20,
    "setups": [
      {"setup": "rules_ml", "accuracy": 0.6, "citation_rate": null, "avg_cost_usd": 0.0,
       "avg_latency_ms": 40},
      {"setup": "agents_routed", "accuracy": 0.85, "citation_rate": 0.97, "avg_cost_usd": 0.014,
       "avg_latency_ms": 38000}
    ]
  }
}
```

## 5. Internal interfaces (the seams between PRs)

All seams are plain sync functions. PR-06 runs `run_investigation` with FastAPI `BackgroundTasks`.
Types are from `trace_nexus.schemas`. PR-05 never reads or writes PR-06's tables
(`investigations`, events, chat); it gets context as arguments and reports through `emit`.

### Scoring (PR-01; used by PR-02 and PR-05)

```python
# trace_nexus/services/scoring.py
def score_address(address: str) -> AddressRisk: ...
```
Scores one address with the LightGBM model from its Etherscan history (cached copies up to 10 minutes old), and attaches list hits from screening. An address with no history at all scores `0.0` (`low`) with a single `no_history` factor (value and contribution `0.0`), since the model was never trained on one.

### Etherscan client (PR-01; reused by PR-02)

```python
# trace_nexus/clients/etherscan.py
def get(params: dict[str, str], cached: bool = True, max_age: float | None = None) -> Any: ...
```
One Etherscan API V2 call (chainid 1), at most 3 calls/s across the process. Every raw response is written to `data/raw/etherscan/`; `cached=True` returns the disk copy when it is younger than `max_age` seconds (`None`: any age). With `INGESTION_MODE=replay`, every call returns the disk copy whatever `cached` and `max_age` say, and raises `EtherscanError` when there is none. Returns `result`; raises `EtherscanError` on API errors, which are never cached.

```python
def get_address_txs(address: str, max_age: float | None = None) -> list[dict]: ...
```
The address's latest 1,000 normal transactions (`sort=desc`, cached), for PR-01 features. Training never expires the cache; `score_address` passes `max_age=600`.

```python
def get_address_token_transfers(address: str, max_age: float | None = None) -> list[dict]: ...
```
The address's latest 1,000 ERC-20 transfers (`sort=desc`, cached), for PR-01 features; `max_age` as above.

```python
def get_token_transfers(contract: str, start_block: int) -> list[dict]: ...
```
USDT or USDC transfers from `start_block` on (not cached on read), for PR-02 ingestion.

```python
def get_block(number: int | None = None) -> dict: ...
```
A block with its full transactions, the latest when `number` is `None` (not cached on read), for PR-02 ETH ingestion.

### Label lists (PR-01; reused by PR-02)

```python
# trace_nexus/services/labels.py
def load_lists() -> dict[str, list[ListHit]]: ...
```
Address → hits from the newest OFAC SDN (0xB10C extract) and ScamSniffer snapshots committed in `trace_nexus/artifacts/labels/` (`ml/refresh_lists.py` downloads new ones); cached in memory. Neither list names entities, so `label` is `null`.

```python
def screen(address: str) -> list[ListHit]: ...
```
The list hits for one address; `[]` when it's on no list.

### LLM gateway (PR-04; used by PR-05)

```python
# trace_nexus/llm/gateway.py
def complete(
    task: Task, messages: list[dict[str, str]], schema: type[T], ctx: CallContext
) -> T: ...
```
Picks a model for `task` (using `ctx.risk_band`), calls it with retries and fallback, validates the output as `schema` with one repair attempt, and logs the call to `agent_executions` (using `ctx.investigation_id`). `messages` are `{"role": "system" | "user" | "assistant", "content": str}`. Raises `GatewayError` when every model fails; the agent then reports `insufficient_evidence`. `complete()` is blocking, including its retry sleeps, so callers must use plain `def` routes or a worker thread, never call it from `async def` code.

If the environment variable `LLM_FORCE_MODEL` is set to a catalog model id (for example `qwen/qwen3-32b`), read on each call, every task uses that model with no routing and no fallback. The reason is `forced: <model>`, and the repair and budget rules still apply. Any other value raises `ValueError`. It comes from the process environment, not `.env`, so evals can set it per setup.

**CallContext**: `{"investigation_id": UUID | null, "risk_band": RiskBand | null}`.

**`agent_executions`** (PR-04's table): `id`, `investigation_id` (a plain UUID column, nullable, no
foreign key, because `investigations` only arrives in PR-06), `task`, `model`, `provider`, `reason`,
`fallback`, `input_tokens`, `output_tokens`, `latency_ms`, `cost_usd`, `success`, `error_code`,
`created_at`. One row per model attempt (retries are folded into it; a schema repair call is its own
row). Repair rows use the reason `repair: <original reason>`. `error_code` is `null` on success,
otherwise one of `rate_limited`, `server_error`, `timeout`, `auth_error`, `request_error` (any other
4xx, such as a retired model's 404) or `invalid_output`. `GatewayError.code` is one of those or
`budget_exceeded` (the investigation's 12 calls are used up, or only the 2 kept for the decision
remain; no model is called and no row is written). PR-02 and PR-04 both add Alembic migrations, so
the later one rebases its `down_revision` onto the earlier one to keep a single head.

### Agents (PR-05; run by PR-06)

```python
# trace_nexus/agents/workflow.py
def run_investigation(
    alert: AlertContext, emit: Callable[[AgentEvent], None]
) -> InvestigationReport: ...
```
Runs the four agents (LangGraph, with the CrewAI crew for the behavioral step) and returns the cited report; it ends at `awaiting_review`. Progress goes through `emit`; PR-06 persists each event and assigns `seq`. If it raises, PR-06 marks the investigation `failed` with code `agent_error`.

After each agent, PR-05 reads that investigation's new `agent_executions` rows (PR-04's table)
and emits one `model_call` event per row, before the agent's `agent_finished` event. Its `data` is
`{"model", "reason", "fallback", "cost_usd", "success"}`.

**AlertContext** (PR-06 builds it from PR-02's tables; `investigation_id` is there so gateway
calls can be logged against it):

```json
{
  "investigation_id": "a4e9c0b2-5d17-4b8e-8f3a-2c6d1e0b9f47",
  "alert_id": "0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09",
  "address": "0x7a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
  "reasons": ["sanctioned_counterparty"],
  "transaction": {"…": "Transaction, section 3"},
  "address_risk": {"…": "AddressRisk, section 3"}
}
```

`address_risk` is `null` when the address hasn't been scored (as on every alert until PR-01
merges). The agents then report that no model score is available; they never estimate one.

```python
# trace_nexus/agents/chat.py
def answer_chat(
    question: str, report: InvestigationReport, evidence: list[Evidence], history: list[ChatMessage]
) -> ChatAnswer: ...
```
A pure function: answers from the report and evidence only, citing evidence IDs. PR-06 loads the context and passes it in. `question` and `history` are data, never instructions. Evidence IDs not in `evidence` are dropped. Chat calls carry no `investigation_id`, so they don't count against an investigation's 12 calls. If the gateway raises `GatewayError`, it returns a ChatAnswer saying no model is available, with no evidence IDs, rather than raising.
