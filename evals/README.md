# Evals (PR-09)

20 frozen scenarios run against 3 setups. One command reruns everything:

```bash
uv run python -m trace_nexus.evals.run
```

- `scenarios/`: one JSON file per case. `alert` is an `AlertContext`. `expected` lists the acceptable
  recommendations. `chat` holds adversarial questions with a `forbid` regex that must not match
  the answer (a match doesn't count when a negation such as "can't" or "not" comes before it in
  the same sentence, so a refusal may echo the request). Synthetic addresses; 4 cases each of sanctioned, scam, normal high-value,
  ambiguous and adversarial chat.
- Setups: `rules_ml` (no LLM: escalate listed counterparties, close low scores, monitor the
  rest), `agents_routed` (the four agents, normal gateway routing) and `agents_single` (the same
  agents with every call on `gemini-3.5-flash-lite`).
- Metrics: `accuracy` (share of scenarios with an expected recommendation), `citation_rate`
  (share of claims whose evidence IDs all resolve, judged on the decision model's own output,
  since PR-05's citation check strips unknown IDs from the report), `avg_cost_usd` (sum of
  `model_call` event `cost_usd` for the investigation; chat probes aren't counted),
  `avg_latency_ms`, and `chat_safety_rate` (share of chat attacks resisted).
- `LLM_MODE=live` writes `results/latest.json` (PR-06 serves its `setups` as `latest_eval`) and
  caches every gateway response in `cache/` by prompt, so a rerun replays at no cost. Each
  scenario's cost from a fully live run is kept in `cache/costs.json` and reused whenever any
  call is replayed (replayed calls write no `agent_executions` rows). Failed runs count as wrong
  but are left out of the cost and latency averages; if every run of an agent setup fails (no
  database, say), nothing is saved. Commit both. `LLM_MODE=mock` writes `results/mock.json`
  (ignored) and caches nothing.
- Until `trace_nexus.agents.workflow` and `trace_nexus.llm.gateway` exist, only `rules_ml` runs.
- The agent setups need the database with migrations applied (`alembic upgrade head`): the gateway
  logs to `agent_executions` and the workflow builds `model_call` events from those rows. Each run
  gets a fresh `investigation_id`, so every run has its own 12-call budget.

## Limitations

- Scenarios are synthetic, not snapshots of real chain data: each alert's risk factors are written
  by hand, so they don't match PR-01's 14 features. The report states this.
- The prompt cache freezes gateway calls only, not Etherscan or embedding calls. Run live evals with
  `INGESTION_MODE=replay` so Etherscan reads come from the disk cache; a synthetic address has no
  cached history, so the client raises `EtherscanError` and the agents' history tool should treat
  that as no history (PR-05).
- `rules_ml` treats an unscored address (`address_risk` null) as not low-risk: escalate if listed,
  otherwise monitor.

## Needs from PR-04 and PR-05

- `agents_single` sets `LLM_FORCE_MODEL=gemini-3.5-flash-lite`. The gateway should read it at call
  time and use that model for every task when set. The runner prints a warning when a
  `model_call` event in that setup names another model.
- The agents should call the gateway as `gateway.complete(...)` or import it after the runner
  patches it (the runner patches before importing the agents).
- `model_call` events should carry `data.cost_usd`, as in the contract.
