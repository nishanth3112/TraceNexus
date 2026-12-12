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
uv run uvicorn trace_nexus.main:app --reload
```

The API ingests live transfers every minute while it runs: the newest ETH, USDT and USDC
transfers from Etherscan, about 100 a minute kept, every transfer screened against the OFAC and
ScamSniffer lists, and unalerted transfers older than 48 hours pruned. Settings in `.env`:

- `INGESTION_ENABLED=false` turns the loop off.
- `INGESTION_MODE=replay` replays the Etherscan responses cached in `data/raw/etherscan/`
  instead of calling Etherscan, for when it's slow or down. Live ingestion keeps only the
  last 48 hours of cached responses.

Deploying on Supabase: use the session pooler or the direct connection. On the transaction pooler,
psycopg needs `prepare_threshold=None`, because that pooler doesn't support prepared statements
(PR-08 sets this).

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
