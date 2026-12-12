# Label list snapshots

Dated, unmodified copies of two public Ethereum address lists. `services/labels.py` reads the
newest file per list, and the date in the filename becomes `list_date`. Refresh with
`uv run python ml/refresh_lists.py` from the repo root, then commit the new files.

| File | Source | License |
|---|---|---|
| `ofac_sdn-YYYY-MM-DD.json` | ETH addresses from the OFAC SDN list, extracted by [0xB10C/ofac-sanctioned-digital-currency-addresses](https://github.com/0xB10C/ofac-sanctioned-digital-currency-addresses) ([raw file](https://raw.githubusercontent.com/0xB10C/ofac-sanctioned-digital-currency-addresses/lists/sanctioned_addresses_ETH.json)) | MIT |
| `scamsniffer-YYYY-MM-DD.json` | [scamsniffer/scam-database](https://github.com/scamsniffer/scam-database) address blacklist ([raw file](https://raw.githubusercontent.com/scamsniffer/scam-database/main/blacklist/address.json)) | GPL-3.0 |

Neither list carries entity names, so `ListHit.label` is `null`. These lists are used for
screening and as training labels only; list membership is never a model feature.
