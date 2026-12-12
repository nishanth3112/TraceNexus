---
doc_id: playbook-mixer-exposure
title: Mixer and privacy-protocol exposure
source: Trace Nexus team-written playbook: Mixer and privacy-protocol exposure (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Why it matters

Mixers and other privacy protocols pool funds from many users to break the on-chain link between deposits and withdrawals. They have legitimate privacy uses, but they are also used to launder proceeds of theft and sanctions evasion, and specific services have at times been sanctioned.

## Signals

- Deposits of fixed denominations into a pool contract, followed by withdrawals of the same amounts to fresh addresses.
- Funds arriving at the alerted address shortly after a withdrawal from a pool.
- Proceeds of a known theft moving into a pool.

## How to investigate

Check whether the specific contract or address involved is on the current list snapshot, and record the snapshot date: the sanctions status of particular services has changed over time, so never rely on memory of past listings. Separate direct interaction (the alerted address deposited or withdrew) from indirect exposure several hops away, which is much weaker.

## Recommendation

Direct interaction with a currently listed service is `escalate`. Direct interaction with an unlisted privacy protocol is `monitor` unless other signals point to illicit funds. Indirect exposure alone is rarely more than `monitor`.
