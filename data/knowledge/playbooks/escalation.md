---
doc_id: playbook-escalation
title: Escalation
source: Trace Nexus team-written playbook: Escalation (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## What escalate means here

`escalate` means the agents recommend that a human compliance officer review the case for action, such as blocking or reporting. Agents recommend; analysts decide. No agent can change a case's status.

## Escalate when

- The counterparty exactly matches a current SDN list entry.
- There is evidence of theft or fraud (a successful poisoning, a drainer pattern) tied to the alerted address.
- Several independent signals agree, for example a scam-list hit plus a high ML score plus a fan-out pattern.

## Monitor when

- There is one weak signal: a high ML score with no list hit, or a single community-list hit with nothing else.
- The pattern is suspicious but could be ordinary activity, such as an exchange hot wallet.

## Close when

The evidence shows a known false-positive pattern and nothing else suspicious.

## Insufficient evidence when

Key evidence could not be gathered (tool or model failures) or the evidence conflicts and cannot be resolved. Say what is missing.

## Writing the recommendation

State the recommendation in one sentence, then the strongest two or three claims, each citing evidence IDs. Do not overstate: "the address matched the SDN snapshot of 2026-12-09" is better than "the address belongs to a sanctioned entity".
