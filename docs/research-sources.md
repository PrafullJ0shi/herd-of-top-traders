# Research sources: datasets, methods and formulas

Written 30 Nov 2026, 17:31 IST (UTC+5:30). A pass over Hugging Face, GitHub, Kaggle, arXiv and public docs for material that can help this project: Hyperliquid fills, liquidations, funding, open interest, order books and wallet labels; wallet-profiling and copy-trading research; order-flow, funding and liquidation formulas; position sizing; and backtest-overfitting controls.

Links were checked the same day (HTTP 200 unless noted). Licences are taken from each card or repo; read the page before reusing anything. Earlier passes are in [`hf-sources.md`](hf-sources.md) and [`related-work.md`](related-work.md). TimesFM 2.5 and Chronos-2 were already tested there and showed no edge. This pass adds a catalog, the exact formulas we would use, and three new preregistered tests ([`research-sources-prereg.md`](research-sources-prereg.md), results in [`research-sources-results.md`](research-sources-results.md)). **None of those tests passed.** No edge is claimed.

Kaggle copies of the Ironflow sets are advertised on [ironflow.sh/datasets](https://ironflow.sh/datasets), but requests to the Kaggle dataset URLs from this environment returned HTTP 404, so the Hugging Face copies are the verified links.

## Catalog (25 items)

Priority: **high** = use or keep using; **medium** = useful background or a library we can call; **low** = look up, do not build around. "Tried this pass" means a sample was downloaded and/or a preregistered test was run on 30 Nov 2026.

| # | Name | Link | What it gives | Licence | How we'd use it | Priority |
|---|---|---|---|---|---|---|
| 1 | Hydromancer Reservoir | [Hugging Face](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir) | One year of perp and spot fills with wallet addresses (18 Nov 2025–17 Nov 2026), 1-minute candles, top-20 order books, liquidations with addresses (from 28 Jul 2025), ADL, monthly position and account-value snapshots | CC BY 4.0, not gated | Already the main fill source (bulk scan, persistence, profiles). Liquidation and snapshot tables are still under-used. | High |
| 2 | ProbioticFarmer augmented copytrading | [Hugging Face](https://huggingface.co/datasets/ProbioticFarmer/hyperliquid-augmented-copytrading) | Genesis-to-Oct 2026 fills, daily account values (~18 GB), 1s candles, 1m books, liquidations, and `asset_ctxs`: hourly funding, open interest and oracle prices (~9.5 GB, MIT) | MIT | Account-value snapshots already ingested for addresses. `asset_ctxs` is a commercial-friendly OI+funding history; Ironflow was used this pass only because it is smaller. | High |
| 3 | Ironflow open interest | [Hugging Face](https://huggingface.co/datasets/ironflow/hyperliquid-open-interest) | Hourly OI, mark and oracle for every perp, 20 May 2023–31 Jul 2026, 4.80M rows, 120 MB | CC BY-NC 4.0 (credit Ironflow; no commercial use or redistribution of the files) | **Tried this pass** (Test 1). Good long OI history, but it ends 31 Jul 2026 and cannot be committed or used in a commercial product. Prefer ProbioticFarmer `asset_ctxs` or the official API for anything we ship. | High (research only) |
| 4 | Ironflow funding | [Hugging Face](https://huggingface.co/datasets/ironflow/hyperliquid-funding) | Every settled funding rate, 12 May 2023–31 Jul 2026, with premium | CC BY-NC 4.0 | We already store official `fundingHistory` (current, no NC restriction). Use Ironflow only if we need a cross-check of old months. | Medium |
| 5 | Ironflow liquidations | [Hugging Face](https://huggingface.co/datasets/ironflow/hyperliquid-liquidations) | 2.19M liquidated positions / 6.49M fills, 25 May 2025–31 Jul 2026; no wallet addresses | CC BY-NC 4.0 | Reservoir's liquidation table has addresses and a more usable licence. Skip unless we need a second tape. | Low |
| 6 | Ironflow trades / sample day | [trades](https://huggingface.co/datasets/ironflow/hyperliquid-trades), [sample day](https://huggingface.co/datasets/ironflow/hyperliquid-sample-day) | Public trades without wallets; one boxed UTC day (27 Aug 2026) in every Ironflow schema | CC BY-NC 4.0 | Schema sandbox only. New trade files have no addresses. | Low |
| 7 | craftify builder liquidation panel | [Hugging Face](https://huggingface.co/datasets/craftify2221/hyperliquid-builder-liquidation-panel) | Account-day panel and account lists (~497k addresses) | ODC-BY | Already used to grow the universe. | Medium |
| 8 | AlphaYou copyability snapshot | [Hugging Face](https://huggingface.co/datasets/vanshb95/alphayou-hyperliquid-copyability-2026-09-17) | Frozen 100-wallet copyability list | CC BY 4.0 | Already ingested. Too small to be a universe. | Low |
| 9 | Reservoir liquidations and ADL | same Reservoir repo, `liquidations/` and `adl/adl_all.parquet` | 7.86M liquidation fills from 529,041 accounts; 44,728 ADL fills | CC BY 4.0 | Point-in-time forced-selling tape with addresses, including the 10 Oct 2025 crash day. Better than Ironflow for this project. | High |
| 10 | Reservoir position and account snapshots | same repo, `snapshots/` | 13 dates (15 Dec 2025, monthly 1sts, 17 Nov 2026): open positions with leverage, entry, liquidation price, funding PnL; and every account's value | CC BY 4.0 | Month-start leverage and liquidation distance for the scored herd; a second address source. Files are tens of MB each. Not pulled this pass (the three tests used OI, PBO and fills). | High |
| 11 | Official Hyperliquid info API | [docs](https://hyperliquid.gitbook.io/hyperliquid-docs) / `https://api.hyperliquid.xyz/info` | Live and historical candles, `fundingHistory`, clearinghouse state, user fills | Public API (no dataset licence; do not republish a full scrape as our own dataset) | Already how we get candles, funding, and the live herd. The right source for anything after Ironflow's 90-day delay. | High |
| 12 | Official funding and liquidation rules | [Funding](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding), [Liquidations](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations) | Exact F, premium, hourly payment, cap, and `liq_price` formula | Publisher's docs (cite and follow them) | The formulas section below. Use these, not a generic CEX write-up, when we mark funding or a liquidation price. | High |
| 13 | Who Loses and Why? | [AFT 2026 PDF](https://drops.dagstuhl.de/storage/00lipics/lipics-vol395-aft2026/LIPIcs.AFT.2026.36/LIPIcs.AFT.2026.36.pdf) | 729,540 Hyperliquid wallets as market makers, front-end traders and algorithmic takers; front-end traders lose $1.11B | Paper (see the PDF) | Supports the screen: most retail wallets lose. Classification ideas, not a public label file. | High |
| 14 | Beyond Anonymous Order Flow | [arXiv 2611.05218](https://arxiv.org/abs/2611.05218) | Wallet identity as a feature; markout ranks persist across adjacent ten-day windows (Spearman 0.52) at a one-second horizon | Paper | Skill at seconds is not something a human copier can trade. Already cited in related work. | Medium |
| 15 | The Limits of Behavioral Early Warning | [arXiv 2611.27988](https://arxiv.org/abs/2611.27988) | Pre-registered, full-universe Hyperliquid study of copy-trading blow-ups; leverage tripwires have high precision, negligible recall | Paper | A caution against “we will see the blow-up coming” as a copy-trading safety net. | High |
| 16 | Beyond Profit Rankings (smart money) | [arXiv 2610.34754](https://arxiv.org/abs/2610.34754) | Weekly logistic persistence of profitable wallets (Polymarket); live copy trading still lost after delay and costs | Paper | **Tried this pass** (Test 3) on Hyperliquid fills. Same qualitative result: a short-term green flag, no positive median next week. | High |
| 17 | Copy-trading persistence, 4,000 HL accounts | [regimetoken.xyz/copy](https://regimetoken.xyz/copy) | 18.9% of a month's top return decile stayed there next month (chance 10%); next-month profitability almost the same as every active account | Public write-up (cite the page) | Independent confirmation that leaderboard copy is weak at a monthly horizon. | Medium |
| 18 | Liquidation cascade mechanics | [arXiv 2608.03616](https://arxiv.org/abs/2608.03616) | Forced selling concentrated early in a cascade (the paper reports 87.8% in the first 30 minutes) | Paper | Context for a liquidation map. A 24-hour hold already failed a cascade-continuation test in `fastbt-hf2.md`. | Medium |
| 19 | Autodeleveraging | [arXiv 2512.01112](https://arxiv.org/abs/2512.01112) | ADL during the 10 Oct 2025 crash; solvency versus fairness | Paper | Why a “winning” account can still be haircut. Pair with Reservoir `adl`. | Medium |
| 20 | Cont–Kukanov–Stoikov OFI | [arXiv 1011.6402](https://arxiv.org/abs/1011.6402) | Canonical best-quote order-flow imbalance | Paper | Formula below. A 1-hour OFI fade was already tested and did not survive costs at the live-call horizon. | Medium |
| 21 | Deflated Sharpe ratio | [Bailey & López de Prado PDF](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) | DSR = PSR at a multiple-testing threshold SR₀ built from N and the variance of trial Sharpes | Paper (SSRN pages returned HTTP 403 here; this PDF returned 200) | Already in `research/edge/stats.py`. Reported again this pass. | High |
| 22 | Probability of backtest overfitting | [Bailey, Borwein, López de Prado & Zhu PDF](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) | PBO via combinatorially symmetric cross-validation (CSCV) | Paper | **Tried this pass** (Test 2). New helper `pbo_cscv` in `research/research_sources_tests.py`. PBO of the published 33-variant long family is 0.775. | High |
| 23 | White's reality check | White, H. (2000), “A Reality Check for Data Snooping,” *Econometrica* 68(5), 1097–1126 | Bootstrap test of whether the best of N variants beats a benchmark after selection | Journal article | Already used on every serious backtest in this repo. Still the pass-rule gate. | High |
| 24 | purged-cross-validation (DSR helpers) | [eslazarev/purged-cross-validation](https://github.com/eslazarev/purged-cross-validation) | scikit-learn purged / embargo / combinatorial CV, plus DSR and a PBO helper | MIT | A clean library if we do not want to keep a private CSCV copy. This pass implemented the paper directly so the test has no new dependency. | Medium |
| 25 | Wallet-label and copy-trading code | [Aary992/wallet-labeled-tape](https://github.com/Aary992/wallet-labeled-tape) (MIT); [ssanin82/hyperliquid-copy-trader](https://github.com/ssanin82/hyperliquid-copy-trader) (MIT); official [hyperliquid-python-sdk](https://github.com/hyperliquid-dex/hyperliquid-python-sdk) (MIT) | Local scoring math and bot/style heuristics; official Python SDK | MIT | Tape's scoring is usable as a second opinion, with our own labels. The copy-trader repo has no public ground-truth bot labels (same limit noted in related work). The SDK is the supported client. | Medium |

### Looked at, not in the table as a thing to build on

- **QuantFeatures/hyperliquid-features** ([card](https://huggingface.co/datasets/QuantFeatures/hyperliquid-features)): HYPE features, no SOL, gated, “Sample Evaluation License” (internal evaluation only; no production or redistribution). Not used.
- **gionuibk/hyperliquidL2Book-v2**, **hyperliquid-node-fills-by-block**, **hyperliquid-node-trades**: large tapes; the Hub API did not list a clear SPDX licence (only region/size tags). Left alone.
- **thuztra/thuztra-checks** ([GitHub](https://github.com/thuztra/thuztra-checks), Apache-2.0): includes PBO and White's reality check. Not added as a dependency this pass.
- **TimesFM 2.5** (Apache-2.0) and **Chronos-2** (Apache-2.0): already tested; no edge. See `docs/hf-models-results.md`.
- **Public Trader Identity** ([arXiv 2608.04373](https://arxiv.org/abs/2608.04373)) and **Trading in the Sunshine** ([arXiv 2606.15715](https://arxiv.org/abs/2606.15715)): background on identity and hidden metaorders.
- Hudson & Thames **mlfinlab**: DSR implementations exist, but the library is proprietary. Do not add it.

## Formulas we would use

Notation is written so it can be copied into code. These are definitions, not evidence of an edge.

### 1. Hyperliquid funding (official)

The published 8-hour rate is

\[
F = P + \mathrm{clamp}(I - P,\,-0.0005,\,0.0005)
\]

with interest \(I = 0.0001\) (0.01% per 8 hours) and \(P\) the premium index, sampled every 5 seconds and averaged over the hour. For native perps

\[
P = \frac{\mathrm{impact\_price\_difference}}{\mathrm{oracle\_price}},
\]

\[
\mathrm{impact\_price\_difference} = \max(\mathrm{impact\_bid} - \mathrm{oracle},\,0) - \max(\mathrm{oracle} - \mathrm{impact\_ask},\,0).
\]

Funding is paid every hour at one eighth of \(F\). The payment on a position is

\[
\mathrm{payment} = \mathrm{position\_size} \times \mathrm{oracle\_price} \times \mathrm{funding\_rate}.
\]

Positive `funding_rate` means longs pay shorts. The hourly rate is capped at 0.5% per hour. HIP-3 uses a mid-impact premium, \((0.5(\mathrm{impact\_bid}+\mathrm{impact\_ask})/\mathrm{oracle})-1\). Source: the official funding page linked above.

A simple crowding feature we already use: let \(f_{24}\) be the mean official hourly rate over the 24 hours ending at a bar close, and \(z_f\) its z-score against the previous 30 days of \(f_{24}\). A fade says short when \(z_f\) is high and long when it is low. That family has been tested on the long candle history and has not passed a reality check after costs.

### 2. Hyperliquid liquidation price (official)

\[
\mathrm{liq\_price} = \mathrm{price} - \mathrm{side} \times \frac{\mathrm{margin\_available}}{\mathrm{position\_size}} \div (1 - l \times \mathrm{side})
\]

with \(\mathrm{side}=+1\) for a long and \(-1\) for a short, and \(l = 1/\mathrm{MAINTENANCE\_LEVERAGE}\). For cross margin, \(\mathrm{margin\_available} = \mathrm{account\_value} - \mathrm{maintenance\_margin\_required}\); leverage does not change the price, but other cross PnL and funding do. For isolated margin, \(\mathrm{margin\_available} = \mathrm{isolated\_margin} - \mathrm{maintenance\_margin\_required}\). Maintenance margin is half of the initial margin at max leverage (about 1.25% to 16.7% depending on the asset). A backstop (liquidator vault) can take the position if equity falls below two thirds of maintenance margin. Source: the official liquidations page.

### 3. Order-flow imbalance

Best-quote OFI (Cont, Kukanov and Stoikov, 2014). For each event at the best bid/ask,

\[
e_n = q^B_n\,1_{\{P^B_n \ge P^B_{n-1}\}} - q^B_{n-1}\,1_{\{P^B_n \le P^B_{n-1}\}} - q^A_n\,1_{\{P^A_n \le P^A_{n-1}\}} + q^A_{n-1}\,1_{\{P^A_n \ge P^A_{n-1}\}}.
\]

OFI over an interval is \(\sum e_n\). A coarser trade-tape version (already used on Reservoir fills) is

\[
I = \frac{V_{\mathrm{buy}} - V_{\mathrm{sell}}}{V_{\mathrm{buy}} + V_{\mathrm{sell}}},
\]

with buys and sells taken from taker (`crossed`) fills. Neither form showed an after-cost edge at the live 24-hour call horizon.

### 4. Position sizing, ATR stops and R-multiples

Fixed risk (the live call already does this in spirit: $2 risk on a $100 account):

\[
\mathrm{size} = \frac{\mathrm{equity} \times r}{R},\qquad R = k \times \mathrm{ATR},
\]

with \(r\) the fraction of equity at risk if the stop is hit (for example 0.02) and \(k\) the stop multiple (the live call uses \(k=3\) on 1-hour ATR). Wilder's true range is

\[
\mathrm{TR}_t = \max(H_t-L_t,\,|H_t-C_{t-1}|,\,|L_t-C_{t-1}|),
\]

and ATR is Wilder's smoothed average of TR (commonly 14 bars). An outcome in R-multiples (Van Tharp) is \(\mathrm{PnL}/R\). The live take-profits at 2R and 4R, half each, with the stop moved to entry after the first take-profit, are this language.

Kelly's growth-optimal fraction for a bet that wins with probability \(p\) and pays \(b\) times the amount risked is

\[
f^* = p - \frac{1-p}{b} = \frac{bp - (1-p)}{b}.
\]

If \(f^* \le 0\), do not bet. Full Kelly assumes known, stable \(p\) and \(b\) and produces large drawdowns; a common ceiling is half-Kelly, \(f^*/2\) (Thorp). We would treat Kelly as a cap on \(r\), not as a reason to size up a rule that has not passed an out-of-sample test.

### 5. Overfitting controls

Probabilistic Sharpe ratio (Bailey and López de Prado), with \(\widehat{\mathrm{SR}}\) the *per-period* Sharpe, \(T\) the number of observations, \(\hat\gamma_3\) skewness and \(\hat\gamma_4\) raw kurtosis (3 if normal):

\[
\mathrm{PSR}(\mathrm{SR}^*) = \Phi\!\left(\frac{(\widehat{\mathrm{SR}}-\mathrm{SR}^*)\sqrt{T-1}}{\sqrt{1 - \hat\gamma_3\widehat{\mathrm{SR}} + ((\hat\gamma_4-1)/4)\widehat{\mathrm{SR}}^2}}\right).
\]

Deflated Sharpe: \(\mathrm{DSR}=\mathrm{PSR}(\mathrm{SR}_0)\), where the expected maximum of \(N\) trials is

\[
\mathrm{SR}_0 = \sqrt{V[\{\widehat{\mathrm{SR}}_n\}]}\left[(1-\gamma)\Phi^{-1}\!\left(1-\tfrac{1}{N}\right) + \gamma\Phi^{-1}\!\left(1-\tfrac{1}{Ne}\right)\right],
\]

with \(\gamma \approx 0.5772156649\). Implemented in `research/edge/stats.py`.

PBO via CSCV: split a \(T\times N\) return matrix into \(S=16\) contiguous blocks; for every way of taking 8 blocks as in-sample, pick the highest in-sample Sharpe and read its out-of-sample relative rank \(\omega\) (1 = best, \(1/N\) = worst). \(\mathrm{PBO}\) is the fraction of splits with \(\omega \le 0.5\). Implemented this pass as `pbo_cscv`. A value near 0.5 is chance; above 0.5 means the selection process is harmful.

White's reality check tests \(H_0:\max_k \mathbb{E}[d_{k,t}] \le 0\) with a stationary bootstrap of the centered loss differentials of every variant. Already implemented; family p below 0.05 is the usual pass gate, together with a positive out-of-sample mean after costs.

### 6. Weekly persistence (copy screen)

For wallet \(i\) in week \(t\), \(\pi_{i,t}\) is net realised PnL after fees (funding excluded if we only have fills), and \(Y_{i,t+1}=1\{\pi_{i,t+1}>0\}\). A logistic model is

\[
\hat p_{i,t+1} = \sigma(X_{i,t}\beta) = \frac{1}{1+e^{-X_{i,t}\beta}},
\]

fit only on earlier week-pairs and scored with Brier and AUC on a later pair. A pass still requires a positive median net, not only a better-than-chance AUC.

## What was tried this pass

1. **Ironflow open interest + official funding** (items 3, 11, 12): six frozen variants, including OI momentum, OI fade, and a crowding rule. Best OOS mean was always-long. Reality-check p = 0.3738. No pass.
2. **PBO / CSCV** (items 22, 21, 23): PBO = 0.5089 on the new OI family (chance) and **0.7750** on the published 33-variant long_lab family (selection harmful).
3. **Weekly persistence logistic** (item 16) on Reservoir fills: 41,272 wallets in the test week-pair. M2 (the pass-rule model) AUC 0.405, interval 0.399–0.411. Last week's winners were green more often (39.7% vs 27.2%) but the median net was still negative (−$17.92). No copyable edge.

Details and the exact numbers are in [`research-sources-results.md`](research-sources-results.md).
