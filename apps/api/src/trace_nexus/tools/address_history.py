"""Summarize an address's recent history from Etherscan (PR-02's cached client)."""

from datetime import UTC, datetime

from trace_nexus.clients import etherscan
from trace_nexus.tools.findings import AddressArgs, Finding, amount, make_tool

FAN_OUT_SECONDS = 24 * 3600


def _day(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d")


def _fan_out(address: str, transfers: list[dict]) -> str:
    """After the largest incoming token transfer, how many new addresses got funds within 24h."""
    incoming = [t for t in transfers if t["to"].lower() == address and int(t["value"]) > 0]
    if not incoming:
        return ""
    biggest = max(incoming, key=lambda t: int(t["value"]) / 10 ** int(t["tokenDecimal"]))
    start = int(biggest["timeStamp"])
    seen = {t["from"].lower() for t in transfers if int(t["timeStamp"]) < start} | {
        t["to"].lower() for t in transfers if int(t["timeStamp"]) < start
    }
    new = {
        t["to"].lower()
        for t in transfers
        if t["from"].lower() == address
        and start < int(t["timeStamp"]) <= start + FAN_OUT_SECONDS
        and t["to"].lower() not in seen
    }
    received = amount(biggest["value"], int(biggest["tokenDecimal"]), biggest["tokenSymbol"])
    return (
        f" After the largest incoming transfer ({received} on {_day(start)}), funds went to "
        f"{len(new)} new addresses within 24 hours."
    )


def address_history(address: str) -> list[Finding]:
    txs = etherscan.get_address_txs(address)
    transfers = etherscan.get_address_token_transfers(address)
    everything = txs + transfers
    source = {
        "source": f"etherscan:address/{address}",
        "url": f"https://etherscan.io/address/{address}",
    }
    if not everything:
        return [
            Finding(
                kind="address", summary=f"{address} has no transactions on Etherscan.", **source
            )
        ]
    times = [int(r["timeStamp"]) for r in everything]
    outgoing = sum(r["from"].lower() == address for r in everything)
    counterparties = {
        r["to"].lower() if r["from"].lower() == address else r["from"].lower() for r in everything
    }
    zero_share = sum(t["value"] == "0" for t in transfers) / len(transfers) if transfers else 0.0
    summary = (
        f"History of {address} (latest records): {len(txs)} ETH transactions and "
        f"{len(transfers)} token transfers from {_day(min(times))} to {_day(max(times))}; "
        f"{len(everything) - outgoing} in, {outgoing} out, {len(counterparties)} distinct "
        f"counterparties; {zero_share:.0%} of token transfers are zero-value."
        + _fan_out(address, transfers)
    )
    return [Finding(kind="address", summary=summary, **source)]


TOOL = make_tool(
    address_history,
    AddressArgs,
    "Summarize an Ethereum address's recent ETH and token history: counts, dates, counterparties, "
    "zero-value transfers and fan-out after its largest incoming transfer.",
    empty="No history found.",
)
