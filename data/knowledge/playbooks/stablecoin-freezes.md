---
doc_id: playbook-stablecoin-freezes
title: Stablecoin issuer freezes
source: Trace Nexus team-written playbook: Stablecoin issuer freezes (not official guidance)
url:
team_written: true
---

*Trace Nexus team-written playbook, not official guidance.*

## Background

USDT (Tether) and USDC (Circle) are issued by companies whose token contracts include a blacklist function: the issuer can freeze an address so it can no longer send or receive the token. Issuers have frozen addresses linked to sanctions, hacks and law-enforcement requests.

## Why it matters for an investigation

- A frozen address is a strong signal that the issuer or an authority considered it high risk, but the reason is often not public.
- Funds sent to a frozen address cannot move onward in that token, which affects whether a loss can be recovered.
- Launderers often swap stablecoins for ETH or other assets quickly to avoid freezes. A rapid swap after receiving stablecoins from a suspicious source is a signal.

## How to investigate

Note which token moved and whether the counterparty is known to be frozen. Do not assume that an issuer freeze equals an OFAC listing: they are separate decisions with separate evidence.

## Recommendation

An issuer freeze is supporting evidence. Combine it with list hits or behavioral evidence before recommending `escalate`, and cite where the freeze information came from.
