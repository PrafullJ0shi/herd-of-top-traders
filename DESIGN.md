# Design

Herd of Top Traders tells a beginner what to do with HYPE and SOL right now, and lets anyone who wants more dig into how that call is made. This file describes the version that ships: a first screen that answers the question in plain words, the signal record and a live move feed under it, a live 3D herd, a leaderboard, and everything else folded away under "More detail".

## Direction

**Clarity first, depth second.** The test for the first screen: a first-time trader understands what to do within 10 seconds. So it holds only:

1. A title that is the question: "HYPE and SOL: what to do right now".
2. One card per coin: BUY, SELL or WAIT in large type, a few plain words ("bet the price goes down"), one line on why, and for BUY or SELL the entry, stop, TP1 and TP2, plus "Take half at TP1, then move your stop to your entry price." A BUY or SELL card also has one line with our real sent-signal record (wins, losses, net after costs, from `data/signal_record.json`) linking to "Our signals". A 3-day hourly price chart shows those prices as lines, with Stop, Entry, TP1 and TP2 labels spread so they never overlap. A thin bar shows how many of the most reliable traders holding the coin bet up and down.
3. A three-step "How to use this" strip.
4. A small but visible "Paper / untested, not advice" tag, which also says the past tests found no proven edge.
5. Tooltips on every term (long, short, entry, stop, TP, funding, herd) and a "Words used here" glossary.

Beside the title sits **the herd cat**: a grey fluffy cat drawn in SVG (`scripts/make_mascot.py` writes `site/img/mascot.svg`) sitting on a small monitor whose screen shows today's reading per coin from `data/meter.json`. Its head and eyes follow the pointer or a touch; when idle it blinks, twitches an ear, sways its tail and glances down at the screen. It is decoration with a job (the monitor repeats the answer) and never covers the cards: on desktop it has its own grid column, on phones it is 108 px wide in the top-right corner. Reduced motion: a still cat, no tracking. The loop runs only while the pointer moves or the head is settling, and stops off screen.

On phones a row of two chips ("HYPE WAIT", "SOL SELL") sits under the title so the answer shows before any scrolling.

Below that: the 3D herd (one dot per real trader, split into betting-down and betting-up clusters for the chosen coin), the leaderboard, and "More detail", where every research section is a closed fold.

Patterns borrowed from open-source dashboards: one long-against-short bar per coin (drkxbt/whales), an inline definition on every term and a plain leaderboard (matthewrahm/hyper-track), and the trade drawn on the candle chart as entry, stop and take-profit lines (FreqUI and frequi-dashboard).

Every number is read from a data file or Hyperliquid's public API at load time. Nothing is typed into the HTML or the README by hand.

## Avoid

- More than one accent colour. No rainbow or multi-hue gradients, no neon, no glass effects.
- Motion that does not show something: no looping pulses, no autoplaying carousels, no parallax on text. Nothing moves on the answer cards except a slight tilt under a mouse.
- Jargon on the first screen: no R multiples, ATR, tiers or scores there; those live in the folds.
- Unmeasured giant numbers. Every counter counts up to a value from a data file.
- Claims of an edge. The page says plainly that no test has shown one; the $100 trade box is labelled paper / untested, not advice.
- Swearing and slang, in text, alt text or the handwritten images.
- Inter, Roboto, Space Grotesk or Geist as the reading face.

## Type

Two families, vendored as woff2 under `site/fonts/` (SIL Open Font License).

| Role | Family | Size |
| --- | --- | --- |
| Hero title | Source Serif 4, 600 | clamp 44–96 px, line height .98 |
| Section title | Source Serif 4, 600 | clamp 32–56 px |
| Sheet heading | Source Serif 4, 600 | 20 px |
| Body, tables, labels | IBM Plex Sans 400/500/600, tabular figures | 13–17 px |
| Section number | IBM Plex Sans 600, accent | 13 px |

The notebook keeps its handwritten headings (SVGs rendered from `scripts/phrases.json` by `scripts/hand_render.py`) in ink and the accent only.

## Colour

