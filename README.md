# Trace Nexus

Multi-agent investigation of suspicious Ethereum transfers. Agents recommend; analysts decide.

## Quickstart

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node.js LTS. On macOS, LightGBM also needs
OpenMP: `brew install libomp`.

```bash
cp .env.example .env        # then add your own keys
docker compose up -d db     # Postgres + pgvector
uv sync
uv run pytest
```

Tests create and migrate their own `tracenexus_test` database, and never call Etherscan.

API, from the repo root:

```bash
uv run alembic -c apps/api/alembic.ini upgrade head
uv run python -m trace_nexus.rag.knowledge ingest   # the RAG knowledge base; reruns skip unchanged files
uv run uvicorn trace_nexus.main:app --reload
```

Sign in as `analyst` or `viewer` with the passwords you set in `.env` (`DEMO_ANALYST_PASSWORD`,
`DEMO_VIEWER_PASSWORD`); `APP_SECRET` signs the tokens and must be set.

The API ingests live transfers every minute while it runs: the newest ETH, USDT and USDC
transfers from Etherscan, about 100 a minute kept, every transfer screened against the OFAC and
ScamSniffer lists, and unalerted transfers older than 48 hours pruned. Each new alert's address
gets its ML risk score, and the receivers of the 10 largest new unlisted transfers are scored
too; a high score there opens an `ml_high_risk` alert. Settings in `.env`:

- `INGESTION_ENABLED=false` turns the loop off.
- `INGESTION_MODE=replay` replays the Etherscan responses cached in `data/raw/etherscan/`
  instead of calling Etherscan, for when it's slow or down. Live ingestion keeps only the
  last 48 hours of cached responses.

Every model call goes through the LLM gateway (`trace_nexus/llm/gateway.py`), which logs each
attempt to `agent_executions`. `LLM_MODE=mock` (the default, and always in tests) returns canned
schema instances with no network calls or keys. `LLM_MODE=live` calls Gemini 3.5 Flash-Lite, Llama
3.3 70B and Qwen3 32B with `GEMINI_API_KEY` and `OPENROUTER_API_KEY`. To check both providers with
one real call per model (about $0.001), from the repo root:

```bash
uv run python apps/api/scripts/llm_smoke.py            # add --model gemini-3.5-flash-lite for one model
```

Investigations run as a LangGraph workflow (`trace_nexus/agents/workflow.py`): risk triage,
a small CrewAI behavioral crew, evidence & policy (RAG over `data/knowledge/`), then decision &
review, ending at `awaiting_review`. Agents never change a case's status. Evidence IDs (`E1`, ...)
are assigned in code, and claims citing unknown IDs are dropped. An investigation uses about 5-7
of its 12 gateway calls; in mock mode it runs end to end with no keys.

The knowledge base is a team paraphrase of OFAC's virtual-currency FAQs plus ten team-written
playbooks, all labelled as ours. Embed and store it (gemini-embedding-001, called directly, not
through the gateway; mock mode uses local hashed vectors) after migrating; reruns skip unchanged
files:

```bash
uv run python -m trace_nexus.rag.knowledge ingest   # LLM_MODE=live for real embeddings
```

CrewAI's telemetry is turned off, and tests point `CREWAI_STORAGE_DIR` at a temp folder;
otherwise CrewAI keeps a small local store under your user app-data folder.

Deploying: the API runs on ECS Express Mode, the database on Supabase, and the web app on
Cloudflare Pages. [docs/deploy.md](docs/deploy.md) has every step, the costs and the teardown.
Prepared statements are off (`prepare_threshold=None`), so any Supabase pooler works.

Frontend, in `apps/web`:

```bash
npm install
npm run dev
```

## Risk model

Run from the repo root. `ml/data/dataset.csv` is committed, so retraining needs no Etherscan calls.

```bash
uv run python ml/refresh_lists.py   # new OFAC SDN and ScamSniffer snapshots
uv run python ml/build_dataset.py   # needs ETHERSCAN_API_KEY; about 2 hours on first run
uv run python ml/train.py           # writes the model and ml/metrics.json
```

The API contract lives in [docs/api_contracts.md](docs/api_contracts.md), and the epics in [docs/epics/](docs/epics/).
