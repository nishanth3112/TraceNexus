"""The one place ingestion looks addresses up in the OFAC and ScamSniffer lists.

PR-01 owns the lists and `trace_nexus.services.labels.screen` (docs/api_contracts.md section 5).
Until that module exists, nothing is listed, so no list alerts are created.
"""

import logging
from collections.abc import Callable

from trace_nexus.schemas.shared import ListHit

logger = logging.getLogger(__name__)


def _load_labels_screen() -> Callable[[str], list[ListHit]] | None:
    """PR-01's screen, or None while services/labels.py doesn't exist. Any other import error
    (a bug or missing dependency inside labels.py) is raised, so screening never fails silently."""
    try:
        from trace_nexus.services.labels import screen  # PR-01
    except ModuleNotFoundError as exc:
        if exc.name != "trace_nexus.services.labels":
            raise
        logger.warning("services.labels is missing (PR-01 not merged): transfers are not screened")
        return None
    return screen


_labels_screen = _load_labels_screen()


def screen(address: str) -> list[ListHit]:
    """The list hits for one lowercase address; [] when it's on no list."""
    if _labels_screen is None:
        return []
    return _labels_screen(address)