| Token | Value | Job |
| --- | --- | --- |
| `--night` | `#0E0D10` | Stage ground |
| `--text-d` / `--muted-d` | `#EFEAE0` / `#A9A398` | Text on the stage |
| `--paper` / `--paper-2` | `#F6F2EA` / `#EDE7DA` | Sheets, table header band |
| `--ink` / `--muted` / `--rule` | `#1B1A18` / `#5D5A53` / `#D2CBBC` | Text and lines on paper |
| `--accent` | `#A3123A` | The one accent on paper: BUY and SELL words, the stop, links, the short side, kiss stamps |
| `--accent-l` | `#E2486E` | The same accent lifted for the dark stage |

In the 3D herd, shorts are the accent, longs are cream and wallets not holding the coin are grey. On paper, long and short are also told apart by the word, the sign and the side (long right of the midline, short left), so every figure reads in greyscale.

## Layout

- Page measure 1160 px with padding that clears the fur frame. Sheets have a 14 px radius and the `--depth` shadow.
- A sticky dock under the first screen (Now, Signals, Live feed, The herd, Leaderboard, More detail).
- Breakpoints at 900, 560 and 480 px. Under 900 px the cards stack, the verdict chips appear and the how-to strip sits above the cards; under 560 px the WAIT card drops its chart and the plan becomes a 2 × 2 grid. In the herd section the globe takes the top half and the words sit under it. Tables scroll sideways inside their own wrapper.

## Page order

1. **Now** (`#top`): the answer cards from `data/meter.json` (labels BUY, SELL, NEUTRAL shown as BUY, SELL, WAIT), the why line from `data/signals_now.json` (persistent tier), the charts from Hyperliquid's `candleSnapshot`, the how-to strip, the paper tag and the glossary. Built by `site/js/answer.js`.
2. **Live feed** (`#x-live-feed`): opens, closes, flips, adds and cuts among wallets in our database, from `data/live_feed.json`. Newest first, time in IST, wallet shortened and linked to the public Hyperliquid explorer, with a tier tag (verified, good, universe) and per-coin open/close and long/short counts for the last 1 hour and 24 hours. A coverage line states how many wallets are watched and when the last full verified pass ran. The browser re-reads the file every minute. Paper / untested, not advice. Built by `site/js/live_feed.js`.
3. **The herd** (`#hero`): the three.js field, coin switch with the lava logos, counters (addresses checked, looked at closely, real traders found) with "updated X min ago" from `universe.json`'s `updated_unix`, and a plain text key.
4. **Leaderboard** (`#x-board`): the ten tracked traders with the most 30-day profit after fees. Plain column names; phones drop two columns.
5. **More detail** (`#more`), each a closed `<details>` fold with a plain one-line summary, in this order:
   - How many traders actually make money? (`hl_active_30d.json`: every wallet active in 30 days, share profitable after fees)
   - How do we find the real traders, and what do they earn? (`universe.json`, `profitability_study.json`, `trader_pnl.json`, `active_baseline.json`)
   - How far has the scan got? (`universe.json`: stages, speed, address sources)
   - Verified traders meter (`verified_meter.json`: long, short and doing nothing across every verified wallet; separate from the live meter v1-30)
   - Where do the top traders stand right now? (`signals_now.json` gauges and tier tables)
   - How is the call made? (`meter.json` via `site/js/meter.js`: all inputs, backtest, live scorecard)
   - Does copying them work? (every result file, failed tests included: copy tests, herd lean, walk-forwards, OI and funding, PBO, weekly persistence, the meter)
   - (Paper calls and grades fold removed; the "Our signals" record at the top replaces it.)
   - Which public wallets do we know about? (`public_wallets.json`)
   - Which research sources did we use? (`research_sources.json`, parsed from `docs/research-sources.md`)
   - How does the trade plan work? (figure and video)
   - What is in the research notebook? (old tabs, handwriting, memes, calibration and backtest tables, the paper $100 trade, Journal marked coming soon; panels open folded)
   - Where does the data come from?
   The folds added for the census, scan, calls and sources are rendered by `site/js/more.js`.

The dock links are Now, Signals, Live feed, The herd, Leaderboard and More detail. Any link to a folded section opens the fold.

## Motion and 3D

