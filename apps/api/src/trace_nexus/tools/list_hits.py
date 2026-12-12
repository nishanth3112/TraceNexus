"""Look an address up in the OFAC SDN and ScamSniffer lists (PR-02's screening)."""

from trace_nexus.schemas.shared import ListHit
from trace_nexus.services import screening
from trace_nexus.tools.findings import AddressArgs, Finding, make_tool

LIST_NAMES = {"ofac_sdn": "OFAC SDN", "scamsniffer": "ScamSniffer"}


def hit_finding(hit: ListHit) -> Finding:
    return Finding(
        kind="list_hit",
        summary=(
            f"{hit.address} is on the {LIST_NAMES[hit.list]} list as {hit.label or 'unlabeled'} "
            f"(snapshot of {hit.list_date})."
        ),
        source=f"{hit.list}@{hit.list_date}",
    )


def list_hits(address: str) -> list[Finding]:
    return [hit_finding(hit) for hit in screening.screen(address)]


TOOL = make_tool(
    list_hits,
    AddressArgs,
    "Check whether an Ethereum address is on the OFAC SDN or ScamSniffer list snapshots.",
    empty="No list hits for this address in the current snapshots.",
)
