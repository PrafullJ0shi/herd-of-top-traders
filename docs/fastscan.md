# fastscan

Resumable, rate-limit-aware scanner that turns a large list of Hyperliquid wallet addresses into a short list of verified real human traders. Public data only.

Source: `research/fastscan.py`. Companion tools: `research/universe/collector.py` (address source), `research/social_finder.py` ([docs](social-finder.md)), `research/census_merge.py` (ranking).

## Purpose

The Hyperliquid leaderboard lists about 47,000 active accounts, and far more wallets have traded. Checking one wallet properly costs several API calls, so a naive loop over every address spends most of its budget on wallets that could never qualify. fastscan orders the checks by cost and discards a wallet at the cheapest stage that can reject it. The expensive call (the fill history behind the human checks) is made only for survivors.

![Fastscan staged funnel](fastscan-stages.svg)

| Stage | API call | Weight | Keeps a wallet if |
|---|---|---:|---|
| Ingest | none | 0 | the address is a valid 42-character hex string; duplicates are merged and every source is recorded |
| Leaderboard shortcut | none (one file) | 0 | the leaderboard row already carries account value and month PnL, so those wallets are decided without a call: the ones that pass the basic screen form the census pool, the rest are marked `lb_basic_fail` |
| A | `clearinghouseState` | 2 | account value is at least $2,000 (`config.REAL_MIN_EQUITY`, the same dust floor the census uses) |
| B | `portfolio` | 20 | perp month PnL is above zero and net deposits or withdrawals are at most 50% of equity |
| C | `userFillsByTime` plus `clearinghouseState` | about 20 to 40 | the wallet passes the human and quality checks below |

Stage C reuses `app/sweep.py` (`refresh_quality`, `judge_wallets`) and `app/quality.py`, so a wallet is judged by exactly the code that judges the leaderboard census. Nothing is loosened for any source.

## Install

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # httpx, numpy, websockets
```

Python 3.11 or newer. No API key, no wallet connection.

## Run

```bash
# 1. fill the address table (leaderboard, trade-feed collector, web, vaults, social finds)
.venv/bin/python -m research.fastscan ingest

# 2. run the staged scan; it loops, re-ingests every 10 minutes and resumes after any stop
FASTSCAN_PER_MIN=250 setsid nohup .venv/bin/python -m research.fastscan run >> /tmp/fastscan.log 2>&1 &

