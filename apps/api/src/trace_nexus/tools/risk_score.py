"""The ML risk score of an address, from PR-01's score_address.

A score is never invented: if Etherscan fails (e.g. replay mode with no cached copy), the tool
reports that there is no score. Any other scoring error also means no score, but it is logged and
the tool fails with "scoring failed: <ExceptionType>", which the agent timeline shows.
"""

import logging

from langchain_core.tools import ToolException

from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.schemas.shared import AddressRisk
from trace_nexus.services.scoring import score_address
from trace_nexus.tools.findings import AddressArgs, Finding, make_tool

logger = logging.getLogger(__name__)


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
    except EtherscanError:
        return []
    except Exception as exc:  # a scoring bug must not crash the investigation, nor pass silently
        name = type(exc).__name__
        logger.exception("risk_score: scoring %s failed with %s", address, name)
        raise ToolException(f"scoring failed: {name}; no ML risk score is available.") from exc


TOOL = make_tool(
    risk_score,
    AddressArgs,
    "Get the ML risk score (0-1), band and top factors for an Ethereum address.",
    empty="No ML risk score is available for this address.",
)
