"""Find specific transfers in an address's recent history, by counterparty or tx hash."""

from datetime import UTC, datetime

from pydantic import Field

from trace_nexus.clients import etherscan
from trace_nexus.schemas.shared import Transaction
from trace_nexus.tools.findings import ADDRESS_PATTERN, AddressArgs, Finding, amount, make_tool

MAX_RESULTS = 5


class TransferLookupArgs(AddressArgs):
    counterparty: str | None = Field(default=None, pattern=ADDRESS_PATTERN)
    tx_hash: str | None = Field(default=None, pattern=r"^0x[0-9a-f]{64}$")


def _finding(tx_hash: str, moved: str, when: datetime) -> Finding:
    return Finding(
        kind="transaction",
        summary=f"{moved} on {when:%Y-%m-%d %H:%M} UTC.",
        source=f"etherscan:tx/{tx_hash}",
        url=f"https://etherscan.io/tx/{tx_hash}",
    )


def transaction_finding(tx: Transaction) -> Finding:
    moved = f"{amount(tx.value, tx.decimals, tx.token)} from {tx.from_address} to {tx.to_address}"
    return _finding(tx.tx_hash, moved, tx.block_time)


def _record_finding(record: dict) -> Finding:
    decimals, symbol = int(record.get("tokenDecimal", 18)), record.get("tokenSymbol", "ETH")
    value = amount(record["value"], decimals, symbol)
    moved = f"{value} from {record['from'].lower()} to {record['to'].lower()}"
    return _finding(record["hash"], moved, datetime.fromtimestamp(int(record["timeStamp"]), UTC))


def transfer_lookup(
    address: str, counterparty: str | None = None, tx_hash: str | None = None
) -> list[Finding]:
    records = etherscan.get_address_txs(address) + etherscan.get_address_token_transfers(address)
    matches = [
        r
        for r in records
        if (tx_hash and r["hash"].lower() == tx_hash)
        or (counterparty and counterparty in (r["from"].lower(), r["to"].lower()))
    ]
    matches.sort(key=lambda r: -int(r["timeStamp"]))
    return [_record_finding(r) for r in matches[:MAX_RESULTS]]


TOOL = make_tool(
    transfer_lookup,
    TransferLookupArgs,
    "Find an address's transfers with a given counterparty address or tx hash (latest 5).",
    empty="No matching transfers in this address's recent history.",
)
