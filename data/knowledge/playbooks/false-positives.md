---
doc_id: playbook-false-positives
title: False positives
source: Trace Nexus team-written playbook: False positives (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Common causes

- **Shared infrastructure.** Exchange hot wallets, bridges and token contracts touch huge numbers of addresses, including listed ones. A transfer between an exchange and a user is not evidence that the user is involved.
- **Victims.** Addresses that received poisoning dust or had funds drained are victims, not suspects.
- **Unsolicited transfers.** Anyone can send tokens to any address. Receiving a small unsolicited transfer from a listed address does not mean the receiver dealt with it.
- **Stale lists.** An address removed from a list after the snapshot date may still match an old snapshot.
- **Model scores.** The ML score ranks addresses by risk from historical patterns; it is not a probability of wrongdoing, and it is not a finding. New, low-activity addresses are scored with little data.

## How to check

Ask whether the alerted address chose the interaction (it sent the funds, or it repeatedly deals with the counterparty) or merely received it. Check whether the counterparty is a known service. Check the list snapshot date.

## Recommendation

When the only signal is explained by one of these causes, recommend `close` and cite the evidence that explains it. When an explanation is plausible but unconfirmed, recommend `monitor`.
