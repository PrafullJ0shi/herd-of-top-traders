# Profitability study

Updated 30 Nov 2026, 16:08 IST (UTC+5:30). Fill window: 2026-10-19 to 2026-11-17. 7-day fill slice: 2026-11-11 to 2026-11-17.

Leaderboard week/month/all-time figures are Hyperliquid's published perp-window PnL (fees and funding as Hyperliquid accounts them). Fill-file figures are realised PnL minus the fee column on the public 19 Oct–17 Nov files; funding is not in that file. Limit-order use is never a reject. The early-and-consistently-right tag means the wallet was already positioned with several large HYPE or SOL hours before those hours opened, and was right on at least 70% of those hours; it is not an insider label and it is not a trading rule. No edge is claimed unless a preregistered out-of-sample test passes.

## The funnel: why so few wallets pass

The scan covers **327,994** addresses. **328** pass the strict human checks (0.10% of the universe). **977** pass the strict or scored model (0.30%). That is well under 1%. The checks are not loosened to raise the count.

| Status | Wallets | What it means |
|---|---:|---|
| new | 1,640 | queued, not yet screened |
| hf_screened | 237,002 | rejected by the bulk fill-file screen (wash / market-maker economics / scheduled bot, or not a candidate) |
| av_dormant | 12,805 | seen in a daily account-value file, no perp fills in the 19 Oct–17 Nov window |
| A_tiny | 27,235 | account value under the $2,000 floor |
| lb_basic_fail | 31,133 | on the leaderboard, failed the basic month screen (equity or month PnL) |
| B_fail | 961 | failed the month-profit screen at stage B |
| B_pass | 11,796 | waiting for the fill-level (stage C) check |
| C_fail | 4,442 | reached fill-level checks and failed them |
| probable | 649 | passed the scored human model, not the strict check |
| real_human | 328 | passed the strict human checks |
| A_pass | 3 |  |

Among wallets that reached stage C and failed, the strict-check reasons were:

| Reason | C_fail wallets |
|---|---:|
| not_profitable | 1,644 |
| too_few_trades | 1,319 |
| cash_flow | 537 |
| one_hit | 250 |
| market_maker | 239 |
| hedger | 181 |
| short_record | 171 |
| fill rate | 88 |
| no sleep gap | 13 |

The scored-model reasons on the same failures:

| Reason | C_fail wallets |
|---|---:|
| not_profitable | 2,063 |
| low_quality | 1,662 |
| hedger | 224 |
| mm_fill_rate | 196 |
| low_human_prob | 146 |
| mm_tiny_edge | 61 |
| mm_two_sided | 44 |
| scheduled_bot | 41 |
| bot_sizes | 5 |

## How many are profitable?

Leaderboard windows are Hyperliquid's published figures. Fill-file figures are realised PnL after the fee column, funding excluded, and only exist for wallets with fills in the public 30-day files.

| Group | N | Week (board) green | Month (board) green | All-time (board) green | 7d after fees green | 30d after fees green |
|---|---:|---:|---:|---:|---:|---:|
| every wallet on the public leaderboard | 47,173 | 47.6% of 47,173 (median $0) | 15.2% of 47,173 (median $0) | 42.6% of 47,173 (median -$4.6k) | 29.8% of 10,618 (median -$226) | 29.4% of 14,946 (median -$659) |
| wallets that reached stage B or C | 18,176 | 83.2% of 16,023 (median $3.6k) | 33.2% of 16,023 (median $0) | 71.5% of 16,023 (median $43.1k) | 44.6% of 6,939 (median -$8) | 45.1% of 8,887 (median -$39) |
| strict real-human wallets | 328 | 77.9% of 262 (median $1.5k) | 96.6% of 262 (median $7.6k) | 72.5% of 262 (median $23.1k) | 76.7% of 236 (median $752) | 78.5% of 260 (median $1.5k) |
| probable wallets | 649 | 72.5% of 415 (median $2.1k) | 97.1% of 415 (median $13.5k) | 81.0% of 415 (median $49.5k) | 89.3% of 438 (median $1.4k) | 95.7% of 483 (median $3.5k) |
| strict or probable | 977 | 74.6% of 677 (median $1.9k) | 96.9% of 677 (median $10.4k) | 77.7% of 677 (median $40.7k) | 84.9% of 674 (median $1.1k) | 89.6% of 743 (median $2.8k) |

## Winners versus losers (style)

Among wallets that have fill statistics on record. Maker share is a style fact, never a score. Hold time and leverage are only filled when the wallet is also in the profiled set.

| Group | N | Median fills/day | Median maker share | Median window win rate | Median profit factor | Median equity | Median hold (h) | Median leverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| leaderboard month PnL > 0 and fills on record | 4,971 | 4.466666666666667 | 0.2681495211615693 | 30.8% | 1.676623783630466 | $140.9k | 10.045376388888888 | 0.17476942308556911 |
| leaderboard month PnL ≤ 0 and fills on record | 4,448 | 10.7 | 0.08899999999999997 | 18.9% | 0.3084608380721976 | $75.1k | 4.497140555555555 | 0.572303870041153 |
| strict real-human | 328 | 11.333333333333334 | 0.42780389523169915 | 38.1% | 2.7903717857656294 | $92.3k | 9.887571944444444 | 0.30783834179555475 |
| probable | 649 | 14.933333333333334 | 0.48743718592964824 | 43.6% | 8.892323448352984 | $61.5k | 7.3124825 | 0.11924199885603619 |

