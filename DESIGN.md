# Design

Herd of Top Traders shows what the real traders on Hyperliquid hold in HYPE and SOL right now, how they were found, and every test of whether copying them pays. This file describes the version that ships: a dark stage with a live 3D herd at the top and paper sheets that float in depth below it. It replaces the flat report layout and brings back the research notebook (handwriting, lava logos, memes, tabs) as one section of the page.

## Direction

A night stage, a herd you can see. The first screen is a three.js field with one dot per real trader. Pick HYPE or SOL and the wallets that hold it leave the globe: shorts gather on the left, longs on the right. Everything below sits on cream paper sheets lifted off the dark ground with depth and a slight pointer tilt, so the numbers stay as easy to read as print.

Every number is read from a data file at load time. Nothing is typed into the HTML or the README by hand.

## Avoid

- More than one accent colour. No rainbow or multi-hue gradients, no neon, no glass effects.
- Motion that does not show something: no looping pulses, no autoplaying carousels, no parallax on text.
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
| `--accent` | `#A3123A` | The one accent on paper: links, focal marks, short side, kiss stamps |
| `--accent-l` | `#E2486E` | The same accent lifted for the dark stage |

In the 3D herd, shorts are the accent, longs are cream and wallets not holding the coin are grey. On paper, long and short are also told apart by the word, the sign and the side (long right of the midline, short left), so every figure reads in greyscale.

## Layout

- Page measure 1160 px with padding that clears the fur frame. Sheets have a 14 px radius and the `--depth` shadow.
- A sticky dock under the hero links to each numbered section and marks the one in view.
- Breakpoints at 900, 560 and 480 px. Under 900 px the herd takes the top half of the first screen and the words sit under it; grids go to one column; tables scroll sideways inside their own wrapper.

## Sections

1. **Herd now**: one sheet per coin with a semicircle gauge (share of persistent holders long, ticks at 30% and 70%), the lean sentence and the three-tier table.
2. **Meter**: filled by `site/js/meter.js` from `data/meter.json` (its own module, rules in `docs/meter-prereg.md`). The page shows the section and its dock link only once the module has rendered, sets its number to 02 and puts its body on a paper sheet. The meter itself is flat: no motion inside it.
3. **How to use it**: four steps, the trade-plan figure and the video.
4. **The traders**: hero counters, screening funnel bars, 30-day PnL against every active wallet, top ten.
5. **Public wallets**: cards for named traders and firms from `data/public_wallets.json` (slimmed into `site/data/` by `scripts/site_extras.py`), with live HYPE and SOL positions and a filter by kind. Attributions are public claims and are labelled as such.
6. **Does copying them work?**: one row per test with its verdict from the result file.
7. **Research notebook**: the old tabbed notebook on one paper sheet: call of the day, pick your herd, Tables L and F, calibration and backtest heat tables with their captions, edge maths, strategy, backtests, track record, the paper $100 trade and the Journal tab (marked coming soon). Panels open folded to about one and a half screens with an "Unfold the whole panel" button.
8. **Where the data comes from**: sources with counts and links to the raw files.

## Motion and 3D

- **Herd** (`site/js/hero3d.js`, three.js r160 vendored under `site/vendor/` with its MIT licence): one `Points` draw call, one dot per real trader, a custom shader for the soft round dots and the globe-to-cluster blend. Holders move in a staggered ease when the coin changes; dots that change side fly back to the globe first. The camera drifts with the pointer and eases back as the page scrolls.
- **Sheets**: scroll reveal (fade and a 48 px rise), pointer tilt up to a few degrees on fine pointers only, counters that ease up to their value, gauge needles and arcs that swing in, funnel bars that grow with a stagger.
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

Text at least 4.5:1 on its ground. Headings in order. Focus ring 2 px accent. The herd canvas is `aria-hidden`; its text key (`#herdkey`, `aria-live="polite"`) gives the same counts in words. Coin buttons use `aria-pressed`, notebook tabs use `role="tab"`. Tables have captions. The page reads without JavaScript through the links to the raw data files.
