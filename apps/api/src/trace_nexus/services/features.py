"""Address features from Etherscan history. Training (ml/) and serving (scoring.py) both use this,
so they can't drift. List membership is never a feature."""

from bisect import bisect_right
from statistics import median

WEI = 10**18
PASS_THROUGH_SECONDS = 3600

# Feature name -> description template; the order here is the model's column order.
FEATURES = {
    "n_txs": "{v:.0f} normal transactions (latest 1,000 fetched)",
    "n_token_transfers": "{v:.0f} token transfers (latest 1,000 fetched)",
    "active_days": "Active over {v:.0f} days",
    "txs_per_active_day": "{v:.1f} transactions per active day",
    "median_gap_hours": "{v:.1f} hours between transactions (median)",
    "unique_counterparties": "{v:.0f} unique counterparties",
    "incoming_share": "{v:.0%} of transactions are incoming",
    "failed_share": "{v:.0%} of sent transactions failed",
    "contract_call_share": "{v:.0%} of sent transactions call a contract",
    "distinct_tokens": "{v:.0f} distinct tokens transferred",
    "eth_received": "{v:,.2f} ETH received",
    "eth_sent": "{v:,.2f} ETH sent",
    "zero_value_token_share": "{v:.0%} of token transfers are zero-value",
    "pass_through_share": "{v:.0%} of ETH sent left within 1 hour of ETH arriving",
}


def describe(feature: str, value: float) -> str:
    return FEATURES[feature].format(v=value)


def _share(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else 0.0


def _timing(times: list[int]) -> dict[str, float]:
    times = sorted(times)
    active_days = (times[-1] - times[0]) / 86400 if times else 0.0
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    return {
        "active_days": active_days,
        "txs_per_active_day": len(times) / max(active_days, 1.0),
        "median_gap_hours": median(gaps) / 3600 if gaps else 0.0,
    }


def _pass_through_share(address: str, txs: list[dict]) -> float:
    """Share of outgoing ETH sent within an hour after some ETH came in."""
    ok = [t for t in txs if t["isError"] == "0" and int(t["value"]) > 0]
    incoming = sorted(int(t["timeStamp"]) for t in ok if t["to"].lower() == address)
    outgoing = [int(t["timeStamp"]) for t in ok if t["from"].lower() == address]
    quick = []
    for ts in outgoing:
        i = bisect_right(incoming, ts)
        quick.append(i > 0 and ts - incoming[i - 1] <= PASS_THROUGH_SECONDS)
    return _share(quick)


def address_features(address: str, txs: list[dict], transfers: list[dict]) -> dict[str, float]:
    address = address.lower()
    rows = txs + transfers
    sent = [t for t in txs if t["from"].lower() == address]
    ok = [t for t in txs if t["isError"] == "0"]
    counterparties = {t["from"].lower() for t in rows} | {(t["to"] or "").lower() for t in rows}
    return {
        "n_txs": float(len(txs)),
        "n_token_transfers": float(len(transfers)),
        **_timing([int(t["timeStamp"]) for t in rows]),
        "unique_counterparties": float(len(counterparties - {address, ""})),
        "incoming_share": _share([(t["to"] or "").lower() == address for t in rows]),
        "failed_share": _share([t["isError"] == "1" for t in sent]),
        "contract_call_share": _share([t["input"] not in ("", "0x") for t in sent]),
        "distinct_tokens": float(len({t["contractAddress"].lower() for t in transfers})),
        "eth_received": sum(int(t["value"]) for t in ok if t["to"].lower() == address) / WEI,
        "eth_sent": sum(int(t["value"]) for t in ok if t["from"].lower() == address) / WEI,
        "zero_value_token_share": _share([t["value"] == "0" for t in transfers]),
        "pass_through_share": _pass_through_share(address, txs),
    }
