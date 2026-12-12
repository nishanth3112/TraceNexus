---
doc_id: playbook-sanctions-screening
title: Sanctions screening
source: Trace Nexus team-written playbook: Sanctions screening (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## When this applies

An alert has reason `sanctioned_counterparty`: one side of the transfer matched an address on the OFAC SDN list snapshot that Trace Nexus downloaded.

## What to check

1. Confirm the exact match. Ethereum addresses must match all 40 hex characters. Compare the alerted address with the list hit character by character, never by prefix and suffix only, because address-poisoning attacks create lookalikes.
2. Record the list snapshot date (`list_date`). Lists change: an address can be added or removed after the snapshot. Say in the report which snapshot the match came from.
3. Note the direction. Funds sent to a listed address and funds received from one are both sanctions exposure, but they call for different follow-up.
4. Note the value and token. Size does not change whether a match matters, but it sets priority.

## Recommendation

An exact, current match on the SDN list is an `escalate` recommendation, whatever the ML score says. List membership comes from screening, never from the model. The analyst, not the agents, decides whether to block and report.

## What not to do

Do not treat a high ML score as a sanctions match, and do not treat a missing list hit as proof that an address is clean: listed addresses are not exhaustive.
