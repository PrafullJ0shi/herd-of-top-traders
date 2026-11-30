# Public wallets

Updated 30 Nov 2026, 17:34 IST (UTC+5:30). Source: `research/social_addresses.py`. Figures: `data/public_wallets.json`.

A wallet is named here only when the person or entity published the address themselves, or when it is a widely reported public label, and every row has an evidence URL. Ownership is not verified by us. Private individuals are not named, even if they posted an address in public (those addresses still go into the scan universe, without a name).

Equity is the live clearinghouse account value. 7-day, 30-day and all-time PnL are Hyperliquid's published leaderboard perp windows (fees and funding as Hyperliquid accounts them). When a wallet is missing from the leaderboard file, the same windows are taken from the public portfolio endpoint. 30-day PnL after fees is realised PnL minus the fee column on `userFillsByTime` over the last 30 days; funding is not in that window. Win rate is the share of fills with a non-zero closed PnL that were profitable after fees. The real-trader tier is the current verdict in this repository (`verified` or `probable`), or `no` if the wallet has not passed those checks. No edge is claimed from these figures.

## Addresses collected in this run

| Source | Addresses found | Unique | New to the universe |
|---|---:|---:|---:|
| x | 13 | 10 | 4 |
| reddit | 0 | 0 | 0 |
| web | 669 | 665 | 39 |
| leaderboard-name | 1,484 | 1,484 | 0 |
| hypurrscan | 471 | 471 | 0 |
| **All sources (deduped)** | 2,637 | 2,141 | 43 |

New addresses were merged into `data/universe/social.json`, which `research/fastscan.py` already ingests on each cycle, and appended to `data/universe/social_addrs.txt`.

## Public traders

