# Filter audit: false rejections of real traders

The census rejected almost everyone, and a group of public traders it was never tested on failed it. This note records the audit, the replacement, and what the replacement can and cannot claim. Every number comes from `data/audit/audit.json` (regenerate with `python -m research.audit.audit`).

## Ground truth

| Set | Members | Source |
| --- | --- | --- |
| Known humans (9 wallets) | JamesWynnReal, MachiBigBrother, AguilaTrades, ParallelAiRev, izebel_eth, Qwatio (2 wallets), pension-usdt.eth, Anti-CZ Whale | `data/kols.json`: publicly attributed discretionary traders, each with a source link |
| Known bots (7 wallets) | Wintermute, Auros, Cumberland, Liquidator, Schizo Bot, SOLV MM, Rage MM | Hypurrscan aliases and firm labels |

Excluded on purpose: wallets whose behaviour is publicly described as high-frequency (loraclexyz, BobbyBigSize), funds (Abraxas), vault addresses with no fills of their own, and wallets with a disputed owner (Bitcoin OG). The set is small. It is a sanity check, not a training set; nothing in the model was fitted to it.

Attribution is public and unverified: a label from Lookonchain, Arkham, Ember, Hypurrscan or the owner's own leaderboard name. The table on the site and in the README links each one.

## Policy: limit orders are never a reject

Resting limit orders are good practice, so maker share or limit-order use is never a reject and never a negative input anywhere (`research/audit/model.py`, `app/quality.py`, fastscan, the census paths). In the scored model it is a mild plus (+0.2 log-odds at a maker share of 50% or more). `app/quality.py` keeps a switch, `MAKER_AS_REJECT = False`, only so the original behaviour can be reproduced in an audit.

Market makers are caught by their economics instead: over 1,000 fills a day; hundreds of fills a day at cents per fill (`mm_tiny_edge`); fills split evenly between buys and sells at a high rate (`mm_two_sided`, from the buy share of new fetches); hedged or near-zero net books (checked live). The original market-maker rule (over 300 fills a day or maker share over 70%) is now 1,000 fills a day alone.

Effect of removing the maker rules, same cached wallets: the strict checks pass 44 with the old maker rules and 123 without them; the scored model goes from 347 to 356 passes and flags 0 of 9 known humans as non-human on behaviour (AguilaTrades rises from 0.55 to 0.77). The live herd uses the strict checks, so its voter pool widens at the next sweep.

## What the old checks did

Share of each set rejected by each old check (fill window: the 30 days ending at the wallet's last fill, latest 2,000 fills):

* **Maker share over 50% and the market-maker rule (maker share over 70%)** rejected 78% and 56% of the known humans. Five of the nine rest large limit orders; that is how size trades. The same rules rejected 934 wallets in the census as market makers, and the median of those made 10 fills a day. 88% made 100 or fewer. A market maker makes thousands.
* **No sleep gap** rejected a human who trades across time zones (JamesWynnReal).
* **Too few trades, short record, one-hit** rejected swing traders and holders by construction: a position held for weeks produces few closed trades.
* **Cash flow** is not a human test at all; it makes ROI unreliable. It flagged 1,557 of the 2,598 wallets as a hard rule.

Overall the old rules flagged 8 of 9 known humans as non-human.

## The replacement

`research/audit/model.py`. Two outputs, deliberately separate:

* **Human probability.** Log-odds sum with fixed weights: fills per day, resting-order share only when combined with a high fill rate, quiet stretch, timing irregularity, repeated order sizes. No single term decides. Threshold 0.60.
* **Profit quality** (0 to 1). Consistency score of the old composite, multiplied by a credibility factor for the sample (trading hours and active days), a concentration penalty above 50% in one hour, and a cash-flow discount (x0.6 above 50% of equity, x0.3 above 200%). Threshold 0.25.
* **Hard rejects, only for clear signatures:** over 1,000 fills a day, repeated identical sizes on over half the fills at over 100 fills a day, wash volume, hedged or linked books.
* **Entry-time concentration** (added after the winners study found one wallet entering 100% of its 381 round trips in the 00:00 UTC hour): over at least 5 active days, hour-of-day entropy of 0.15 or less, or more than 70% of fills in one hour, is a scheduler. 26 of the 2,598 cached wallets trip it; none of the nine known humans does. It removed that wallet from the verified list.
* A real trader needs a non-hard-reject, human probability of 0.60 or more, positive realised gain in the window, positive month PnL when the portfolio is known, and quality of 0.25 or more.

The thresholds come from first principles (fill rates of market makers, a minimum sample), not from the ground truth. The 1,000-fills threshold is the one number the ground truth informed: the three market-making firms in the set run at 1,200 to 48,000 fills a day, the known humans at 0 to 340.

## Result on the ground truth

* Humans flagged as non-human on behaviour alone: 1 of 9 (AguilaTrades, human probability 0.55, because 338 fills a day of mostly resting orders looks like a market maker). Old rules: 8 of 9.
* Bots flagged as non-human on behaviour alone: 3 of 7 (the three with fill rates above 1,000 a day). The other four are low-rate wallets that behaviour alone cannot separate from a person. All seven fail the full pipeline anyway, four on profit.
* Bots passing as real traders: 0 of 7. Humans passing: JamesWynnReal and Anti-CZ Whale; the others lost money in the window, which is a correct profit verdict and a correct human verdict.
* Precision on the bots is therefore lower on behaviour (3 of 7, old rules 6 of 7) and equal on the full pipeline (0 of 7 pass). The old rules bought their bot recall by rejecting humans.

## Re-run over every cached wallet

Wallets with fills on record: see the README table or `site/data/audit.json`; old rules pass 44, the scored model passes 359 (318 of them not passed by the old rules; 3 old passers do not clear the new quality bar) (the number grows as the census and fastscan add wallets). The new passers are a probable tier, not a verified one: the census keeps the strict list ("verified") and the scored list ("probable") separately and shows both.

## Limits

* Fills per day counts partial fills; a whale's single order can print hundreds. Order counts would be a better rate and are not in the cache.
* Low-rate market makers and bots with human-like timing pass the behaviour model. Net-position and two-sided-quoting tests need clearinghouse and order data and are not applied to cached wallets; fastscan applies the hedge check live.
* The profit window is 30 days. A lucky month passes. Quality is a screen, not skill proof.
* Ground-truth attributions are third-party and unverified.
