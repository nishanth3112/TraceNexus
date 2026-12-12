"""Build ml/data/dataset.csv: listed (bad) addresses plus a clean sample with the same activity mix
(normal-tx count x token-transfer count).

Run from the repo root: uv run python ml/build_dataset.py
Every Etherscan response is cached in data/raw/etherscan/, so a rerun resumes where it stopped.
"""

import csv
import random
import time
from collections import Counter
from itertools import chain, zip_longest
from pathlib import Path

from trace_nexus.clients import etherscan
from trace_nexus.schemas.enums import ListName
from trace_nexus.services.features import FEATURES, address_features
from trace_nexus.services.labels import load_lists

SEED = 7
N_SCAM = 1000
N_CLEAN = 2000
N_BLOCKS = 100
MAX_CANDIDATES = 8000
BLOCK_SPAN = 2 * 365 * 7200  # about 2 years of 12-second blocks
TOKENS = {  # USDT, USDC
    "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
}
# The chain head when the committed dataset was built, so reruns sample the same blocks.
LATEST_BLOCK = 26_613_008
BLOCK = {"module": "proxy", "action": "eth_getBlockByNumber", "boolean": "true"}
BUCKETS = [(0, 0), (1, 10), (11, 100), (101, 999), (1000, 10**9)]  # 1,000 = the fetch cap
OUT = Path("ml/data/dataset.csv")


def bucket(n: int) -> int:
    return next(i for i, (lo, hi) in enumerate(BUCKETS) if lo <= n <= hi)


def cell(r: dict) -> tuple[int, int]:
    return bucket(int(r["n_txs"])), bucket(int(r["n_token_transfers"]))


class Progress:
    def __init__(self) -> None:
        self.done, self.start = 0, time.monotonic()

    def tick(self, kept: int) -> None:
        self.done += 1
        if self.done % 100 == 0:
            minutes = (time.monotonic() - self.start) / 60
            print(f"{self.done} addresses fetched, {kept} kept, {minutes:.1f} min", flush=True)


def bad_addresses(rng: random.Random) -> dict[str, str]:
    """Address -> source: every OFAC address plus a seeded sample of ScamSniffer."""
    by_list: dict[ListName, list[str]] = {name: [] for name in ListName}
    for address, hits in sorted(load_lists().items()):
        by_list[hits[0].list].append(address)  # OFAC first when an address is on both lists
    scam = rng.sample(by_list[ListName.SCAMSNIFFER], N_SCAM)
    return {a: "ofac_sdn" for a in by_list[ListName.OFAC_SDN]} | {a: "scamsniffer" for a in scam}


def clean_candidates(rng: random.Random) -> list[str]:
    """Unlisted ETH senders and USDT/USDC senders/recipients from random blocks, deduped. The two
    pools alternate, since token traders outnumber ETH senders 7 to 1 and would crowd them out."""
    eth: set[str] = set()
    tokens: set[str] = set()
    for number in sorted(rng.sample(range(LATEST_BLOCK - BLOCK_SPAN, LATEST_BLOCK), N_BLOCKS)):
        block = etherscan.get(BLOCK | {"tag": hex(number)})
        eth |= {tx["from"].lower() for tx in block["transactions"]}
        for token in sorted(TOKENS):
            for t in _token_transfers(token, number):
                tokens |= {t["from"].lower(), t["to"].lower()}
    exclude = set(load_lists()) | TOKENS | {"0x" + "0" * 40}
    pools = [sorted(pool - exclude) for pool in (eth, tokens)]
    for pool in pools:
        rng.shuffle(pool)
    interleaved = (a for a in chain.from_iterable(zip_longest(*pools)) if a)
    return list(dict.fromkeys(interleaved))[:MAX_CANDIDATES]


def _token_transfers(contract: str, start_block: int) -> list[dict]:
    """Up to 1,000 transfers of a token from start_block on, with sender and recipient (cached)."""
    params = {"module": "account", "action": "tokentx", "contractaddress": contract}
    return etherscan.get(
        params | {"startblock": str(start_block), "page": "1", "offset": "1000", "sort": "asc"}
    )


def row(address: str, label: int, source: str, txs: list, transfers: list) -> dict:
    return {
        "address": address,
        "label": label,
        "source": source,
        **address_features(address, txs, transfers),
    }


def fetch_bad(rng: random.Random, progress: Progress) -> list[dict]:
    rows = []
    for address, source in bad_addresses(rng).items():
        try:
            txs = etherscan.get_address_txs(address)
            transfers = etherscan.get_address_token_transfers(address)
        except etherscan.EtherscanError as e:
            print(f"skip {address}: {e}")
        else:
            if txs or transfers:  # no history at all carries no signal
                rows.append(row(address, 1, source, txs, transfers))
        progress.tick(len(rows))
    return rows


def fetch_clean(rng: random.Random, bad: list[dict], progress: Progress) -> list[dict]:
    quota = {c: round(N_CLEAN * n / len(bad)) for c, n in Counter(map(cell, bad)).items()}
    rows = []
    for address in clean_candidates(rng):
        if not any(quota.values()):
            break
        try:
            txs = etherscan.get_address_txs(address)
            # Skip the token-transfer call when no cell with this tx-count bucket has room.
            if any(q > 0 for (b, _), q in quota.items() if b == bucket(len(txs))):
                r = row(address, 0, "sample", txs, etherscan.get_address_token_transfers(address))
                if quota.get(cell(r), 0) > 0:
                    rows.append(r)
                    quota[cell(r)] -= 1
        except etherscan.EtherscanError as e:
            print(f"skip {address}: {e}")
        progress.tick(len(rows))
    print(f"Clean cells still unfilled (tx bucket, token bucket): {_open(quota)}")
    return rows


def _open(counts: dict[tuple[int, int], int]) -> dict[tuple[int, int], int]:
    return {c: n for c, n in sorted(counts.items()) if n > 0}


def main() -> None:
    rng, progress = random.Random(SEED), Progress()
    bad = fetch_bad(rng, progress)
    print(f"Bad addresses with history: {len(bad)}")
    print(f"By (tx bucket, token bucket): {_open(Counter(map(cell, bad)))}")
    clean = fetch_clean(rng, bad, progress)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["address", "label", "source", *FEATURES])
        writer.writeheader()
        writer.writerows(bad + clean)
    print(f"Wrote {len(bad)} bad + {len(clean)} clean rows to {OUT}")


if __name__ == "__main__":
    main()