# 3. read the counters at any time
.venv/bin/python -m research.fastscan stats
```

Optional feeders, each its own process:

```bash
setsid nohup .venv/bin/python -m research.universe.collector >> /tmp/collector.log 2>&1 &   # wallets seen in public trades
.venv/bin/python -m research.social_finder                                                    # wallets tied to public handles
```

## Command line

| Argument or variable | Meaning | Default |
|---|---|---|
| `ingest` | build or extend the table from every source, then print counters | |
| `run` | stages A, B, C in a loop, re-ingesting every 10 minutes | default command |
| `stats` | print counters from the table | |
| `FASTSCAN_PER_MIN` | share of the 1,200 weight per minute per IP that this process may spend | 300 |

Chunk sizes are constants in the file: 200 wallets per batch for stages A and B, 50 for stage C.

## Rate limits and throughput

The info API allows 1,200 weight per minute per IP. `WeightBucket` (`app/rate_limit.py`) is a token bucket sized to the share given in `FASTSCAN_PER_MIN`, and `HyperliquidClient` backs off on 429 and 5xx responses. Because the limit is per IP, every other job on the same machine (the census, the live sweep) draws from the same 1,200.

Cost per wallet follows from the weights: 2 for stage A, 20 more for stage B, 20 to 40 more for stage C. At a budget of B weight per minute the ceiling is B / 2 wallets per minute for stage A, B / 20 for stage B and about B / 30 for stage C.

Measured on 29 Nov 2026 (10:32 to 11:03 AM IST) with `FASTSCAN_PER_MIN=950`, the census stopped so fastscan owns the budget:

| Stage | Wallets per minute | Note |
|---|---|---|
| A (clearinghouse state) | about 525 sustained (about 2,000 for the first 600 wallets, which run on the bucket's initial burst) | 4,956 wallets in 9.4 min |
| B (portfolio) | about 47 | 529 wallets in 11 min; 20 weight each, ceiling about 43 to 50 |
| C (fills, scored model) | about 13 on wallets with no cache; far higher when fills are cached | 100 wallets in 8 min |
| C after `hf_seed` (29 Nov, 11:40 AM to 12:30 PM IST) | 475 to 1,240 on wallets seeded from the public fill files; about 58 to 170 on wallets that still need the fills API; 78 over the whole backlog | the 4,345 waiting wallets cleared in about 55 min, against 5.9 h before |

Stage C is the bottleneck: a wallet's fill history costs about 20 weight plus 1 per 20 fills, and active traders have thousands. At 13 per minute the 4,595 wallets waiting at C need roughly 5.9 hours, so the queue is ordered by the cheap bulk priority (`research/bulkscan.py`, see `docs/bulkscan.md`) and the most promising wallets are checked first. Estimates are remaining wallets divided by the latest rate; they move as the rate does.

The counters are rewritten on every batch, so the file holds the latest measured rate, not a projection. The estimated time for a full pass is the number of wallets still at a stage divided by that stage's rate.

### Stage C from the public fill files (measured 29 Nov 2026)

`research/hf_seed.py` fills the stage C cache from the Hugging Face fill files (the same 30-day window the leaderboard month covers), so a wallet costs 2 weight (its clearinghouse state) instead of 20 to 40 or more. Before: 13 to 18 wallets a minute. After: 475 to 1,240 a minute on seeded wallets, and the stage orders cached wallets first (`stage_c` sorts the batch by cache hit) so the slow, API-only wallets do not block them. The whole B_pass backlog of 4,345 wallets cleared in about 55 minutes, an average of about 78 a minute including the API-only tail (that tail ran at 58 to 170 a minute). Result: verified plus probable went from 155 to 944 (321 verified, 623 probable) of 312,082 wallets. A wallet with no fills in the public window cannot be seeded; it waits for the API path.

Stage B is no longer a bottleneck: leaderboard wallets skip it (the file gives equity and month PnL), and nothing was waiting at stage A or B after the backlog cleared. The daily account values of `ProbioticFarmer/hyperliquid-augmented-copytrading` (MIT) could not replace the portfolio call: the newest day-file is 13 Oct 2026, 47 days behind the fills, so it carries no current equity or flows. It is used for coverage only (`research/av_ingest.py`, see `docs/related-work.md`).

### Forward check of the picked wallets (`research/recheck.py`)

The wallets were picked on 19 Oct to 17 Nov. For 18 Nov to now, `recheck.py` reads each wallet's `portfolio` PnL history (one 20-weight call, account PnL including funding, deposits excluded) and divides the change by the account value at 18 Nov. Result for 731 picked wallets (255 verified, 476 probable that were picked when it ran): 76% positive, median +12.1% (verified) and +12.9% (probable). A control of 250 random wallets that had a positive 30-day result but were rejected by the model: 78% positive, median +29.3%. A permutation test says the picked group is **not** better than the control (p = 0.9996 for "picked is better"). So the screen finds wallets that kept making money, but not better ones than the rejected profitable ones, and it is not evidence of copyable edge.

## Checkpoint and resume

State lives in `data/universe/fastscan.sqlite` (git-ignored), table `wallets`, one row per address. Every row carries a `stage` (0 new, 1 passed A, 2 passed B, 9 rejected, 10 judged) and the last update time. The scanner commits after each batch, and each stage selects only rows still at its input stage, so killing the process at any moment loses at most one batch. Stage C also keeps its fill-history cache in `data/universe/state/quality.json`, reused for 12 hours. `ingest` is idempotent: it inserts new addresses and appends a source tag to existing ones.

## Output

| Table or file | Content |
|---|---|
| `wallets` | `address`, `sources` (comma list), `stage`, `equity`, `pnl_month`, `flow`, `mean_av`, `roi`, `status`, `hok`, `hscore`, `hreason`, `pnl30d`, `updated` |
| `meta` | latest measured rate per stage |
| `data/universe/fastscan_stats.json` | totals, counts per status and per source, the rates; written after every full pass |

`status` values: `census_pool`, `lb_basic_fail`, `A_tiny`, `A_pass`, `B_fail`, `B_pass`, `C_fail`, `real_human`. `roi` is month perp PnL divided by the mean account value over the month, the single basis used to rank every source in `research/census_merge.py`.

## Definition of the checks

Stage C applies the broad verdict plus the human test (`hok` in the code).

| Check | Rejects a wallet when |
|---|---|
| wash | monthly volume is over 30 times equity while profit is under 1 basis point of volume |
| market maker | more than 300 fills a day, or maker share above 70% |
| hedger | opposite HYPE and SOL positions of similar size, or an all-coin net exposure under 15% of gross |
| not profitable | mark-to-market gain over the 30-day window (realised plus open) is not positive |
| too few trades | fewer than 12 hourly buckets with a result |
| short record | fewer than 7 active days |
| one hit | the best single hour is more than half of all gross profit |
| cash flow | net deposits or withdrawals exceed 50% of average equity |
| fill rate | more than 100 fills a day, which is not a person clicking |
| maker share | more than 50% of fills are resting orders |
| no sleep gap | no stretch of at least 4 quiet hours in the day (an hour is quiet below 2% of fills) |
| regular timing | the gaps between trading moments have a coefficient of variation under 0.9, a metronome |
| API-like sizes | more than 35% of fills share the identical coin and size |

The timing tests need at least 40 fills to mean anything; a wallet with fewer fills is not rejected by them. The thresholds are the constants at the top of `app/quality.py`.

## Limits and caveats

- The verdict is statistical. It rejects bots and one-off winners; it cannot prove that one person runs a wallet, and one person can run several.
- The window is the last 30 days and one page of fills (2,000). A very active wallet is judged on its oldest part of that page.
- The account value floor of $2,000 is a dust filter. It is applied to every source alike and is never used to weight a trader.
- Wallets with a bad month are rejected at stage B even if their all-time record is strong. Screening them separately (the `lb:allwindows` source of the census) is a different, explicit run.
- Throughput is bounded by a per-IP limit that other jobs share, so the figures above change with load.
- A real-trader verdict says nothing about future returns.

## Ethics

All inputs are public: the leaderboard file, the public trade feed, public vault listings and public web pages. No keys, no signing, no orders. Wallet addresses are public on-chain identifiers; the site shows them shortened and ranked by ROI, never by size.

## 30-day active priority (30 Nov 2026)

`research/prio_active.py` scores every wallet in the latest published 30-day Reservoir window (19 Oct to 17 Nov 2026) and re-queues a slice of `hf_screened` into stage A.

The bulk scan's candidate rule (5+ green-enough days, $50k volume, t-stat above 1) is stricter than stages A/B/C, so most 30-day active profitable wallets never entered the official funnel. This pass promotes a wallet only if it had at least 5 fills, was profitable after fees in that window, did not trip the hard bot or market-maker rejects, and is still marked `hf_screened`. Already decided rows (`A_tiny`, `B_fail`, `C_fail`, `lb_basic_fail`, `real_human`, `probable`) are left alone. Official stage rules are unchanged.

The run loop now does stage C, then B, then a shorter A batch, so wallets already waiting at C are not left behind a long A pass over unscreened addresses. New address lists (`large_trades.txt`, `intake_addrs.txt`, vault depositors, public wallets) are picked up on ingest. See `research/intake_more.py` and `data/universe/prio_30d.json`.


## Throughput order (30 Nov 2026, evening)

`research/pass_prio.py` writes a `pass_prio` column used only to order the queue. Official A/B/C rules and the preregistered meter inputs are unchanged.

- At stage A, high-priority 30-day profitable wallets still go first, but within that band the order follows 30-day net PnL after fees and the share of green days, not raw fill count. On already-decided high-prio wallets, A-pass was 2.4% in the lowest net quintile and 40% in the highest; given an A pass, C-pass rose from 7% to 36% with green days.
- At stage C, wallets with a positive official perp-month PnL are checked first. A red-month wallet (week or all-time exceptions that skip the usual stage B kill) still gets the same C checks, just later. A C batch of that red-month group produced 0 verified and 650 C_fail in 15 minutes at 20:30–20:45 IST.
- The run loop therefore does: C of positive-month wallets, B, A, B of the new A-pass, then a short C drip (400) of whatever remains, so a 40-minute red-month C cannot block the next A/B cycle.
- `research/state_cache.py` reuses a `clearinghouseState` extract for 15 minutes so a wallet just read at A is not paid for again at C in the same window. It is a cache of the official call, not a different source.
- `hf_seed` is at most once per 12 hours. The Reservoir archive still ends on 17 Nov 2026; most wallets now waiting at C have no fills in those files.
- Official `batchClearinghouseStates` is not served by the public info API (requests return null). Hydromancer offers a paid batch endpoint on its own key budget; this bot has no Hydromancer API key, so it is not used. The box has one public egress. No second IP and no unofficial proxy were added.

Run `.venv/bin/python -m research.pass_prio` to refresh scores without restarting the scanner.
