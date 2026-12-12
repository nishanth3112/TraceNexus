import json
from datetime import date

import lightgbm as lgb
import numpy as np
import pytest

from trace_nexus.schemas.enums import ListName, RiskBand
from trace_nexus.schemas.shared import ListHit
from trace_nexus.services import scoring
from trace_nexus.services.features import FEATURES

A = "0x" + "a" * 40
B = "0x" + "b" * 40


@pytest.fixture
def model(tmp_path, monkeypatch):
    """A tiny model where zero-value token transfers mean risk, in place of the shipped one."""
    rng = np.random.default_rng(0)
    x = rng.random((400, len(FEATURES)))
    y = (x[:, list(FEATURES).index("zero_value_token_share")] > 0.5).astype(int)
    params = {"objective": "binary", "verbose": -1, "min_data_in_leaf": 5}
    lgb.train(params, lgb.Dataset(x, y), 20).save_model(tmp_path / "model.txt")
    meta = {
        "model_version": "lgbm-test",
        "features": list(FEATURES),
        "thresholds": scoring.THRESHOLDS,
    }
    (tmp_path / "model.json").write_text(json.dumps(meta))
    monkeypatch.setattr(scoring, "ARTIFACTS", tmp_path)
    scoring._model.cache_clear()
    yield
    scoring._model.cache_clear()


@pytest.fixture
def history(monkeypatch):
    """Etherscan stub: one zero-value token transfer to A. Records the max_age it was asked for."""
    ages = []
    transfer = {"from": B, "to": A, "value": "0", "timeStamp": "1000", "contractAddress": B}

    def txs(address, max_age=None):
        ages.append(max_age)
        return []

    def transfers(address, max_age=None):
        ages.append(max_age)
        return [transfer]

    monkeypatch.setattr(scoring.etherscan, "get_address_txs", txs)
    monkeypatch.setattr(scoring.etherscan, "get_address_token_transfers", transfers)
    return ages


def hit():
    return ListHit(address=A, list=ListName.OFAC_SDN, label=None, list_date=date(2026, 1, 1))


def test_score_address(model, history, monkeypatch):
    monkeypatch.setattr(scoring.labels, "screen", lambda address: [])
    risk = scoring.score_address(A.upper().replace("0X", "0x"))
    assert risk.address == A and risk.model_version == "lgbm-test"
    assert risk.score > 0.8 and risk.band == RiskBand.HIGH
    assert history == [scoring.LIVE_MAX_AGE, scoring.LIVE_MAX_AGE]
    sizes = [abs(f.contribution) for f in risk.top_factors]
    assert len(sizes) == 5 and sizes == sorted(sizes, reverse=True)
    top = risk.top_factors[0]
    assert top.feature == "zero_value_token_share" and top.contribution > 0
    assert top.description == "100% of token transfers are zero-value"
    assert risk.list_hits == []


def test_list_hit_is_attached_but_never_changes_the_score(model, history, monkeypatch):
    monkeypatch.setattr(scoring.labels, "screen", lambda address: [])
    clean = scoring.score_address(A)
    monkeypatch.setattr(scoring.labels, "screen", lambda address: [hit()])
    listed = scoring.score_address(A)
    assert listed.list_hits == [hit()]
    assert listed.score == clean.score and listed.top_factors == clean.top_factors


def test_no_history_is_low_risk_not_a_model_guess(monkeypatch):
    # The model never saw an empty history (training drops them) and guesses high on one.
    monkeypatch.setattr(scoring.etherscan, "get_address_txs", lambda a, max_age=None: [])
    monkeypatch.setattr(
        scoring.etherscan, "get_address_token_transfers", lambda a, max_age=None: []
    )
    monkeypatch.setattr(scoring.labels, "screen", lambda address: [hit()])
    risk = scoring.score_address(A)
    assert risk.score == 0.0 and risk.band == RiskBand.LOW
    [factor] = risk.top_factors  # says why it is low, rather than a silent score
    assert factor.feature == "no_history" and factor.contribution == 0.0
    assert risk.list_hits == [hit()]


@pytest.mark.parametrize(
    ("score", "band"), [(0.1, RiskBand.LOW), (0.5, RiskBand.MEDIUM), (0.8, RiskBand.HIGH)]
)
def test_band(score, band):
    assert scoring._band(score, scoring.THRESHOLDS) == band


def test_shipped_model_matches_features():
    meta = json.loads((scoring.ARTIFACTS / "model.json").read_text())
    assert meta["features"] == list(FEATURES)
    assert meta["thresholds"] == scoring.THRESHOLDS