## Do last period's winners stay winners?

On the public fill window, split at 2 Nov 2026: 138 strict real-human wallets were green in the first half and had data in both halves; 113 of them were also green in the second half (81.9%).

A broader check on every eligible wallet in the same 15-day split (already published in `data/universe/hf_persistence.json`): anyone 26.2% green in the second half (median net -$549); wallets picked on the first half's bulk rules 41.0% green in the second half (median net -$298). Both medians are still negative. Spearman rank correlation of the t-stat across halves: 0.28.
 After the fill files end (18 Nov 2026 to the recheck run), 193 of 255 verified (75.7%) and 364 of 476 probable (76.5%) were still positive on account PnL. A control of wallets that had been profitable but were rejected was 78.4% positive, median 29.3% versus 12.0% for verified. Permutation p for 'picked is better' = 0.9996. The screen finds wallets that kept making money, but not better ones than the rejected profitable ones.

## Early and consistently right

Already positioned in HYPE or SOL at the open of a 1-hour bar that then moved at least 3%, on at least 3 such hours, and right on at least 70% of them. Position is taken from the last fill before the bar, so a fill inside the bar does not count as early.

55 of 391 profiled wallets with a readable HYPE or SOL history meet the tag. This is a description of timing, not a claim that anyone had private information, and it is not a reason to copy them.

## Copy test of the top-consistency set

Preregistered rule: pick verified wallets that were green in 19 Oct–2 Nov, with a green-day share of at least 55% and at least 5 active days; on 3–17 Nov, take the equal-weight HYPE/SOL 1-hour vote of those with a position (minimum 3 voters) and compare it to the next hour's close-to-close return, no costs. Pass only if the green-hour share is above 52%, there are at least 80 hours, the mean return is positive, and a 1,000-shuffle permutation p is below 0.05.
 Result: **failed**. Picked 56 wallets, 33 with a position in the cache, 528 hours, green-hour share 46.6%, mean hour return -0.0003443672783084883, permutation p = 0.8202. No paper rule is added.

## Top wallets by consistency score

Addresses are shortened. The score is descriptive (green-day share, both halves green, the early-right tag, all-time board PnL positive). It is not used to size live votes.

| Wallet | Tier | 7d after fees | 30d after fees | All-time (board) | Win rate | Max DD (from peak) | Fills (30d) | Tags |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `0xc3ec…6e1c` | verified | $4.7k | $4.9k | $6.9k | 42.9% | 0.0% | 179 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xa4b0…b35c` | verified | $645 | $2.7k | $62.8k | 92.3% | 0.0% | 160 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x888e…6d77` | verified | $154.0k | $508.0k | $7.65M | 50.0% | -0.0% | 3257 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xd0d4…0812` | verified | $1.9k | $3.7k | $10.6k | 52.9% | -0.4% | 536 | verified, high_hit_rate, consistent, early_and_consistently_right, top_consistency_candidate |
| `0x5456…ffbb` | verified | $175 | $1.6k | $19.0k | 76.2% | -5.7% | 344 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x4dec…27f6` | verified | $690 | $1.2k | -$232.9k | 60.0% | 0.0% | 75 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xf61a…d622` | verified | $5 | $1.2k | $14.9k | 70.2% | -0.7% | 759 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x7b71…8f7b` | verified | $65 | $244 | n/a | 62.5% | 0.0% | 540 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x45a1…657d` | verified | n/a | $5.4k | $100.9k | 44.4% | -0.2% | 638 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x7ac3…ea98` | verified | $32.0k | $53.7k | n/a | 85.5% | -0.9% | 2569 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x0e67…8594` | verified | n/a | $6.8k | $32.2k | 87.0% | -12.7% | 145 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x1271…b05f` | verified | $22.6k | $96.0k | $321.8k | 55.2% | -0.0% | 849 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xab81…c608` | verified | $99.6k | $589.5k | $1.46M | 37.6% | -0.1% | 5172 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x68e0…0501` | verified | $644 | $2.6k | $164.0k | 28.3% | -2.8% | 229 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xd9d8…0f2f` | verified | -$164 | $2.8k | $104.2k | 88.9% | -1282.3% | 265 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xb854…f33b` | verified | $5.4k | $4.3k | $244.2k | 60.3% | -201.2% | 2092 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x8229…7787` | verified | $14.5k | $14.5k | n/a | 42.7% | -170.4% | 1574 | verified, high_hit_rate, consistent, early_and_consistently_right, top_consistency_candidate |
| `0x4ee1…a36f` | verified | $62 | $5.6k | n/a | 77.8% | -4.4% | 1597 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x2338…af04` | verified | n/a | $2.8k | n/a | 50.0% | -5.6% | 207 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x330b…704f` | verified | $1.4k | $2.2k | n/a | 57.9% | -122.6% | 345 | verified, high_hit_rate, consistent, top_consistency_candidate |

Full per-wallet table (977 verified and probable wallets): `data/trader_pnl.json`. 99 wallets currently carry the top-consistency-candidate tag (verified, profitable, high hit rate, and consistent across periods).

## Files

- `data/profitability_study.json` and `site/data/profitability_study.json`
- `data/trader_pnl.json` and `site/data/trader_pnl.json`
- Source: `research/profitability_study.py`