- **Herd** (`site/js/hero3d.js`, three.js r160 vendored under `site/vendor/` with its MIT licence): one `Points` draw call, one dot per real trader, a custom shader for the soft round dots and the globe-to-cluster blend. Holders move in a staggered ease when the coin changes; dots that change side fly back to the globe first. The camera drifts with the pointer and eases back as the page scrolls.
- **Cards and sheets**: scroll reveal (fade and a 48 px rise), pointer tilt up to a few degrees on fine pointers only, counters that ease up to their value, gauge needles and arcs that swing in, funnel bars that grow with a stagger.
- **Lava logos** on the coin buttons run their own small WebGL shader and fall back to the poster image.
- **Budget**: device pixel ratio capped at 2 (1.5 on touch), the render loop stops when the hero is off screen or the tab is hidden, only transform and opacity are animated, no layout work in the loop.
- **Reduced motion**: the herd draws one still frame with the holders already in place, reveals show at once, counters print their final value, tilt is off, smooth scrolling is off.
- **No WebGL**: the canvas is removed, the hero keeps its gradient ground and the coin buttons still update the text key.

## Fur frame and kiss stamps

- **Fur frame**: fixed strips along the viewport edge (`site/img/fur-*.svg`), `pointer-events: none`, narrower than the page padding so it never covers text; hidden on phones under 480 px and in print.
- **Kiss stamps**: the drawn lip stamp in the accent beside the title and as the section-end mark, `aria-hidden`.
- Wording around both stays neutral; neither is described on the page.

## Voice

Plain and exact. Numbers first, short sentences, no slang and no swearing. Each section says what was measured, on what window, and what it does not show. "Not financial advice" sits on the notebook sheet, by the trade box and in the footer.

## Accessibility

Text at least 4.5:1 on its ground. Glossary terms are focusable and show their tooltip on focus, hover or tap; Escape closes it. Headings in order. Focus ring 2 px accent. The herd canvas is `aria-hidden`; its text key (`#herdkey`, `aria-live="polite"`) gives the same counts in words. Coin buttons use `aria-pressed`, notebook tabs use `role="tab"`. Tables have captions. The page reads without JavaScript through the links to the raw data files.

## Contrast and the signal record (30 Nov 2026)
- Text on paper (cards, sheets, the notebook) uses ink or `--muted`; links on paper use `--accent`. Stage text styles (`.lede`, `--text-d`) must never reach paper: `.nb .lede` is pinned to ink. Every text node passes WCAG AA (4.5:1, 3:1 for large text) at 320, 390, 768 and 1440 px.
- The notebook has one inner padding for every band (top bar, charts, tabs, panels), and its handwritten tabs wrap to a second row on phones instead of being cut off.
- "Our signals" sits right under the first screen. It comes from `data/signal_record.json` (built by `scripts/signal_record.py` on every publish):
  - chat signals (`data/signal_manual.json`, real values only; null = not recorded), meter BUY/SELL (`data/meter_log.json`), live calls (`calls.json` + `grades.json`) and the automatic scalp setups;
  - graded on public Hyperliquid candles; after-cost results come from `data/own_calls_grade.json`;
  - prices, R and % only. No sizes, balances or account details.
  - headline totals for sent signals sit beside a second row for automatic scalp setups (logged, not sent); a status of void is shown as "order never filled".

## Funnel fold ("Who gets left out, and why?")

A closed fold in More detail, after "How far has the scan got?". It answers one question: how is the whole wallet database sorted, and what do the groups look like. It uses the existing tokens only: paper and ink, the one accent (`--accent`) and IBM Plex Sans. No new colour, no gradient, no glow, no emoji, no cards.

- **Stage bars.** One horizontal bar per outcome, widths in proportion to wallets; only the two real-trader bars use the accent, the rest are muted ink. Count at the end of each bar. Right-angle geometry only, no arrows, no shadows, corner radius 2.
- **Coin mix.** One stacked bar per group, the three biggest coins by traded value and the rest in ink tones; HYPE, when it is one of the three, takes the accent. Labels sit inside a segment only when it is wide enough to hold them.
- **Tables.** The existing `.tbl` style: reasons (kind and outcome) and hold time, fills a day and resting-order share per group.
- **What it never shows.** No address, no short address, no per-wallet row, no account value of Prafull's. Groups under 20 wallets are not shown. Resting (limit) orders are described and never used to exclude a wallet. The wording stays neutral and makes no claim that any group will win.
- Both SVGs carry `role="img"`, a title and a description, and sit in a horizontal scroller so a phone does not scroll the page.
