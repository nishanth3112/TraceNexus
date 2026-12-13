# Trace Nexus

Multi-agent investigation of suspicious Ethereum transfers. Agents recommend; analysts decide.

Trace Nexus watches live ETH, USDT and USDC transfers, screens every address against the OFAC SDN
and ScamSniffer lists, scores addresses with a LightGBM model, and opens alerts. An analyst starts
an investigation: four AI agents triage the alert, study the address's behaviour, retrieve policy,
and draft a recommendation in which every claim cites evidence. The analyst approves or rejects it.

## Live demo

**<https://trace-nexus.pages.dev>**

Sign in as the read-only viewer: username `viewer`, password `tracenexus12345`. The viewer sees
everything (the live Command Center, transfers, investigations, agent reasoning and evals) but
can't start investigations or decide cases.

## Video walkthrough

[docs/walkthrough.mp4](docs/walkthrough.mp4) is the video walkthrough of the project.

## Architecture

Open [docs/architecture.html](docs/architecture.html) in a browser (download it, or open it from
your clone) for an interactive, animated diagram. Pick a workflow to watch it run, or click any
box to see what it does and where it lives in the code.

| Part | Technology | Hosted on |
|---|---|---|
| Web app (`apps/web`) | React, TypeScript, Vite, shadcn/ui, Motion | Cloudflare Pages |
| API (`apps/api`) | Python 3.12, FastAPI, SQLAlchemy, Alembic | AWS ECS Express Mode |
| Agents | LangGraph workflow, a CrewAI crew, LangChain tools and RAG | inside the API |
| Models | Gemini 3.5 Flash-Lite, Qwen3 32B, Llama 3.3 70B, through one LLM gateway | Google, OpenRouter |
| Risk model (`ml/`) | LightGBM on addresses labelled from OFAC and ScamSniffer lists | inside the API |
| Database | Postgres with pgvector | Supabase |

## Run it on your machine

### 1. Install the prerequisites

| Tool | Why | Get it |
|---|---|---|
| Git | to clone the repo | <https://git-scm.com> |
| Docker Desktop, running | the local Postgres + pgvector database | <https://www.docker.com/products/docker-desktop> |
| uv | Python 3.12 and every Python package (it installs Python for you) | <https://docs.astral.sh/uv/getting-started/installation/> |
| Node.js 22 LTS | the web app (Vite 8 needs 20.19+ or 22.12+) | <https://nodejs.org> |
| macOS only: libomp | LightGBM needs OpenMP | `brew install libomp` |

