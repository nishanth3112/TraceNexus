# Trace Nexus

Multi-agent investigation of suspicious Ethereum transfers. Agents recommend; analysts decide.

## Quickstart

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node.js LTS.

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

The API contract lives in [docs/api_contracts.md](docs/api_contracts.md), and the epics in [docs/epics/](docs/epics/).
