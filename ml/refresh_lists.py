"""Download today's OFAC SDN and ScamSniffer snapshots into the app's artifacts/labels/ folder.

Run from the repo root: uv run python ml/refresh_lists.py
"""

import json
from datetime import date

import httpx

from trace_nexus.schemas.enums import ListName
from trace_nexus.services.labels import LABELS_DIR

SOURCES = {
    ListName.OFAC_SDN: "https://raw.githubusercontent.com/0xB10C/ofac-sanctioned-digital-currency-addresses/lists/sanctioned_addresses_ETH.json",
    ListName.SCAMSNIFFER: "https://raw.githubusercontent.com/scamsniffer/scam-database/main/blacklist/address.json",
}


def main() -> None:
    for name, url in SOURCES.items():
        addresses = httpx.get(url, timeout=60, follow_redirects=True).raise_for_status().json()
        if not (isinstance(addresses, list) and all(isinstance(a, str) for a in addresses)):
            raise ValueError(f"{url} is not a JSON list of addresses")
        path = LABELS_DIR / f"{name.value}-{date.today()}.json"
        path.write_text(json.dumps(addresses, indent=0) + "\n")
        print(f"{name.value}: {len(addresses)} addresses -> {path}")


if __name__ == "__main__":
    main()
