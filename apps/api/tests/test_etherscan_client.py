import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from trace_nexus.clients.etherscan import EtherscanError, RateLimiter

from trace_nexus.clients import etherscan

FIXTURES = Path(__file__).parent / "fixtures" / "etherscan"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[dict[str, str]]:
    """Serve fixtures instead of Etherscan, cache to tmp_path, and record request params."""
    seen: list[dict[str, str]] = []
    responses = {"proxy": "block_latest.json", "logs": "logs_usdt.json", "stats": "ethprice.json"}

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        seen.append(params)
        return httpx.Response(200, json=fixture(responses[params["module"]]))

    monkeypatch.setattr(etherscan, "_http", httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(etherscan, "_limiter", RateLimiter(calls=3, per=1.0, sleep=lambda _: None))
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)
    return seen


def test_get_sends_chain_id_and_key_and_returns_result(calls: list[dict[str, str]]) -> None:
    result = etherscan.get({"module": "stats", "action": "ethprice"})
    assert result["ethusd"] == "3000.00"
    assert calls[0]["chainid"] == "1"
    assert calls[0]["apikey"] == "test-key"


def test_cached_get_reads_the_disk_copy_without_calling(calls: list[dict[str, str]]) -> None:
    params = {"module": "stats", "action": "ethprice"}
    first = etherscan.get(params)
    second = etherscan.get(params)
    assert first == second
    assert len(calls) == 1


def test_uncached_get_always_calls(calls: list[dict[str, str]]) -> None:
    params = {"module": "stats", "action": "ethprice"}
    etherscan.get(params, cached=False)
    etherscan.get(params, cached=False)
    assert len(calls) == 2


def test_every_response_is_written_without_the_api_key(
    calls: list[dict[str, str]], tmp_path: Path
) -> None:
    etherscan.get({"module": "stats", "action": "ethprice"}, cached=False)
    [saved] = (tmp_path / "etherscan").glob("*.json")
    record = json.loads(saved.read_text())
    assert record["params"] == {"module": "stats", "action": "ethprice"}
    assert record["response"]["result"]["ethusd"] == "3000.00"
    assert "test-key" not in saved.read_text()


def test_replay_mode_never_calls_and_misses_raise(
    calls: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    params = {"module": "stats", "action": "ethprice"}
    etherscan.get(params)
    monkeypatch.setattr(etherscan.settings, "ingestion_mode", "replay")
    assert etherscan.get(params, cached=False)["ethusd"] == "3000.00"
    with pytest.raises(EtherscanError, match="replay"):
        etherscan.get({"module": "stats", "action": "ethsupply"})
    assert len(calls) == 1


def test_get_block_latest_and_by_number(calls: list[dict[str, str]]) -> None:
    block = etherscan.get_block()
    assert block["number"] == "0x16d7372"
    assert calls[0]["action"] == "eth_getBlockByNumber"
    assert calls[0]["tag"] == "latest"
    assert calls[0]["boolean"] == "true"
    etherscan.get_block(23950194)
    assert calls[1]["tag"] == "0x16d7372"


def test_get_token_transfers_queries_transfer_logs(calls: list[dict[str, str]]) -> None:
    logs = etherscan.get_token_transfers("0xdac17f958d2ee523a2206206994597c13d831ec7", 23950193)
    assert len(logs) == 2
    assert calls[0]["module"] == "logs"
    assert calls[0]["fromBlock"] == "23950193"
    assert calls[0]["topic0"] == etherscan.TRANSFER_TOPIC
    assert calls[0]["offset"] == "1000"


def make_client_returning(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=fixture(name))

    monkeypatch.setattr(etherscan, "_http", httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(etherscan, "_limiter", RateLimiter(calls=3, per=1.0, sleep=lambda _: None))
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)


def test_no_records_is_an_empty_list(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    make_client_returning(monkeypatch, tmp_path, "logs_empty.json")
    assert etherscan.get_token_transfers("0xdac17f958d2ee523a2206206994597c13d831ec7", 1) == []


@pytest.mark.parametrize("name", ["rate_limited.json", "proxy_error.json"])
def test_api_errors_raise(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str) -> None:
    make_client_returning(monkeypatch, tmp_path, name)
    with pytest.raises(EtherscanError):
        etherscan.get({"module": "proxy", "action": "eth_blockNumber"}, cached=False)


def test_http_failures_raise(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    monkeypatch.setattr(etherscan, "_http", httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)
    with pytest.raises(EtherscanError):
        etherscan.get({"module": "stats", "action": "ethprice"}, cached=False)


def test_rate_limiter_allows_three_calls_per_second() -> None:
    now = [0.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(calls=3, per=1.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(3):
        limiter.wait()
    assert slept == []
    limiter.wait()
    assert slept == [pytest.approx(1.0)]
