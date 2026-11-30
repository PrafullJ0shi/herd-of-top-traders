# Preregistration: three ideas from the profitability study

Date locked: 30 Nov 2026, 16:20 IST (UTC+5:30), written before the first run of these variants.

This note freezes three copy-style ideas suggested by `docs/profitability-study.md`. The study itself is a description of the public 19 Oct–17 Nov 2026 fill window. It is not a licence to pick a winner after seeing a backtest. The early-and-consistently-right tag remains a timing description only; it is not an insider label.

Costs, funding, post-only limits, one call per coin per UTC day, a $100 account at 10x and $2 risk, stop 3 ATR (1h), take-profits at 2R and 4R with half each, stop to breakeven after the first take-profit, and a 24-hour expiry are the same as the live call and `research/fastbt.py`. Limit-order use is never a reject or a penalty.

## Windows

- **Period A (tag formation only):** 19 Oct 2026 00:00 UTC through 2 Nov 2026 23:59 UTC. Tags, maker share, and period-A profit are computed on this window alone.
- **OOS:** 3 Nov 2026 00:00 UTC through the end of the public fill files (17 Nov 2026).
- **FRESH:** after the public fill files, with positions from the API cache, for as long as that cache covers.

The member pool is today's verified (`real_human`) set, and for PF-1 and PF-2 also today's probable set. Those labels were assigned with the whole 19 Oct–17 Nov window in view, so OOS still carries membership look-ahead. Only FRESH is a clean segment for membership. Feature tags for PF-1 and PF-2 do not use OOS or FRESH fills.

## Variants

**PF-1 — follow early-and-consistently-right fresh entries on a 3% hour.** A wallet is tagged only on period A, with the same rule as the study: on 1-hour HYPE or SOL bars whose close-to-open move was at least 3%, the wallet was already positioned in the correct direction at the bar open (last fill strictly before the open), was present for at least three such events, and was right on at least 70% of them. On OOS and FRESH, a signal is taken on a coin when such a 1-hour bar has just closed and, within the next four hours, at least one tagged wallet opens a fresh entry in that same direction (flat to a position of at least $100 on that side, and more such entries than opposite ones). The decision is the first qualifying 15-minute close. At most one call per coin per UTC day.

**PF-2 — follow net flow of maker-heavy, modest-leverage period-A winners.** A wallet qualifies only if, in period A, it has at least 12 fills, net realised PnL after the fee column is positive, and at least half of its adding fills were resting orders (`crossed = false`). Modest leverage is also measured on period A: peak combined perp notional in that window, divided by an end-of-A equity proxy (today's account value minus net fill-file PnL after fees from 3 Nov through the last public fill day), is at most 0.30. Wallets with no readable equity, or a non-positive proxy, are excluded. The proxy assumes no deposits or withdrawals after period A, which is a declared limitation. On OOS and FRESH, follow the equal-weight lean of these wallets on HYPE or SOL when at least three of them hold the coin and at least 70% are on one side. First qualifying 15-minute close, one call per coin per UTC day.

**PF-3 — follow a 90% SOL lean of the verified herd.** On SOL only, when at least five verified wallets hold SOL and at least 90% of those holders are on one side, follow that side. Same execution spec, one call per UTC day. No period-A tag. Membership look-ahead on OOS is the same caveat as fastbt.

## Pass rule

The primary test is FRESH, because it is the only clean segment. A variant passes only if, on FRESH:

- mean $100 outcome is positive after fees, slippage and funding,
- at least 15 filled trades,
- the latest third of that segment is also positive,
- and White's reality check, applied to the family of these three variants (each variant is one daily PnL series, HYPE and SOL added on the same day when both trade), has p below 0.05.

Failure of any one of those is a fail. OOS is reported in full, including costs, but is not enough to claim an edge. If FRESH has fewer than 15 filled trades, the variant fails for an insufficient sample. If every variant fails, the write-up says so and no paper rule is added.

## What this is not

This is not a claim that early-right wallets had private information, that maker use is a quality score, or that a 90% lean on SOL has already been shown to work. Past fastbt, scalp, asymmetric, HF2, walk-forward, wallet-profile, and top-consistency copy tests that already failed stay failed.
