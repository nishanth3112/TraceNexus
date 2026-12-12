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

Frontend, in `apps/web`:

```bash
npm install
npm run dev
```

## Risk model

Run from the repo root. `ml/data/dataset.csv` is committed, so retraining needs no Etherscan calls.

```bash
uv run python ml/refresh_lists.py   # new OFAC SDN and ScamSniffer snapshots
uv run python ml/build_dataset.py   # needs ETHERSCAN_API_KEY; about an hour on first run
uv run python ml/train.py           # writes the model and ml/metrics.json
```

The API contract lives in [docs/api_contracts.md](docs/api_contracts.md), and the epics in [docs/epics/](docs/epics/).
