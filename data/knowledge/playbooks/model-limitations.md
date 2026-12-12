---
doc_id: playbook-model-limitations
title: Model limitations
source: Trace Nexus team-written playbook: Model limitations (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## What the ML score is

The risk score comes from a LightGBM model trained on Ethereum addresses labeled with the OFAC and ScamSniffer lists. It estimates how much an address's transaction history resembles the histories of listed addresses. It is 0 to 1; the band (low, medium, high) comes from thresholds the model's owners set.

## What it is not

- It is not a list match. List membership comes only from screening.
- It is not proof. Labels from lists are incomplete: unlisted bad actors are labeled as negatives, and some listed addresses have unusual histories.
- It does not know context such as whether an address is an exchange or a protocol contract.

## Known weak spots

- New addresses with few transactions get unstable scores.
- Exchange and protocol addresses have unusual volumes and can score high without wrongdoing.
- Patterns that appeared after the training data was collected may be missed.
- The top factors explain the model's score, not the underlying behavior; read them as hints.

## How to use it

Treat a high score as a reason to look closer, never as the sole basis for `escalate`. A medium band is near the threshold and deserves a careful second look. When no score is available, say so; never estimate one.
