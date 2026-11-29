# bulkscan: scoring every leaderboard wallet in one pass

`research/bulkscan.py` is the bulk path of the scanner. It makes no per-wallet API call: one download, one vectorised pass over all rows.

## What bulk data exists

| Source | Result |
| --- | --- |
| `s3://hl-mainnet-node-data` (node fills, node trades by hour) | Requester Pays. Anonymous reads return HTTP 403 `AccessDenied`. Not used: it needs AWS credentials and bills the reader. |
| `s3://hyperliquid-archive` (market data archive) | Same: HTTP 403, Requester Pays. |
| `stats-data.hyperliquid.xyz/Mainnet/leaderboard` | Public. About 47,000 wallets with account value and, for day, week, month and all time, PnL, ROI and volume. **Used.** |
| `stats-data.hyperliquid.xyz/Mainnet/vaults` | Public. 9,480 vaults, 6,846 distinct leaders. **Used** as an address source. |
| Hypurrscan `globalAliases` | Public JSON, 475 labelled wallets (deployers, protocol, exchanges, market makers). **Used** as an address source. |
| Dune, Allium, Goldsky | Need an API key. Not used. |
| Websocket feeds (`trades`, `explorerTxs`) | Public and live, not historical. **Used** by the collector, which grows the universe continuously. |

So fill-level history for all wallets at once is not available without credentials. The leaderboard columns are the widest public bulk data, and that is what bulkscan scores.

## What it computes

For every row, vectorised in numpy: turnover (month volume over equity), edge per dollar traded in basis points, wash and market-maker economics, how many of month, week and all-time are green, the share of all-time profit made this month, and the census basic screen (equity of at least $2,000, month PnL above zero, turnover at most 100).

It also writes a **priority** per wallet into the scanner's database. The priority only orders the fill-level queue; it never rejects anyone, and limit-order use plays no part in it.

The priority was chosen on the roughly 2,000 pool wallets whose fills were already scored: of the cheap columns, turnover separated the wallets that pass the scored model best (AUC 0.67, an active account has enough trades to be judged), and a high month ROI separated them the wrong way (AUC 0.37), so ROI is not used. With the chosen priority the top quartile passes at 24% against 12% for the rest (AUC 0.69). It is chosen on the same wallets it is evaluated on, so treat that as optimistic.

## Measured

Wall-clock on this box, from `data/universe/bulkscan.json`: 46,956 wallets in 1.8 s including the download (0.6 s), parse, features and the database update, with 0 API calls. The fill-level stage costs far more: weight 20 plus one per 20 fills returned, against a 1,200 weight a minute budget shared by the IP, so a busy wallet costs more than a quiet one. That is why the queue order matters and why bulkscan runs before every fastscan cycle.

## Run

```
.venv/bin/python -m research.bulkscan --evaluate --write-db
```

`--evaluate` compares the priority with the scored verdicts of wallets whose fills are cached. `--write-db` updates `prio` in `data/universe/fastscan.sqlite`. Both are safe to repeat.

## Limits

* Leaderboard columns carry no fills, so the scored model's behaviour tests (fills a day, entry-time concentration, order-size repetition, buy and sell balance) need the fill-level stage.
* The leaderboard lists wallets with enough volume to be ranked; wallets that never reach it are only found by the trade-feed and explorer collectors.
* If AWS credentials for Requester Pays reads are ever provided, the archive would replace the fill-level API stage; the scoring functions in `research/audit/model.py` take cached statistics, so the same model applies.


## Update, 29 Nov 2026: the public fill files work

The Requester Pays S3 archives still need AWS credentials and are not used. But Hugging Face hosts the same kind of data for free: Hydromancer's `hyperliquid-reservoir` (CC BY 4.0), one Parquet file per day with every perp fill and the wallet address. `research/bulkscan_hf.py` downloads 30 days (12 GB in about 20 s) and scores every wallet with DuckDB: 257,982 wallets and 183 million fills in 12.5 s. This replaces the leaderboard-only pass as the main bulk path; the leaderboard pass stays as the cheap first filter. Details, caveats and the persistence test are in `docs/related-work.md`.
