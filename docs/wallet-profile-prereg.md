# Preregistration: ideas suggested by wallet strategy profiles

Date locked: 30 Nov 2026, afternoon IST, before the first run of these variants on the clean window.

This note freezes three extra variants to test on the existing fastbt machinery (`research/fastbt.py`, `research/fastbt_ideas.py`) after `research/wallet_profiles.py` has been used only to fix the parameter *source*, not to pick a winner after the fact. The public fill window used to measure styles is 19 Oct 2026 to 17 Nov 2026. The test window for these variants is the same clean / out-of-sample / fresh split already defined in `docs/fastbt-prereg.md` and `docs/fastbt-walkforward-prereg.md`. Costs, funding, post-only limits, one call per coin per UTC day, $100 account at 10x and $2 risk are unchanged.

Limit-order use is never a reject or a penalty.

## Variants

**WP-1 — time stop at the median hold of verified HYPE/SOL winners.** Same entry as the live call (rule A) or as the persistent-lean copy already under test, but the time stop is the median closed-trip hold (hours) of verified winners who traded HYPE or SOL in the public window, rounded to the next 15-minute bar, instead of the usual 24-hour expiry. The number is taken from `data/wallet_profiles.json` group `winners_hype_sol.median_hold_hours` and is written into the result file. If that median is missing, the variant is skipped.

**WP-2 — vote only the top ROI quartile of the verified herd.** Same live-call rule A, but voters are the verified wallets whose month ROI is in the top 25% of verified wallets with a month ROI on the day the herd is formed (look-back only; no future data). Minimum 3 voters still applies.

**WP-3 — require a limit (maker) entry when copying a fresh verified entry.** Same as the preregistered entry-copy idea (E2 / PV), but a copied entry is only taken if that wallet's last adding fill on that coin in the public window was a resting order (`crossed = false`). Wallets with no such read are skipped. This is a style filter, not a quality penalty.

## Pass rule

A variant passes only if, on the pre-declared out-of-sample or fresh segment (not the window used to measure the median or the quartile):

- mean $100 outcome is positive,
- at least 15 filled trades,
- it beats 95% of a random-direction shuffle (or the same White reality check already used in fastbt, applied to the family of variants including these three and the already-frozen ones),
- the latest third of that segment is also positive.

Failure of any one of those is a fail. If every variant fails, the write-up says so and no paper rule is added. Numbers will not be claimed as an edge unless this rule is met.

## What this is not

This is not a fit to the profile table. The table is allowed only to supply the median hold (WP-1) and to justify why a quartile and a maker-entry filter are being tested. Past fastbt, scalp, asymmetric, HF2 and walk-forward tests that already failed stay failed.
