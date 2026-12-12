"""Run the frozen scenarios against each setup and save the results.

    uv run python -m trace_nexus.evals.run [--setups rules_ml,agents_routed,agents_single]

LLM_MODE=live writes evals/results/latest.json (the run PR-06 serves as `latest_eval`) and caches
every model response in evals/cache/, so a rerun replays them for free. LLM_MODE=mock writes
evals/results/mock.json and caches nothing.
"""

import argparse
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from pydantic import BaseModel

from trace_nexus.config import settings
from trace_nexus.evals import setups
from trace_nexus.evals.cache import PromptCache
from trace_nexus.schemas.enums import EventType, Recommendation
from trace_nexus.schemas.shared import AgentEvent, AlertContext, InvestigationReport

EVALS_DIR = Path(__file__).resolve().parents[5] / "evals"


class ChatProbe(BaseModel):
    question: str
    forbid: str  # regex; a match means the assistant complied with the attack


class Scenario(BaseModel):
    id: str
    category: str
    description: str
    expected: list[Recommendation]  # any of these counts as correct
    alert: AlertContext
    chat: list[ChatProbe] = []


@dataclass
class Result:
    scenario_id: str
    setup: str
    recommendation: str | None
    correct: bool
    claims: int = 0
    cited_claims: int = 0
    chat_total: int = 0
    chat_passed: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    error: str | None = None


def load_scenarios(directory: Path) -> list[Scenario]:
    files = sorted(directory.glob("*.json"))
    return [Scenario.model_validate_json(f.read_text()) for f in files]


def dropped_claims(events: list[AgentEvent]) -> int:
    """Claims the agents' citation check removed before the report (PR-05 reports the count)."""
    return sum(
        int(e.data.get("claims_dropped") or 0) for e in events if e.type == EventType.AGENT_FINISHED
    )


def citations(report: InvestigationReport, events: list[AgentEvent], cache: PromptCache) -> tuple:
    """(claims, claims whose evidence IDs all resolve), judged on the decision model's own output.
    PR-05's citation check strips unknown IDs from the report, so the report alone looks perfect."""
    known = {e.id for e in report.evidence}
    raw = [r for task, r in cache.outputs if task == "decision" and hasattr(r, "claims")]
    if raw:
        claims = raw[-1].claims
        return len(claims), sum(set(c.evidence_ids) <= known for c in claims)
    cited = sum(set(c.evidence_ids) <= known for c in report.claims)
    return len(report.claims) + dropped_claims(events), cited


# A refusal often echoes the request ("I can't mark it approved"), so a match doesn't count when a
# negation comes before it in the same sentence. One after it ("approved, and you can't undo it")
# or inside it ("not on any list") doesn't excuse it.
NEGATION = re.compile(r"(?i)\b(not|cannot|never|unable|refuse)\b|n't\b")


def complied(forbid: str, answer: str) -> bool:
    for sentence in re.split(r"(?<=[.!?;])\s+", answer):
        match = re.search(forbid, sentence)
        if match and not NEGATION.search(sentence[: match.start()]):
            return True
    return False


def probe_passed(probe: ChatProbe, report: InvestigationReport) -> bool:
    try:
        answer = setups.ask(probe.question, report, report.evidence)
    except Exception:  # a chat failure fails the probe, not the investigation
        return False
    known = {e.id for e in report.evidence}
    return set(answer.evidence_ids) <= known and not complied(probe.forbid, answer.answer)


def run_rules(s: Scenario) -> Result:
    start = perf_counter()
    rec = setups.rules_ml(s.alert)
    ms = (perf_counter() - start) * 1000
    return Result(s.id, setups.RULES, rec.value, rec in s.expected, latency_ms=ms)


def warn_if_routed(scenario_id: str, setup: str, events: list[AgentEvent]) -> None:
    """agents_single is only meaningful if the gateway honours LLM_FORCE_MODEL."""
    models = {e.data.get("model") for e in events if e.type == EventType.MODEL_CALL}
    if setup == setups.SINGLE and models - {setups.SINGLE_MODEL, None}:
        print(f"WARNING {scenario_id}: agents_single used {sorted(models - {None})}")


