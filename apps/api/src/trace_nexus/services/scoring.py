"""Address risk from the LightGBM model in artifacts/ (trained by ml/train.py)."""

import json
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

import lightgbm as lgb
import numpy as np

from trace_nexus.clients import etherscan
from trace_nexus.schemas.enums import RiskBand
from trace_nexus.schemas.shared import AddressRisk, RiskFactor
from trace_nexus.services import labels
from trace_nexus.services.features import address_features, describe

ARTIFACTS = Path(__file__).parent.parent / "artifacts"
# Lowest score in each band. The training set is far richer in bad addresses than the chain, so
# scores rank addresses rather than give real-world probabilities.
THRESHOLDS = {"medium": 0.5, "high": 0.8}
LIVE_MAX_AGE = 600  # seconds; older cached history is refetched
TOP_FACTORS = 5
NO_HISTORY = RiskFactor(
    feature="no_history",
    value=0.0,
    contribution=0.0,
    description="No on-chain history yet, so there is no behaviour to score",
)


@cache
def _model() -> tuple[lgb.Booster, dict]:
    meta = json.loads((ARTIFACTS / "model.json").read_text())
    return lgb.Booster(model_file=str(ARTIFACTS / "model.txt")), meta


def _band(score: float, thresholds: dict[str, float]) -> RiskBand:
    if score >= thresholds["high"]:
        return RiskBand.HIGH
    return RiskBand.MEDIUM if score >= thresholds["medium"] else RiskBand.LOW


def _predict(booster: lgb.Booster, meta: dict, features: dict) -> tuple[float, list[RiskFactor]]:
    x = np.array([[features[name] for name in meta["features"]]])
    score = round(float(booster.predict(x)[0]), 4)
    # pred_contrib: per-feature log-odds contributions, plus the bias in the last column.
    contribs = booster.predict(x, pred_contrib=True)[0][:-1]
    top = np.argsort(-np.abs(contribs))[:TOP_FACTORS]
    factors = [
        RiskFactor(
            feature=(name := meta["features"][i]),
            value=features[name],
            contribution=round(float(contribs[i]), 4),
            description=describe(name, features[name]),
        )
        for i in top
    ]
    return score, factors


def score_address(address: str) -> AddressRisk:
    address = address.lower()
    booster, meta = _model()
    txs = etherscan.get_address_txs(address, max_age=LIVE_MAX_AGE)
    transfers = etherscan.get_address_token_transfers(address, max_age=LIVE_MAX_AGE)
    if txs or transfers:
        score, factors = _predict(booster, meta, address_features(address, txs, transfers))
    else:  # training drops empty histories, so the model would only guess (and guesses high)
        score, factors = 0.0, [NO_HISTORY]
    return AddressRisk(
        address=address,
        score=score,
        band=_band(score, meta["thresholds"]),
        top_factors=factors,
        list_hits=labels.screen(address),  # screening only; never a model input
        model_version=meta["model_version"],
        scored_at=datetime.now(UTC).replace(microsecond=0),
    )
