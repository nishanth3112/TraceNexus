"""Address history and max_age (PR-01); test_etherscan_client.py covers the rest of the client."""

import os
from pathlib import Path

import httpx
import pytest

from trace_nexus.clients import etherscan
from trace_nexus.clients.etherscan import RateLimiter

TXS = {"status": "1", "message": "OK", "result": [{"hash": "0x1"}]}


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[dict[str, str]]:
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.url.params))
        return httpx.Response(200, json=TXS)

    monkeypatch.setattr(etherscan, "_http", httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(etherscan, "_limiter", RateLimiter(calls=3, per=1.0, sleep=lambda _: None))
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)
    monkeypatch.setattr(etherscan.settings, "ingestion_mode", "live")
    return seen


def test_history_keeps_the_latest_1000_rows(calls: list[dict[str, str]]) -> None:
    assert etherscan.get_address_txs("0xabc") == TXS["result"]
    assert etherscan.get_address_token_transfers("0xabc") == TXS["result"]
    assert [c["action"] for c in calls] == ["txlist", "tokentx"]
    assert all(c["sort"] == "desc" and c["offset"] == "1000" for c in calls)


def test_max_age_refetches_old_copies_unless_replaying(
    calls: list[dict[str, str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etherscan.get_address_txs("0xabc")
    [path] = (tmp_path / "etherscan").iterdir()
    os.utime(path, (0, 0))  # make the cached copy ancient
    etherscan.get_address_txs("0xabc")  # training: never expires
    assert len(calls) == 1
    etherscan.get_address_txs("0xabc", max_age=600)  # live scoring: too old, refetched
    assert len(calls) == 2
    os.utime(path, (0, 0))
    monkeypatch.setattr(etherscan.settings, "ingestion_mode", "replay")
    assert etherscan.get_address_txs("0xabc", max_age=600) == TXS["result"]  # replay: any age
    assert len(calls) == 2
