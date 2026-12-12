from datetime import UTC

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trace_nexus.config import settings
from trace_nexus.db.models import Alert, IngestionState, Investigation, Transaction
from trace_nexus.schemas.api import DashboardSummary
from trace_nexus.schemas.enums import AlertReason, InvestigationStatus, RiskBand
from trace_nexus.services.alerts import IS_OPEN
from trace_nexus.services.ingestion import WINDOW, prune_anchor


def summary(db: Session) -> DashboardSummary:
    """Transactions count within the rolling window; alerts are all open alerts, however old.
    Unscored alerts count as open but in no band."""
    since = prune_anchor(db) - WINDOW
    ingested = db.scalar(select(func.count()).where(Transaction.block_time >= since))
    alerts_open = db.scalar(select(func.count()).select_from(Alert).where(IS_OPEN))
    by_status = dict(
        db.execute(select(Investigation.status, func.count()).group_by(Investigation.status)).all()
    )
    by_reason = {
        reason: db.scalar(select(func.count()).where(Alert.reasons.contains([reason.value])))
        for reason in AlertReason
    }
    band_counts = dict(
        db.execute(select(Alert.risk_band, func.count()).group_by(Alert.risk_band)).all()
    )
    last_run = db.scalar(select(func.max(IngestionState.last_run_at)))
    return DashboardSummary(
        window_hours=int(WINDOW.total_seconds() // 3600),
        transactions_ingested=ingested or 0,
        alerts_open=alerts_open or 0,
        alerts_by_reason={r: n or 0 for r, n in by_reason.items()},
        alerts_by_band={band: band_counts.get(band.value, 0) for band in RiskBand},
        investigations_by_status={s: by_status.get(s.value, 0) for s in InvestigationStatus},
        last_ingested_at=last_run.astimezone(UTC).replace(microsecond=0) if last_run else None,
        ingestion_mode=settings.ingestion_mode,
    )
