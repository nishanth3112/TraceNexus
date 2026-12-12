"""Train the address risk model and compare it with two baselines on a held-out test set.

Run from the repo root: uv run python ml/train.py
Reads ml/data/dataset.csv; writes the model to the app's artifacts/ and results to ml/metrics.json.
"""

import csv
import json
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np

from trace_nexus.services.features import FEATURES
from trace_nexus.services.scoring import ARTIFACTS, THRESHOLDS

SEED = 42
TEST_SHARE = 0.3
TOP_K = 100
CLOSE_PR_AUC = 0.05  # activity-only within this of the full model counts as "close"
ACTIVITY_FEATURES = ["n_txs", "active_days"]
# Fixed before training, never tuned on the test set: (feature, threshold, fires when above?)
RULES = [
    ("zero_value_token_share", 0.2, True),
    ("active_days", 30, False),
    ("pass_through_share", 0.5, True),
    ("failed_share", 0.1, True),
]
PARAMS = {
    "objective": "binary",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_data_in_leaf": 20,
    "seed": SEED,
    "deterministic": True,
    "verbose": -1,
}
ROUNDS = 300
DATASET = Path("ml/data/dataset.csv")
METRICS = Path("ml/metrics.json")


def load() -> tuple[np.ndarray, np.ndarray]:
    with DATASET.open() as f:
        rows = list(csv.DictReader(f))
    x = np.array([[float(r[name]) for name in FEATURES] for r in rows])
    return x, np.array([int(r["label"]) for r in rows])


def split(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Stratified: the same share of bad addresses in train and test."""
    rng = np.random.default_rng(SEED)
    test = np.concatenate(
        [
            rng.permutation(idx)[: round(len(idx) * TEST_SHARE)]
            for idx in (np.flatnonzero(y == 0), np.flatnonzero(y == 1))
        ]
    )
    is_test = np.zeros(len(y), dtype=bool)
    is_test[test] = True
    return np.flatnonzero(~is_test), np.flatnonzero(is_test)


def average_precision(y: np.ndarray, s: np.ndarray) -> float:
    """PR-AUC as average precision, with tied scores counted as one threshold."""
    order = np.argsort(-s, kind="stable")
    y, s = y[order], s[order]
    last = np.r_[s[1:] != s[:-1], True]
    tp = np.cumsum(y)[last]
    precision = tp / (np.flatnonzero(last) + 1)
    recall = tp / y.sum()
    return float(np.sum(np.diff(np.r_[0.0, recall]) * precision))


def top_k(y: np.ndarray, s: np.ndarray) -> dict[str, float]:
    hits = y[np.argsort(-s, kind="stable")[:TOP_K]].sum()
    return {"recall_at_100": hits / y.sum(), "precision_at_100": hits / TOP_K}


def evaluate(y: np.ndarray, s: np.ndarray) -> dict[str, float]:
    return {"pr_auc": average_precision(y, s), **top_k(y, s)}


def rules_score(x: np.ndarray) -> np.ndarray:
    cols = list(FEATURES)
    fired = [
        (x[:, cols.index(f)] > t) if above else (x[:, cols.index(f)] < t) for f, t, above in RULES
    ]
    return np.sum(fired, axis=0).astype(float)


def bands(y: np.ndarray, s: np.ndarray) -> dict[str, dict[str, float]]:
    out = {}
    for band, cutoff in THRESHOLDS.items():
        flagged = s >= cutoff
        out[band] = {
            "cutoff": cutoff,
            "precision": float(y[flagged].mean()) if flagged.any() else 0.0,
            "recall": float(y[flagged].sum() / y.sum()),
        }
    return out


def report(results: dict[str, dict[str, float]], n_bad: int, note: str) -> None:
    ceiling = min(1.0, TOP_K / n_bad)
    print(
        f"Test set: {n_bad} bad addresses, so recall@100 can be at most 100/{n_bad} = {ceiling:.3f}"
    )
    print(f"{'model':15} {'PR-AUC':>7} {'recall@100':>11} {'ceiling':>8} {'precision@100':>14}")
    for name, m in results.items():
        pr_auc, recall, precision = m["pr_auc"], m["recall_at_100"], m["precision_at_100"]
        print(f"{name:15} {pr_auc:7.3f} {recall:11.3f} {ceiling:8.3f} {precision:14.3f}")
    print(note)


def main() -> None:
    x, y = load()
    train, test = split(y)
    cols = [list(FEATURES).index(f) for f in ACTIVITY_FEATURES]
    full = lgb.train(PARAMS, lgb.Dataset(x[train], y[train], feature_name=list(FEATURES)), ROUNDS)
    activity = lgb.train(PARAMS, lgb.Dataset(x[train][:, cols], y[train]), ROUNDS)
    s_full = full.predict(x[test])
    results = {
        "lightgbm": evaluate(y[test], s_full),
        "activity_only": evaluate(y[test], activity.predict(x[test][:, cols])),
        "rules": evaluate(y[test], rules_score(x[test])),
    }
    n_bad = int(y[test].sum())
    gap = results["lightgbm"]["pr_auc"] - results["activity_only"]["pr_auc"]
    note = (
        f"Activity-only PR-AUC is within {CLOSE_PR_AUC} of the full model: most of the signal is "
        "how active an address is, not how it behaves."
        if gap < CLOSE_PR_AUC
        else f"The full model beats activity-only by {gap:.3f} PR-AUC."
    )
    version = f"lgbm-{date.today()}"
    metrics = {
        "model_version": version,
        "rows": {"train": len(train), "test": len(test), "test_bad": n_bad},
        "recall_at_100_ceiling": min(1.0, TOP_K / n_bad),
        "models": results,
        "bands": bands(y[test], s_full),
        "note": note,
    }

    report(results, n_bad, note)

    full.save_model(ARTIFACTS / "model.txt")
    meta = {"model_version": version, "features": list(FEATURES), "thresholds": THRESHOLDS}
    (ARTIFACTS / "model.json").write_text(json.dumps(meta, indent=2) + "\n")
    METRICS.write_text(json.dumps(metrics, indent=2) + "\n")
    print(f"Saved {ARTIFACTS / 'model.txt'} and {METRICS}")


if __name__ == "__main__":
    main()