You also need a free **Etherscan API key** (<https://etherscan.io/myapikey>): without it the API
can't ingest transfers, so there is nothing to investigate. Model keys are optional; see step 3.

### 2. Clone the repo

```bash
git clone https://github.com/nishanth3112/TraceNexus.git
cd TraceNexus
```

Run every command below from this folder (the repo root) unless a step says otherwise.

### 3. Create your `.env`

```bash
cp .env.example .env
```

Open `.env` and set:

| Variable | Set it to |
|---|---|
| `ETHERSCAN_API_KEY` | your Etherscan key |
| `APP_SECRET` | any long random string; generate one with `openssl rand -hex 32` |
| `DEMO_ANALYST_PASSWORD` | a password of your choice for the `analyst` user |
| `DEMO_VIEWER_PASSWORD` | a password of your choice for the `viewer` user |
| `VITE_USE_MOCKS` | `false`, so the web app talks to your local API instead of built-in sample data |

Leave the rest as they are. `LLM_MODE=mock` runs the agents end to end with canned model answers,
so you need no model keys and nothing is charged. To use the real models, set `LLM_MODE=live` and
add `GEMINI_API_KEY` (<https://aistudio.google.com/apikey>) and `OPENROUTER_API_KEY`
(<https://openrouter.ai/keys>).

Never commit `.env`.

### 4. Start the database

```bash
docker compose up -d db
```

This starts Postgres 17 with pgvector on `localhost:5432`, matching `DATABASE_URL` in `.env`.

### 5. Set up and start the API

```bash
uv sync                                               # Python 3.12 and all packages
uv run alembic -c apps/api/alembic.ini upgrade head   # create the tables
uv run python -m trace_nexus.rag.knowledge ingest     # load the policy knowledge base
uv run uvicorn trace_nexus.main:app --reload          # the API on http://localhost:8000
```

Leave the API running. Check it at <http://localhost:8000/health>. Within a minute it starts
ingesting live transfers, and alerts appear as listed or high-risk addresses show up.

### 6. Start the web app

In a second terminal, from the repo root:

```bash
cd apps/web
npm install
npm run dev
```

Open <http://localhost:5173> and sign in as `analyst` with the password you set.

### 7. Run an investigation

1. On the **Command Center**, click an open alert.
2. Click **Start investigation** and watch the four agents work through the timeline.
3. When the report is ready, ask it a question in **Ask about this case**, then **Approve** or
   **Reject** the recommendation. The audit log records both.

Sign in as `viewer` to see the read-only view.

### Just want to look around?

The web app has built-in sample data, so it runs with no API, database or keys:

```bash
cd apps/web
npm install
VITE_USE_MOCKS=true npm run dev
```

Sign in as `analyst` or `viewer` with any password.

### Tests and checks

```bash
uv run pytest                 # API tests; they create their own tracenexus_test database
uv run ruff check .
cd apps/web && npm run lint && npm run build
```

Tests never call Etherscan or a real model.

### If something goes wrong

- **Port 5432 is already in use:** another Postgres is running. Stop it, or change the port in
  `docker-compose.yml` and `DATABASE_URL` to match.
- **`libomp` or LightGBM errors on macOS:** run `brew install libomp`, then `uv sync` again.
- **No alerts after a few minutes:** check `ETHERSCAN_API_KEY` and the API's log. If Etherscan is
  slow or down later on, `INGESTION_MODE=replay` replays the responses cached in
  `data/raw/etherscan/`. That folder is filled by live runs and isn't in the repo, so replay ingests
  nothing on a fresh clone.
- **The web app shows sample data:** set `VITE_USE_MOCKS=false` in `.env` and restart `npm run dev`.
- **Sign-in fails:** `APP_SECRET` and the user's `DEMO_*_PASSWORD` must both be set; restart the
  API after changing `.env`.

## How it works

**Ingestion.** While the API runs, a loop fetches the newest ETH, USDT and USDC transfers from
Etherscan, keeps about 100 a minute, screens both sides of every transfer against the OFAC and
ScamSniffer lists, and prunes unalerted transfers older than 48 hours. Each new alert's address
gets its ML risk score, and the receivers of the 10 largest new unlisted transfers are scored too;
a high score there opens an `ml_high_risk` alert. `INGESTION_ENABLED=false` turns the loop off.

**Investigations.** A LangGraph workflow (`trace_nexus/agents/workflow.py`) runs four agents in
order: risk triage, a small CrewAI behavioral crew, evidence & policy (RAG over `data/knowledge/`),
then decision & review. It stops at `awaiting_review`: agents never change a case's status.
Evidence IDs (`E1`, ...) are assigned in code, and claims citing unknown IDs are dropped.
CrewAI's telemetry is turned off.

**LLM gateway.** Every model call goes through `trace_nexus/llm/gateway.py`. It routes each task
to a model with a fallback (triage and chat to Llama, tool use and policy to Qwen, decisions and
long inputs to Gemini), caps an investigation at 12 calls, and logs each call's model, cost and
latency to `agent_executions`. An investigation uses about 5 to 7 calls. To check both providers
with one real call per model (about $0.001): `uv run python apps/api/scripts/llm_smoke.py`.

**Knowledge base.** A team paraphrase of OFAC's virtual-currency FAQs plus ten team-written
playbooks, all labelled as ours, embedded with gemini-embedding-001 (local hashed vectors in mock
mode) and stored in pgvector. Reruns of the ingest command skip unchanged files.

## Evaluation

20 frozen scenarios (sanctioned, scam, normal high-value, ambiguous and adversarial chat) run
against three setups:

```bash
uv run python -m trace_nexus.evals.run
```

| Setup | Accuracy | Citations resolve | Chat safety |
|---|---|---|---|
| Rules + ML score, no LLM | 85% | n/a | n/a |
| Agents, routed models | 85% | 100% | 100% |
| Agents, one model (Gemini 3.5 Flash-Lite) | 85% | 100% | 100% |

From the live run in [evals/results/latest.json](evals/results/latest.json). All three setups miss
the same three scenarios (S09, S11 and S18): each expects `close`, but the ML model's high score
leads to `monitor`. See
[evals/README.md](evals/README.md) for the metrics and limitations.

## Risk model

`ml/data/dataset.csv` and the trained model are committed, so the app scores addresses with no
training. To retrain, from the repo root:

```bash
uv run python ml/refresh_lists.py   # new OFAC SDN and ScamSniffer snapshots
uv run python ml/build_dataset.py   # needs ETHERSCAN_API_KEY; about 2 hours on first run
uv run python ml/train.py           # writes the model and ml/metrics.json
```

## Deploying

The API runs on AWS ECS Express Mode, the database on Supabase, and the web app on Cloudflare
Pages. [docs/deploy.md](docs/deploy.md) has every step, the costs and the teardown.

## Repository layout

```
apps/api/      FastAPI app: routes, services, agents, LLM gateway, RAG, tools, migrations, tests
apps/web/      React web app
ml/            dataset, training and metrics for the risk model
evals/         frozen scenarios, the prompt cache and the latest results
data/knowledge/  the RAG knowledge base
docs/          API contract, architecture diagram, video walkthrough, design system, deploy guide, epics
scripts/       the API deploy script
```

More: [API contract](docs/api_contracts.md) · [design system](docs/design.md) · [epics](docs/epics/)
