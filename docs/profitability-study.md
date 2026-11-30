# Profitability study

Updated 30 Nov 2026, 17:40 IST (UTC+5:30). Fill window: 2026-10-19 to 2026-11-17. 7-day fill slice: 2026-11-11 to 2026-11-17.

Leaderboard week/month/all-time figures are Hyperliquid's published perp-window PnL (fees and funding as Hyperliquid accounts them). Fill-file figures are realised PnL minus the fee column on the public 19 Oct–17 Nov files; funding is not in that file. Limit-order use is never a reject. The early-and-consistently-right tag means the wallet was already positioned with several large HYPE or SOL hours before those hours opened, and was right on at least 70% of those hours; it is not an insider label and it is not a trading rule. No edge is claimed unless a preregistered out-of-sample test passes.

## The funnel: why so few wallets pass

The scan covers **1,846,504** addresses. **578** pass the strict human checks (0.03% of the universe). **1362** pass the strict or scored model (0.07%). That is well under 1%. The checks are not loosened to raise the count.

| Status | Wallets | What it means |
|---|---:|---|
| new | 1,488,349 | queued, not yet screened |
| hf_screened | 237,002 | rejected by the bulk fill-file screen (wash / market-maker economics / scheduled bot, or not a candidate) |
| av_dormant | 12,805 | seen in a daily account-value file, no perp fills in the 19 Oct–17 Nov window |
| A_tiny | 59,013 | account value under the $2,000 floor |
| lb_basic_fail | 31,133 | on the leaderboard, failed the basic month screen (equity or month PnL) |
| B_fail | 972 | failed the month-profit screen at stage B |
| B_pass | 8,311 | waiting for the fill-level (stage C) check |
| C_fail | 7,557 | reached fill-level checks and failed them |
| probable | 784 | passed the scored human model, not the strict check |
| real_human | 578 | passed the strict human checks |

Among wallets that reached stage C and failed, the strict-check reasons were:

| Reason | C_fail wallets |
|---|---:|
| not_profitable | 3,886 |
| too_few_trades | 1,625 |
| cash_flow | 555 |
| market_maker | 383 |
| one_hit | 368 |
| hedger | 235 |
| short_record | 232 |
| fill rate | 223 |
| no sleep gap | 49 |
| API-like sizes | 1 |

The scored-model reasons on the same failures:

| Reason | C_fail wallets |
|---|---:|
| not_profitable | 4,523 |
| low_quality | 1,778 |
| mm_fill_rate | 319 |
| low_human_prob | 309 |
| hedger | 299 |
| mm_two_sided | 143 |
| mm_tiny_edge | 129 |
| scheduled_bot | 48 |
| bot_sizes | 9 |

## How many are profitable?

Leaderboard windows are Hyperliquid's published figures. Fill-file figures are realised PnL after the fee column, funding excluded, and only exist for wallets with fills in the public 30-day files.

| Group | N | Week (board) green | Month (board) green | All-time (board) green | 7d after fees green | 30d after fees green |
|---|---:|---:|---:|---:|---:|---:|
| every wallet on the public leaderboard | 47,144 | 46.2% of 47,144 (median $0) | 15.1% of 47,144 (median $0) | 42.5% of 47,144 (median -$4.7k) | 75.3% of 758 (median $1.3k) | 90.6% of 847 (median $4.2k) |
| wallets that reached stage B or C | 18,202 | 81.1% of 15,998 (median $2.0k) | 33.0% of 15,998 (median $0) | 71.3% of 15,998 (median $42.3k) | 79.6% of 1,002 (median $1.0k) | 92.0% of 1,097 (median $3.3k) |
| strict real-human wallets | 576 | 75.4% of 509 (median $1.5k) | 78.4% of 509 (median $4.6k) | 73.9% of 509 (median $20.0k) | 70.9% of 453 (median $600) | 86.4% of 493 (median $2.4k) |
| probable wallets | 783 | 70.7% of 546 (median $1.5k) | 97.1% of 546 (median $12.1k) | 81.5% of 546 (median $44.3k) | 86.9% of 549 (median $1.5k) | 96.5% of 604 (median $4.0k) |
| strict or probable | 1,359 | 73.0% of 1,055 (median $1.5k) | 88.1% of 1,055 (median $7.4k) | 77.8% of 1,055 (median $31.2k) | 79.6% of 1,002 (median $1.0k) | 92.0% of 1,097 (median $3.3k) |

## Winners versus losers (style)

Among wallets that have fill statistics on record. Maker share is a style fact, never a score. Hold time and leverage are only filled when the wallet is also in the profiled set.

| Group | N | Median fills/day | Median maker share | Median window win rate | Median profit factor | Median equity | Median hold (h) | Median leverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| leaderboard month PnL > 0 and fills on record | 5,138 | 4.366666666666666 | 0.273 | 30.8% | 1.6070011067361745 | $142.9k | 10.045376388888888 | 0.17476942308556911 |
| leaderboard month PnL ≤ 0 and fills on record | 4,537 | 10.566666666666666 | 0.09179999999999999 | 18.8% | 0.3084952681808396 | $78.4k | 4.497140555555555 | 0.572303870041153 |
| strict real-human | 576 | 18.566666666666666 | 0.3352657004830918 | 38.1% | 2.3767627463945358 | $55.6k | 9.887571944444444 | 0.30783834179555475 |
| probable | 783 | 18.733333333333334 | 0.41914893617021276 | 43.2% | 7.038306817530089 | $54.6k | 7.3124825 | 0.11924199885603619 |

## Do last period's winners stay winners?

