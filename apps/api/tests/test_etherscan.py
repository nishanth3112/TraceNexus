import os

import httpx
import pytest

from trace_nexus.clients import etherscan
from trace_nexus.config import settings

KEY = "test-secret-key"
TXS = {"status": "1", "message": "OK", "result": [{"hash": "0x1"}]}


@pytest.fixture
def api(tmp_path, monkeypatch):
    """Fake Etherscan: returns queued bodies in order and records each request."""
    calls, bodies = [], []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=bodies.pop(0))

    monkeypatch.setattr(
        etherscan,
        "_client",
        httpx.Client(base_url="https://etherscan.test", transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(etherscan, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(etherscan, "INTERVAL", 0)
    monkeypatch.setattr(settings, "etherscan_api_key", KEY)
    monkeypatch.setattr(settings, "etherscan_replay", False)
    return calls, bodies


def test_history_request_and_cache_hit(api, tmp_path):
    calls, bodies = api
    bodies.append(TXS)
    assert etherscan.get_address_txs("0xABC") == TXS["result"]
    assert etherscan.get_address_txs("0xabc") == TXS["result"]  # from disk
    assert len(calls) == 1
    params = calls[0].url.params
    assert params["sort"] == "desc" and params["offset"] == "1000" and params["chainid"] == "1"
    [path] = tmp_path.iterdir()
    assert KEY not in path.name and KEY not in path.read_text()


def test_max_age_refetches_unless_replay(api, tmp_path, monkeypatch):
    calls, bodies = api
    bodies += [TXS, TXS]
    etherscan.get_address_txs("0xabc")
    path = next(tmp_path.iterdir())
    os.utime(path, (0, 0))  # make the cached copy ancient
    etherscan.get_address_txs("0xabc")  # training: never expires
    assert len(calls) == 1
    etherscan.get_address_txs("0xabc", max_age=600)  # live: too old, refetched
    assert len(calls) == 2
    os.utime(path, (0, 0))
    monkeypatch.setattr(settings, "etherscan_replay", True)
    assert etherscan.get_address_txs("0xabc", max_age=600) == TXS["result"]  # replay: any age
    assert len(calls) == 2


def test_replay_reads_disk_even_when_uncached(api, monkeypatch):
    calls, bodies = api
    bodies.append({"jsonrpc": "2.0", "id": 1, "result": {"number": "0x10", "transactions": []}})
    etherscan.get_block(16)
    monkeypatch.setattr(settings, "etherscan_replay", True)
    assert etherscan.get_block(16)["number"] == "0x10"
    assert len(calls) == 1


def test_no_transactions_is_empty_list(api):
    _, bodies = api
    bodies.append({"status": "0", "message": "No transactions found", "result": []})
    assert etherscan.get_address_token_transfers("0xabc") == []


def test_error_raises_and_is_not_cached(api, tmp_path):
    _, bodies = api
    bodies.append({"status": "0", "message": "NOTOK", "result": "Invalid API Key"})
    with pytest.raises(etherscan.EtherscanError, match="Invalid API Key"):
        etherscan.get_address_txs("0xabc")
    assert list(tmp_path.iterdir()) == []


def test_http_error_hides_url(tmp_path, monkeypatch):
    def handler(_request):
        return httpx.Response(500)

    monkeypatch.setattr(
        etherscan,
        "_client",
        httpx.Client(base_url="https://etherscan.test", transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(etherscan, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(settings, "etherscan_api_key", KEY)
    with pytest.raises(etherscan.EtherscanError) as e:
        etherscan.get_address_txs("0xabc")
    assert KEY not in str(e.value) and e.value.__cause__ is None
