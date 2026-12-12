"""The one place ingestion looks addresses up in the OFAC and ScamSniffer lists.

PR-01 owns the lists and `trace_nexus.services.labels.screen` (docs/api_contracts.md section 5).
Until that module exists, nothing is listed, so no list alerts are created.
"""

import logging

from trace_nexus.schemas.shared import ListHit

logger = logging.getLogger(__name__)

try:
    from trace_nexus.services.labels import screen as _labels_screen  # PR-01
except ImportError:
    _labels_screen = None
    logger.warning("services.labels is missing (PR-01 not merged): transfers are not screened")


def screen(address: str) -> list[ListHit]:
    """The list hits for one lowercase address; [] when it's on no list."""
    if _labels_screen is None:
        return []
    return _labels_screen(address)
