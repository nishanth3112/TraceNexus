---
doc_id: playbook-wallet-drainer-phishing
title: Wallet-drainer phishing
source: Trace Nexus team-written playbook: Wallet-drainer phishing (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Pattern

A phishing site imitates a real project (a mint, an airdrop claim, a wallet "verification") and asks the victim to sign a transaction or message. The signature grants the attacker's contract an allowance (an ERC-20 approval or permit, or an NFT approval for all), and a drainer contract then moves the victim's assets in one or more transfers.

## Signals

- Approvals or permits to an unfamiliar contract, followed within minutes by transfers out of the victim's wallet.
- Many victims' funds converging on the same small set of collector addresses.
- Collector addresses that split proceeds by fixed percentages, a common sign of drainer-as-a-service operators paying affiliates.
- Addresses on the ScamSniffer list, which tracks known drainer and phishing addresses.

## How to investigate

Follow the money from the victim to the first collector address, and check whether that collector is on a scam list or received funds from many unrelated victims. A single transfer is weak evidence; a converging pattern is strong.

## Recommendation

A counterparty on the ScamSniffer list is `escalate`, never `monitor` or `close`, even as a single transfer with no other signal. Community lists can contain mistakes, so say how strong the other evidence is; whether the entry is a mistake is the analyst's call. A converging-victims pattern makes the case stronger.
