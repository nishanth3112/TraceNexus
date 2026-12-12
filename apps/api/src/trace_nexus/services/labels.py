"""Label lists from the dated snapshots in artifacts/labels/; ml/refresh_lists.py adds new ones."""

import json
from datetime import date
from functools import cache
from pathlib import Path

from trace_nexus.schemas.enums import ListName
from trace_nexus.schemas.shared import ListHit

LABELS_DIR = Path(__file__).parent.parent / "artifacts" / "labels"


def _newest_snapshot(name: ListName) -> Path:
    # Files are named <list>-YYYY-MM-DD.json, so the last one by name is the newest.
    snapshots = sorted(LABELS_DIR.glob(f"{name.value}-*.json"))
    if not snapshots:
        raise FileNotFoundError(f"No {name.value} snapshot in {LABELS_DIR}")
    return snapshots[-1]


@cache
def load_lists() -> dict[str, list[ListHit]]:
    hits: dict[str, list[ListHit]] = {}
    for name in ListName:
        path = _newest_snapshot(name)
        list_date = date.fromisoformat(path.stem.removeprefix(f"{name.value}-"))
        for address in json.loads(path.read_text()):
            hit = ListHit(address=address.lower(), list=name, label=None, list_date=list_date)
            hits.setdefault(hit.address, []).append(hit)
    return hits


def screen(address: str) -> list[ListHit]:
    return load_lists().get(address.lower(), [])