| Name | Address | Equity | 7d PnL (lb) | 30d PnL (lb) | All-time PnL (lb) | 30d after fees | Win rate | HYPE / SOL | Real-trader tier | 30d profitable? | Source |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|
| JamesWynnReal | `0x5078…edb6` | $0.00 | $0.02 | $3,855 | -$22.07M | $2,062 | 75.0% | none | no | yes | [source](https://optimistfi.com/perps/traders/james-wynn) |
| MachiBigBrother | `0x020c…5872` | $0.00 | -$16,043 | -$405,497 | -$35.84M | -$376,063 | 32.2% | none | no | no | [source](https://hyperwatcher.xyz/wallet/0x020ca66c30bec2c4fe3861a94e4db4a498a35872) |
| AguilaTrades | `0x1f25…f925` | $2.58M | -$2.37M | $6.13M | -$32.12M | $5.73M | 43.0% | none | no | yes | [source](https://www.panews.io/articles/ev0d83v5) |
| ParallelAiRev | `0x44a8…c770` | $0.00 | $0.00 | $0.00 | $1.96M | n/a | n/a | none | no | no | [source](https://optimistfi.com/perps/traders/airev) |
| izebel_eth | `0x49c3…1076` | $0.00 | $0.00 | $0.00 | $5.35M | n/a | n/a | none | no | no | [source](https://optimistfi.com/perps/traders/jez-izebel) |
| Qwatio | `0x916e…ed32` | $0.00 | $0.00 | $0.00 | -$28.80M | n/a | n/a | none | no | no | [source](https://hyperscan.online/traders/qwatio) |
| Qwatio (second wallet) | `0x9018…28e1` | $0.00 | $0.00 | $0.00 | -$3.55M | n/a | n/a | none | no | no | [source](https://perpex.co/copy-trading/0x9018960618eff55f5852e345b7cb5661fd2928e1) |
| SilkBtc | `0x880a…311c` | $931.09 | $109,979 | $4.72M | $123.38M | -$15,252* | 43.2% | short 43.17 HYPE @ 62.405, 8x, uPnL -$115.37; short 3.3 SOL @ 84.07, 11x, uPnL $43.07 | no | unclear* | [source](https://hyperscan.online/traders/silk) |
| loraclexyz | `0x8def…2dae` | $0.00 | -$7.76M | -$24.11M | -$51.03M | $23,244 | 95.8% | none | no | yes | [source](https://hyperwatcher.xyz/wallet/0x8def9f50456c6c4e37fa5d3d57f108ed23992dae) |
| pension-usdt.eth | `0x0ddf…a902` | $0.00 | $1,733 | $1,731 | $17.82M | n/a | n/a | none | no | yes | [source](https://mrnasdog.com/top-portfolios/pension-usdt-eth) |
| BobbyBigSize | `0x7fda…17d1` | $19.44M | $4.51M | $31.42M | $185.05M | $153,721 | 80.8% | short 121098 HYPE @ 63.5427, 5x, uPnL -$187,731; short 133369 SOL @ 71.4088, 20x, uPnL $50,602 | no | yes | [source](https://in-crypto.app/famous/p/bobbybigsize) |
| Anti-CZ Whale | `0x9eec…daab` | $1.02M | -$414,102 | -$4.11M | -$12.94M | $2.53M | 100.0% | none | no | yes | [source](https://in-crypto.app/famous/p/anti-cz-whale) |
| Andrew Kang (funded address) | `0xbb87…4281` | $0.00 | $0.00 | $0.00 | -$5.21M | n/a | n/a | none | no | no | [source](https://optimistfi.com/perps/traders/andrew-kang) |
| Bitcoin OG | `0xb317…83ae` | $0.00 | $0.00 | $0.00 | -$128.87M | n/a | n/a | none | no | no | [source](https://cointelegraph.com/news/garrett-jin-whale-denies-allegations-shorting-bitcoin) |

Of the 14 named trader wallets above, 6 were profitable over the last 30 days on the after-fees fill window (or on the leaderboard month window when fills were not available). None of the named wallets currently sit in the verified or probable real-trader tiers; most failed the basic month screen or the fill-level checks, often as market makers or protocol vaults.

## Funds and market makers

| Name | Address | Equity | 7d PnL (lb) | 30d PnL (lb) | All-time PnL (lb) | 30d after fees | Win rate | HYPE / SOL | Real-trader tier | 30d profitable? | Source |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|
| Wintermute | `0xecb6…2b00` | $31.05M | $1.61M | $26.09M | $233.86M | -$113,887* | 23.9% | short 72522.1 HYPE @ 65.6882, 3x, uPnL $41,366; short 174040 SOL @ 71.3456, 20x, uPnL $57,016 | no | unclear* | [source](https://hyperwatcher.xyz/) |
| Auros | `0x023a…2355` | $2.05M | -$853,855 | $3.86M | $58.78M | -$176,852* | 60.2% | short 8567.99 HYPE @ 62.4, 10x, uPnL -$23,005; long 767.68 SOL @ 67.5883, 20x, uPnL $2,617 | no | unclear* | [source](https://joinem.xyz/whale/auros) |
| Cumberland | `0xfc66…ca06` | $24.88M | -$5.64M | $6.36M | $47.14M | -$785,651* | 36.4% | short 138678 HYPE @ 64.8008, 5x, uPnL -$44,253; short 4503.96 SOL @ 71.2428, 20x, uPnL $1,112 | no | unclear* | [source](https://hyperwatcher.xyz/) |
| Hyperliquidity Provider (HLP) | `0xdfc2…f303` | $12.68M | $122,592 | $2.17M | $141.22M | n/a | n/a | none | no | yes | [source](https://api.hyperliquid.xyz/info) |
| Abraxas Capital | `0x5b5d…c060` | $0.00 | $0.00 | $97.52M | $311.25M | $7.50M* | 74.9% | none | no | yes | [source](https://in-crypto.app/famous/p/abraxas-capital) |
| Abraxas Capital (second) | `0xb83d…6e36` | $0.00 | $41.42 | $85.54M | $241.24M | $41.52M | 74.9% | none | no | yes | [source](https://in-crypto.app/famous/p/abraxas-capital) |
| Rage MM / Product | `0xa308…7e01` | $0.00 | $0.00 | $0.00 | $0.00 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| RAGE HLP 1 | `0xd724…0624` | $0.00 | $0.00 | $0.00 | $0.01 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| Liquidator | `0x2e3d…dd14` | $999,999 | $0.00 | $0.00 | $84.72M | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| RAGE HLP 2 | `0x17d3…02a7` | $0.00 | $0.00 | $0.00 | $0.01 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| Schizo Bot | `0x754a…24b7` | $171.11 | $0.00 | $0.00 | -$36.00 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| RAGE HLP 3 | `0x80e2…8ce4` | $0.00 | $0.00 | $0.00 | $0.02 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| SOLV MM | `0x2301…25bd` | $0.00 | $0.00 | $0.00 | $0.00 | -$8,449 | 35.3% | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |

## Protocol and official labels

| Name | Address | Equity | 7d PnL (lb) | 30d PnL (lb) | All-time PnL (lb) | 30d after fees | Win rate | HYPE / SOL | Real-trader tier | 30d profitable? | Source |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|
| Assistance Fund | `0xfefe…fefe` | $1,001 | $12.11M | $58.96M | $1.38B | $0.00 | n/a | none | no | yes | [source](https://api.hypurrscan.io/globalAliases) |
| Assistance Fund 2 | `0xccd6…a4ea` | $0.00 | $15,223 | $0.00 | $0.00 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| Hyper Foundation | `0xd57e…de5d` | $0.00 | $0.00 | $0.00 | -$4.00 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |
| HyperLabs | `0x43e9…a251` | $0.00 | $0.00 | $0.00 | $0.00 | n/a | n/a | none | no | no | [source](https://api.hypurrscan.io/globalAliases) |

5 of the named wallets above currently have an open HYPE or SOL position.

## How a name is attached

| Confidence | What it means |
|---|---|
| self-labelled / self-confirmed | The owner set the Hyperliquid display name, or publicly stated the address |
| public label | A protocol, vault, or market-making firm tag from a public alias list or the leaderboard |
| attributed | Press or on-chain analysts have repeatedly linked the address to the handle; we did not verify control |
| linked, unconfirmed | A public funding or clustering link; the named person has not confirmed the wallet |
| disputed | A widely used label that the named person has denied, or that trackers themselves mark as disputed |

A posted address proves only that someone posted it. It is not evidence that the poster owns it, and third-party labels can be wrong.

## Sources that were blocked or empty

- reddit official JSON (r/hyperliquid): HTTP 403, not public JSON (`https://www.reddit.com/r/hyperliquid/search.json?q=0x&restrict_sr=1&limit=100&sort=new`)
- reddit official JSON (r/CryptoCurrency): HTTP 403, not public JSON (`https://www.reddit.com/r/CryptoCurrency/search.json?q=hyperliquid%200x&restrict_sr=1&limit=100&sort=new`)
- hyperdash public site: page loaded, but no 0x addresses in the HTML (app is rendered in the browser; no public address API used) (`https://hyperdash.info`)
- hyperdash public site: page loaded, but no 0x addresses in the HTML (app is rendered in the browser; no public address API used) (`https://hyperdash.com`)
- arkham public explorer: HTTP 403 (no login used) (`https://platform.arkhamintelligence.com/explorer/address/0x5078c2fbea2b2ad61bc840bc023e35fce56bedb6`)

Official Reddit JSON blocked scripted reads (HTTP 403). Hyperdash's public site loaded, but the HTML contained no addresses and no unauthenticated address API was used. Arkham's public explorer rejected unauthenticated reads, so it was not used. Nothing was fetched from behind a login.

## Limits

- Shortened addresses such as `0x1234...abcd` cannot be resolved to a full address and are discarded.
- Fill-window PnL can be truncated when a wallet traded more than the page cap in 30 days; those rows are marked with an asterisk and as `fills_truncated` in the JSON. When the truncated after-fees figure and the leaderboard month window disagree, the 30-day profitable column is left as unclear.
- Past profit does not mean the wallet will be profitable next month.
