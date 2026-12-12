"""Etherscan API V2 (chainid 1) with a process-wide rate limit and a disk cache of raw responses."""

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from trace_nexus.config import settings

CACHE_DIR = Path("data/raw/etherscan")
INTERVAL = 1 / 3  # at most 3 calls/s across the process
RETRIES = 3
HISTORY_ROWS = "1000"

_client = httpx.Client(base_url="https://api.etherscan.io/v2/api", timeout=30)
_lock = threading.Lock()
_next_call = 0.0


class EtherscanError(Exception):
    pass


def _wait() -> None:
    global _next_call
    with _lock:
        now = time.monotonic()
        if _next_call > now:
            time.sleep(_next_call - now)
        _next_call = max(now, _next_call) + INTERVAL


def _fetch(params: dict[str, str]) -> dict:
    for _ in range(RETRIES):
        _wait()
        try:
            resp = _client.get(
                "", params={**params, "chainid": "1", "apikey": settings.etherscan_api_key}
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            # from None: httpx messages include the URL, and the URL includes the API key.
            raise EtherscanError(f"{type(e).__name__} calling Etherscan") from None
        body = resp.json()
        if "rate limit" not in str(body.get("result", "")).lower():
            return body
        time.sleep(1)
    raise EtherscanError(f"Rate limited {RETRIES} times in a row")


def _result(body: dict) -> Any:
    if "error" in body:
        raise EtherscanError(str(body["error"]))
    result = body.get("result")
    # "No transactions found" is status 0 with an empty list; real errors carry a message string.
    if body.get("status") == "0" and not isinstance(result, list):
        raise EtherscanError(f"{body.get('message')}: {result}")
    return result


def get(params: dict[str, str], cached: bool = True, max_age: float | None = None) -> Any:
    """One call. `cached` reads the disk copy if it is younger than `max_age` seconds (None: any
    age). Replay mode (ETHERSCAN_REPLAY) always reads the disk copy when one exists."""
    path = (
        CACHE_DIR / f"{hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()}.json"
    )
    if path.exists():
        fresh = max_age is None or time.time() - path.stat().st_mtime < max_age
        if settings.etherscan_replay or (cached and fresh):
            return _result(json.loads(path.read_text()))
    body = _fetch(params)
    result = _result(body)  # raises first, so error responses are never cached
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body))
    return result


def _history(action: str, address: str, max_age: float | None) -> list[dict]:
    # sort=desc so the 1,000-row cap keeps the most recent activity.
    params = {
        "module": "account",
        "action": action,
        "address": address.lower(),
        "page": "1",
        "offset": HISTORY_ROWS,
        "sort": "desc",
    }
    return get(params, max_age=max_age)


def get_address_txs(address: str, max_age: float | None = None) -> list[dict]:
    return _history("txlist", address, max_age)


def get_address_token_transfers(address: str, max_age: float | None = None) -> list[dict]:
    return _history("tokentx", address, max_age)


def get_token_transfers(contract: str, start_block: int, cached: bool = False) -> list[dict]:
    params = {
        "module": "account",
        "action": "tokentx",
        "contractaddress": contract.lower(),
        "startblock": str(start_block),
        "page": "1",
        "offset": HISTORY_ROWS,
        "sort": "asc",
    }
    return get(params, cached=cached)


def get_block(number: int | None = None, cached: bool = False) -> dict:
    tag = "latest" if number is None else hex(number)
    params = {"module": "proxy", "action": "eth_getBlockByNumber", "tag": tag, "boolean": "true"}
    return get(params, cached=cached)
