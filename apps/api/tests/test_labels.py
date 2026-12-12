import json
from datetime import date

import pytest

from trace_nexus.schemas.enums import ListName
from trace_nexus.services import labels

A = "0x" + "a" * 40
B = "0x" + "b" * 40


@pytest.fixture
def lists(tmp_path, monkeypatch):
    (tmp_path / "ofac_sdn-2026-01-01.json").write_text(json.dumps([B]))
    (tmp_path / "ofac_sdn-2026-02-01.json").write_text(json.dumps([A.upper().replace("0X", "0x")]))
    (tmp_path / "scamsniffer-2026-01-15.json").write_text(json.dumps([A]))
    monkeypatch.setattr(labels, "LABELS_DIR", tmp_path)
    labels.load_lists.cache_clear()
    yield
    labels.load_lists.cache_clear()


def test_screen_uses_newest_snapshot_per_list(lists):
    hits = labels.screen(A.upper().replace("0X", "0x"))
    assert {(h.list, h.list_date) for h in hits} == {
        (ListName.OFAC_SDN, date(2026, 2, 1)),
        (ListName.SCAMSNIFFER, date(2026, 1, 15)),
    }
    assert all(h.address == A and h.label is None for h in hits)
    assert labels.screen(B) == []  # only in the older OFAC snapshot


def test_shipped_snapshots_load():
    labels.load_lists.cache_clear()
    assert len(labels.load_lists()) > 1000
