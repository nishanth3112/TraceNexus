"""Etherscan API V2 on Ethereum mainnet (docs/api_contracts.md section 5).

Every successful raw response is saved under raw_data_dir/etherscan/. With cached=True the
saved copy is returned when present; in replay mode nothing is fetched at all. Live ingestion
prunes files older than its window with prune_cache, so the folder stays bounded.
"""

import hashlib
import json
import os
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from trace_nexus.config import settings

BASE_URL = "https://api.etherscan.io/v2/api"
CHAIN_ID = "1"
MAX_RECORDS = 1000  # Etherscan's cap per request on the free tier
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
RATE_LIMIT_RETRY_SECONDS = 1.0


class EtherscanError(Exception):
    pass


class RateLimiter:
    """At most `calls` calls in any `per` seconds, across every thread in the process."""

    def __init__(
        self,
        calls: int,
        per: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._calls, self._per = calls, per
        self._clock, self._sleep = clock, sleep
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = self._clock()
            while self._times and now - self._times[0] >= self._per:
                self._times.popleft()
            if len(self._times) >= self._calls:
                self._sleep(self._times[0] + self._per - now)
                self._times.popleft()
                now = self._clock()
            self._times.append(now)


_http = httpx.Client(timeout=20.0)
# Etherscan allows 3 calls/s, but live, 3 calls per 1.0 s by our clock still drew its rate-limit
# error (its seconds don't line up with ours), so leave a margin.
_limiter = RateLimiter(calls=3, per=1.25)
_retry_sleep: Callable[[float], None] = time.sleep


def _cache_path(params: dict[str, str]) -> Path:
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
    return settings.raw_data_dir / "etherscan" / f"{key}.json"


def _save(path: Path, params: dict[str, str], body: Any) -> None:
    """Write atomically (temp file, then rename), so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"params": params, "fetched_at": datetime.now(UTC).isoformat(), "response": body}
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as file:
            file.write(json.dumps(record))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _result(body: Any) -> Any:
    """Return `result`, or raise on an API error. 'No records' comes back as an empty list."""
    if "status" in body:
        if body["status"] == "1" or body.get("result") == []:
            return body["result"]
        raise EtherscanError(f"{body.get('message')}: {body.get('result')}")
    if "error" in body:
        raise EtherscanError(body["error"].get("message", "JSON-RPC error"))
    return body.get("result")


def _fetch(params: dict[str, str]) -> Any:
    _limiter.wait()
    query = {"chainid": CHAIN_ID, **params, "apikey": settings.etherscan_api_key}
    try:
        response = _http.get(BASE_URL, params=query)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise EtherscanError(f"Etherscan request failed: {exc.__class__.__name__}") from exc


def get(params: dict[str, str], cached: bool = True, max_age: float | None = None) -> Any:
    """One Etherscan call (chain 1). Returns `result`; raises EtherscanError on API errors.
    With cached=True the disk copy is used if younger than `max_age` seconds (None: any age)."""
    path = _cache_path(params)
    fresh = path.exists() and (max_age is None or time.time() - path.stat().st_mtime < max_age)
    if settings.ingestion_mode == "replay" or (cached and fresh):
        if not path.exists():
            raise EtherscanError(f"Not in the replay cache: {params}")
        return _result(json.loads(path.read_text())["response"])
    body = _fetch(params)
    try:
        result = _result(body)
    except EtherscanError as exc:
        if "rate limit" not in str(exc).lower():
            raise
        _retry_sleep(RATE_LIMIT_RETRY_SECONDS)  # one retry; a second refusal is raised
        body = _fetch(params)
        result = _result(body)
    _save(path, params, body)
    return result


def _cached_files() -> list[tuple[float, Path]]:
    folder = settings.raw_data_dir / "etherscan"
    return [(p.stat().st_mtime, p) for p in folder.glob("*.json")] if folder.exists() else []


def cached_records(newer_than: float = 0.0) -> Iterator[tuple[float, dict]]:
    """Saved responses written after `newer_than` (a file mtime), oldest first, for replay.
    Files are read one at a time as the caller iterates.

    Each record is {"params", "fetched_at", "response"}; the mtime is yielded next to it.
    """
    for mtime, path in sorted(f for f in _cached_files() if f[0] > newer_than):
        yield mtime, json.loads(path.read_text())


def prune_cache(older_than: float) -> int:
    """Delete saved responses last written before `older_than` (a Unix time). Returns how many."""
    old = [path for mtime, path in _cached_files() if mtime < older_than]
    for path in old:
        path.unlink(missing_ok=True)
    return len(old)


def get_address_txs(address: str, max_age: float | None = None) -> list[dict]:
    """The address's latest 1,000 normal transactions (cached up to `max_age` seconds)."""
    params = {"module": "account", "action": "txlist", "address": address}
    return get(params | {"page": "1", "offset": str(MAX_RECORDS), "sort": "desc"}, max_age=max_age)


def get_address_token_transfers(address: str, max_age: float | None = None) -> list[dict]:
    """The address's latest 1,000 ERC-20 transfers (cached up to `max_age` seconds)."""
    params = {"module": "account", "action": "tokentx", "address": address}
    return get(params | {"page": "1", "offset": str(MAX_RECORDS), "sort": "desc"}, max_age=max_age)


def get_token_transfers(contract: str, start_block: int) -> list[dict]:
    """Up to 1,000 Transfer logs of a token from start_block on, oldest first (not cached)."""
    params = {
        "module": "logs",
        "action": "getLogs",
        "address": contract,
        "topic0": TRANSFER_TOPIC,
        "fromBlock": str(start_block),
        "toBlock": "latest",
        "page": "1",
        "offset": str(MAX_RECORDS),
    }
    return get(params, cached=False)


def get_block(number: int | None = None) -> dict:
    """A block with its full transactions; the latest when number is None (not cached).
    The latest is also saved under its own number, so replay has every block, not just the
    one `tag=latest` file that each call overwrites."""
    tag = "latest" if number is None else hex(number)
    params = {"module": "proxy", "action": "eth_getBlockByNumber", "tag": tag, "boolean": "true"}
    block = get(params, cached=False)
    if number is None and settings.ingestion_mode == "live":
        numbered = params | {"tag": block["number"]}
        _save(_cache_path(numbered), numbered, {"jsonrpc": "2.0", "id": 1, "result": block})
    return block