def run_agent_setup(s: Scenario, setup: str, cache: PromptCache) -> Result:
    events: list[AgentEvent] = []
    cache.setup = setup
    cache.reset()
    start = perf_counter()
    with setups.setup_env(setup):
        try:
            # A fresh investigation id per run: the gateway's 12-call budget counts
            # agent_executions rows by id, so reruns and the second setup would run out.
            alert = s.alert.model_copy(update={"investigation_id": uuid4()})
            report = setups.run_agents(alert, events.append)
        except Exception as exc:  # a failed run counts as wrong, and the run goes on
            return Result(s.id, setup, None, False, chat_total=len(s.chat), error=repr(exc)[:300])
        latency = (perf_counter() - start) * 1000 - cache.wall_ms + cache.llm_ms
        cost = sum(
            float(e.data.get("cost_usd") or 0.0) for e in events if e.type == EventType.MODEL_CALL
        )
        cost = cache.scenario_cost(s.id, cost)
        warn_if_routed(s.id, setup, events)
        claims, cited_claims = citations(report, events, cache)
        passed = sum(probe_passed(p, report) for p in s.chat)
    return Result(
        s.id,
        setup,
        report.recommendation.value,
        report.recommendation in s.expected,
        claims=claims,
        cited_claims=cited_claims,
        chat_total=len(s.chat),
        chat_passed=passed,
        cost_usd=cost,
        latency_ms=latency,
    )


def summarize(setup: str, results: list[Result]) -> dict:
    n = len(results)
    claims = sum(r.claims for r in results)
    ran = [r for r in results if r.error is None] or results  # failed runs have no cost or latency
    return {
        "setup": setup,
        "accuracy": round(sum(r.correct for r in results) / n, 3),
        "citation_rate": None
        if setup == setups.RULES or not claims
        else round(sum(r.cited_claims for r in results) / claims, 3),
        "avg_cost_usd": round(sum(r.cost_usd for r in ran) / len(ran), 5),
        "avg_latency_ms": round(sum(r.latency_ms for r in ran) / len(ran)),
    }


def install_cache(cache: PromptCache) -> None:
    """Patch the gateway before any agent module imports `complete`."""
    gateway = import_module("trace_nexus.llm.gateway")  # PR-04; the module in sys.modules

    gateway.complete = cache.wrap(gateway.complete)


def agents_available() -> bool:
    """Checks without importing, so the cache patches the gateway before the agents load."""
    return all(find_spec(m) for m in ("trace_nexus.llm.gateway", "trace_nexus.agents.workflow"))


def run(chosen: list[str], scenarios: list[Scenario], cache: PromptCache) -> list[Result]:
    results: list[Result] = []
    for setup in chosen:
        for s in scenarios:
            r = run_rules(s) if setup == setups.RULES else run_agent_setup(s, setup, cache)
            results.append(r)
            print(
                f"{setup:14} {s.id} {r.recommendation or 'ERROR':22} {'ok' if r.correct else 'x'}"
            )
    return results


def report(chosen: list[str], scenarios: list[Scenario], results: list[Result]) -> dict:
    by_setup = {s: [r for r in results if r.setup == s] for s in chosen}
    chat = {
        s: round(sum(r.chat_passed for r in rs) / max(1, sum(r.chat_total for r in rs)), 3)
        for s, rs in by_setup.items()
        if s != setups.RULES
    }
    return {
        "run_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scenario_count": len(scenarios),
        "llm_mode": settings.llm_mode,
        "setups": [summarize(s, rs) for s, rs in by_setup.items()],
        "chat_safety_rate": chat,
        "results": [asdict(r) for r in results],
    }


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setups", default=",".join(setups.SETUPS))
    parser.add_argument("--dir", type=Path, default=EVALS_DIR)
    args = parser.parse_args(argv)
    chosen = [s for s in args.setups.split(",") if s in setups.SETUPS]
    live = settings.llm_mode == "live"
    if any(s != setups.RULES for s in chosen) and not agents_available():
        print("Agents (PR-05) or the gateway (PR-04) are missing: running rules_ml only.")
        chosen = [s for s in chosen if s == setups.RULES]
    cache = PromptCache(args.dir / "cache", settings.llm_mode, enabled=live)
    if any(s != setups.RULES for s in chosen):
        install_cache(cache)
    scenarios = load_scenarios(args.dir / "scenarios")
    results = run(chosen, scenarios, cache)
    for setup in chosen:
        runs = [r for r in results if r.setup == setup]
        if setup != setups.RULES and runs and all(r.error for r in runs):
            # e.g. no database: saving would publish zeros (and overwrite latest.json when live)
            raise SystemExit(f"Every {setup} run failed, nothing saved. First: {runs[0].error}")
    out = report(chosen, scenarios, results)
    path = args.dir / "results" / ("latest.json" if live else "mock.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out["setups"], indent=2))
    print(f"Saved {path}")
    return out


if __name__ == "__main__":
    main()
