"""Agent Intelligence summary (docs/api_contracts.md section 4.9): model usage from
agent_executions, plus the latest eval run PR-09 saved."""

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trace_nexus.db.models import AgentExecution as Call
from trace_nexus.schemas.api import IntelligenceSummary, LatestEval, ModelUsage, ReasonCount

# Where PR-09's eval runner writes a live run.
LATEST_EVAL = Path(__file__).resolve().parents[5] / "evals" / "results" / "latest.json"


def _latest_eval() -> LatestEval | None:
    if not LATEST_EVAL.exists():
        return None
    return LatestEval.model_validate_json(LATEST_EVAL.read_text())


def summary(db: Session) -> IntelligenceSummary:
    calls, cost, fallbacks = db.execute(
        select(func.count(), func.sum(Call.cost_usd), func.count().filter(Call.fallback))
    ).one()
    calls_col = func.count().label("calls")
    models = db.execute(
        select(
            Call.model,
            Call.provider,
            calls_col,
            func.sum(Call.input_tokens),
            func.sum(Call.output_tokens),
            func.sum(Call.cost_usd),
            func.avg(Call.latency_ms),
            func.count().filter(~Call.success),
        )
        .group_by(Call.model, Call.provider)
        .order_by(calls_col.desc(), Call.model)
    ).all()
    reasons = db.execute(
        select(Call.reason, calls_col).group_by(Call.reason).order_by(calls_col.desc(), Call.reason)
    ).all()
    return IntelligenceSummary(
        total_calls=calls,
        total_cost_usd=float(cost or 0),
        fallback_rate=fallbacks / calls if calls else 0.0,
        models=[
            ModelUsage(
                model=m,
                provider=p,
                calls=n,
                input_tokens=tin,
                output_tokens=tout,
                cost_usd=float(c),
                avg_latency_ms=round(lat),
                errors=err,
            )
            for m, p, n, tin, tout, c, lat, err in models
        ],
        routing_reasons=[ReasonCount(reason=r, calls=n) for r, n in reasons],
        latest_eval=_latest_eval(),
    )