On the public fill window, split at 2 Nov 2026: 305 strict real-human wallets were green in the first half and had data in both halves; 243 of them were also green in the second half (79.7%).

A broader check on every eligible wallet in the same 15-day split (already published in `data/universe/hf_persistence.json`): anyone 26.2% green in the second half (median net -$549); wallets picked on the first half's bulk rules 41.0% green in the second half (median net -$298). Both medians are still negative. Spearman rank correlation of the t-stat across halves: 0.28.
 After the fill files end (18 Nov 2026 to the recheck run), 193 of 255 verified (75.7%) and 364 of 476 probable (76.5%) were still positive on account PnL. A control of wallets that had been profitable but were rejected was 78.4% positive, median 29.3% versus 12.0% for verified. Permutation p for 'picked is better' = 0.9996. The screen finds wallets that kept making money, but not better ones than the rejected profitable ones.

## Early and consistently right

Already positioned in HYPE or SOL at the open of a 1-hour bar that then moved at least 3%, on at least 3 such hours, and right on at least 70% of them. Position is taken from the last fill before the bar, so a fill inside the bar does not count as early.

89 of 570 profiled wallets with a readable HYPE or SOL history meet the tag. This is a description of timing, not a claim that anyone had private information, and it is not a reason to copy them.

## Copy test of the top-consistency set

Preregistered rule: pick verified wallets that were green in 19 Oct–2 Nov, with a green-day share of at least 55% and at least 5 active days; on 3–17 Nov, take the equal-weight HYPE/SOL 1-hour vote of those with a position (minimum 3 voters) and compare it to the next hour's close-to-close return, no costs. Pass only if the green-hour share is above 52%, there are at least 80 hours, the mean return is positive, and a 1,000-shuffle permutation p is below 0.05.
 Result: **failed**. Picked 123 wallets, 87 with a position in the cache, 718 hours, green-hour share 46.4%, mean hour return -0.0005095882446615103, permutation p = 0.9441. No paper rule is added.
 The preregistration also requires a follow-up with the live-call cost model (one limit entry per coin per UTC day, fees, slippage and funding) before any paper rule. Costed follow-up (same pick set, live-call costs): OOS 24 fills, mean $-0.997 total $-23.92, FRESH 12 fills, mean $-0.445 total $-5.34. FRESH reality-check p = 0.7984. This follow-up does not pass, so no paper rule is added.

## Top wallets by consistency score

Addresses are shortened. The score is descriptive (green-day share, both halves green, the early-right tag, all-time board PnL positive). It is not used to size live votes.

| Wallet | Tier | 7d after fees | 30d after fees | All-time (board) | Win rate | Max DD (from peak) | Fills (30d) | Tags |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `0x7774…5343` | verified | n/a | $210.1k | $4.52M | 81.2% | 0.0% | 1377 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xc3ec…6e1c` | verified | $4.7k | $4.9k | $7.0k | 42.9% | 0.0% | 179 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xa4b0…b35c` | verified | $645 | $2.7k | $62.8k | 92.3% | 0.0% | 160 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x6177…3b00` | verified | $274 | $302 | $26.5k | 50.9% | 0.0% | 3 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x330b…704f` | verified | $1.4k | $2.2k | n/a | 57.9% | -122.6% | 345 | verified, high_hit_rate, consistent, early_and_consistently_right, top_consistency_candidate |
| `0x888e…6d77` | verified | $154.0k | $508.0k | $7.64M | 50.0% | -0.0% | 3257 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x5456…ffbb` | verified | $175 | $1.6k | $19.0k | 76.2% | -5.7% | 344 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xc664…358e` | verified | n/a | $18.2k | -$81.6k | 68.3% | 0.0% | 2559 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xede9…4256` | verified | $2.9k | $6.5k | $67.1k | 62.5% | -9.0% | 194 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xee44…f976` | verified | $518 | $2.4k | -$52.1k | 56.4% | 0.0% | 667 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x4dec…27f6` | verified | $690 | $1.2k | -$232.9k | 60.0% | 0.0% | 75 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xf61a…d622` | verified | $5 | $1.2k | $14.9k | 70.2% | -0.7% | 759 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x7b71…8f7b` | verified | $65 | $244 | n/a | 62.5% | 0.0% | 540 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x4cae…dc6f` | verified | $61 | $217 | $2.7k | 74.4% | -0.0% | 78 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xe84b…2726` | verified | $456 | $548 | $20.9k | 70.0% | -5.7% | 2781 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x16aa…785c` | verified | $1.7k | $7.5k | $15.3k | 66.2% | -6417.5% | 2720 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x45a1…657d` | verified | n/a | $5.4k | $100.9k | 44.4% | -0.2% | 638 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0xc1f8…0a28` | verified | $60 | $4.9k | $23.7k | 87.5% | -5.0% | 168 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x7ac3…ea98` | verified | $32.0k | $53.7k | n/a | 85.5% | -0.9% | 2569 | verified, high_hit_rate, consistent, top_consistency_candidate |
| `0x0e67…8594` | verified | n/a | $6.8k | $29.4k | 87.0% | -12.7% | 145 | verified, high_hit_rate, consistent, top_consistency_candidate |

Full per-wallet table (1359 verified and probable wallets): `data/trader_pnl.json`. 189 wallets currently carry the top-consistency-candidate tag (verified, profitable, high hit rate, and consistent across periods).

## Files

- `data/profitability_study.json` and `site/data/profitability_study.json`
- `data/trader_pnl.json` and `site/data/trader_pnl.json`
- Source: `research/profitability_study.py`
