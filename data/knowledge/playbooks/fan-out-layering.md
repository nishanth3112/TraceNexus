---
doc_id: playbook-fan-out-layering
title: Fan-out and layering patterns
source: Trace Nexus team-written playbook: Fan-out and layering patterns (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Pattern

After funds arrive, launderers often move them quickly through many addresses to make tracing harder. Two common shapes:

- **Fan-out (splitting):** one address sends the funds onward to many new addresses within a short time, often in similar amounts.
- **Peel chain:** an address sends most of its balance to a new address and a small slice elsewhere, and the new address repeats the step, hop after hop.

## Signals

- Many outgoing transfers to addresses with no prior history, soon after a large incoming transfer.
- Round or near-identical amounts across the outgoing transfers.
- Short holding times: funds rarely sit for long at each hop.
- Proceeds eventually reaching exchanges, bridges or mixers.

## How to investigate

Measure timing and counts from the address history: how many distinct new counterparties received funds, how soon after the incoming transfer, and how evenly the value was split. Ordinary businesses also pay many addresses, so look for the combination of speed, new counterparties and a suspicious source of funds.

## Recommendation

Fan-out of funds that came from a listed or scam address supports `escalate`. Fan-out alone, with a clean source, is `monitor`.
