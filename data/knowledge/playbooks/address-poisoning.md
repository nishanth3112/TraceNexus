---
doc_id: playbook-address-poisoning
title: Address poisoning
source: Trace Nexus team-written playbook: Address poisoning (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Pattern

An attacker creates an address whose first and last characters match an address the victim uses, then sends the victim a zero-value or tiny transfer from it. The lookalike now appears in the victim's history. Later, the victim copies the wrong address from the history and sends real funds to the attacker.

## Signals

- Zero-value ERC-20 transfers (often USDT or USDC), or dust amounts, arriving from an address the victim never dealt with.
- The sending address shares a prefix and suffix with one of the victim's real counterparties.
- Many similar transfers to many victims from freshly created addresses in a short window.
- A high share of zero-value token transfers in an address's history is a strong feature for this pattern.

## How to investigate

Compare the suspicious address with the victim's genuine counterparties in full, not by the shortened form a wallet shows. Look for a later outgoing transfer of real value to the lookalike: that is the loss event.

## Recommendation

Poisoning senders are usually `escalate` when there is evidence of a successful theft, and `monitor` when only the dusting is seen. The victim's own address is not suspicious because it received poison transfers; avoid flagging victims.
