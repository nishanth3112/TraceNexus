"""The ML risk score of an address (PR-01's score_address, stubbed until PR-01 merges).

score_address matches the contract (docs/api_contracts.md section 5). Without PR-01 it raises
ScoringUnavailable, and the tool reports that there is no score: a score is never invented.
PR-01 can raise EtherscanError (e.g. replay mode with no cached copy); that also means no score.
"""

import logging
from collections.abc import Callable

from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.schemas.shared import AddressRisk
from trace_nexus.tools.findings import AddressArgs, Finding, make_tool

logger = logging.getLogger(__name__)


class ScoringUnavailable(Exception):
    pass


def _load_pr01() -> Callable[[str], AddressRisk] | None:
    try:
        from trace_nexus.services.scoring import score_address as pr01  # PR-01
    except ModuleNotFoundError as exc:
        if exc.name != "trace_nexus.services.scoring":
            raise
        logger.warning("services.scoring is missing (PR-01 not merged): no ML risk scores")
        return None
    return pr01


_pr01 = _load_pr01()


def score_address(address: str) -> AddressRisk:
    if _pr01 is None:
        raise ScoringUnavailable("PR-01 scoring isn't available")
    return _pr01(address)


def risk_finding(risk: AddressRisk) -> Finding:
    factors = "; ".join(f.description for f in risk.top_factors) or "none given"
    return Finding(
        kind="model_score",
        summary=(
            f"ML risk score for {risk.address}: {risk.score:.2f} ({risk.band} band, model "
            f"{risk.model_version}). Top factors: {factors}."
        ),
        source=f"model:{risk.model_version}",
    )


def risk_score(address: str) -> list[Finding]:
    try:
        return [risk_finding(score_address(address))]
    except (ScoringUnavailable, EtherscanError):
        return []


TOOL = make_tool(
    risk_score,
    AddressArgs,
    "Get the ML risk score (0-1), band and top factors for an Ethereum address.",
    empty="No ML risk score is available for this address.",
)
