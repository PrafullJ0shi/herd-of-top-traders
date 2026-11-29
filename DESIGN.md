# Design

A scalp-only reading of what the best Hyperliquid wallets hold in HYPE and SOL, plus an honest test of whether copying them makes money. Written before any markup, then revised once when the brief changed from "tally sheet" to "Ductus crayon notebook". This file describes the version that ships.

The page is a **kid's school notebook that someone filled with trading maths**: off-white paper, headings written by hand, crayon underlines and circles, crayon chart strokes. The layout underneath is exact and ruled. The voice is the part that swears. Numbers never do: every figure is measured or computed from public data, and the copy around it is allowed to be crude.

Sibling of the BTC plate (`hyperliquid-btc-signal`) and the metal forge: it keeps the BTC plate's skeleton (masthead, tabs, "Table n" captions, JSON-driven) and changes everything a reader sees first.

## Avoid

- Gradients, glows, neon, glassmorphism, blur, drop shadows, rounded pills, coloured side-stripes on cards.
- Dark hacker-terminal mode, green-on-black, scanlines.
- Rockets, flames, diamond hands or any emoji. Faux-3D coins.
- A formulaic hero (badge, huge headline, two buttons); three equal feature cards; nested cards.
- Giant decorative statistics that are not a measured number.
- Inter, Roboto, Space Grotesk, Geist, or any default sans for the body.
- Pulsing "live" dots and other decorative motion.
- Slurs, or anything hateful about groups of people. Crude is fine, cruel to people is not. The jokes are aimed at price, the herd and the author's own bad ideas.
- Handwriting for anything that must be exact. Numbers, tables and long text are never handwritten.

## Direction

### Two voices of type

1. **Ductus handwriting** for headings, tab names, signal labels and short callouts. It is rendered offline with [ductus](https://github.com/PrafullJ0shi/ductus) (the Graves RNN writer with OCR read-back, default public hand, fixed seeds), traced to SVG outlines, then drawn in crayon: a slight stroke thickening, an `feTurbulence` displacement for the waxy edge and a high-frequency grain that lets the paper show through. Only the finished SVGs are in the repo (`site/hand/`). `scripts/hand_render.py` and `scripts/phrases.json` rebuild them. Every handwritten image carries its text as `alt`, so the page reads the same with images off.
2. **IBM Plex Sans** (400, 500, 600; vendored woff2) for every number, table, caption and paragraph. One font, tabular figures, no handwriting. This is the "clean, readable" half of the page.

Type scale for the readable font (px): 12, 14, 16, 20. Handwritten images are sized by height from the same family of steps: 28, 40, 56, 88. Body 14 / 1.6, table 13 / 1.45, prose capped at 68ch.

### Colour: a crayon box with jobs

This replaces the earlier single-accent rule for this site only. Crayons have roles so the page can use four colours without becoming confetti.

| Crayon | Value | Job |
| --- | --- | --- |
| Paper | `#F7F2E7` | Page ground. Flat. |
| Paper-2 | `#EDE6D6` | Table header bands, the strip behind the tabs |
| Ink | `#23201B` | All text, axes, hairlines |
| Muted | `#56503F` | Captions (at least 6:1 on paper) |
| Hairline | `#B9AF98` | Table rules, gridlines |
| Waxy green | `#26743B` | Long, up, a profit, "this worked" |
| Waxy red | `#C8321E` | Short, down, a loss, warnings, "cooked" |
| Waxy blue | `#2B4FB8` | The call, active tab, links, the herd pointer, structure |
| Waxy yellow | `#E3A900` | Highlighter blob behind the one number that matters (never as text colour) |

Every coloured mark is a crayon mark: a rough-edged, grainy fill or stroke, never a clean vector line. Flat colour only, no gradients. Long and short are never told apart by colour alone: position (above or below the baseline), the words and the sign all carry it too, so the page works in greyscale.

### Crayon furniture, drawn in code

- **Underline**: a wobbly double stroke under the active tab and under section headings. **Circle**: a loose, overshooting ellipse around the one figure per section that matters. Both are generated in `site/js/scribble.js` from a seeded random, so they are stable across reloads, and drawn with the crayon filter.
- **Chart strokes**: lines and ticks use the same crayon filter. Axes and gridlines stay clean 1px hairlines so values can be read.
- **Highlighter**: a rough yellow rectangle behind the winning variant and the headline P(long).
- No texture on the paper itself. The crayon belongs to the marks.

### The central figure: the comb

Each weighted top wallet is one crayon tick on a shared baseline: up is long (green), down is short (red), length is that wallet's weight, heaviest on the left. A blue pointer on a 0 to 1 scale marks the weighted P(long), with the 0.40 and 0.60 thresholds ticked. Beside it, Table L carries the same numbers in the readable font, so the comb is data and not decoration.

### Layout

- Masthead: handwritten title left, build time and a plain "not financial advice" right, a 1px hairline, then four handwritten tabs. Active tab gets a blue crayon underline.
- **Live**: two columns separated by one hairline, HYPE and SOL. Each: handwritten verdict, the handwritten one-liner, the P(long) number with its interval on a yellow blob, the comb, Table L (rows now, 30m ago, 1h ago, 4h ago), and the net flow. A shared "the call" ledger sits below with the calibration table.
- **Strategy**: a numbered two-column ledger of exact rules, one hand-ruled flow diagram, and the profit-booking ladder drawn to scale.
- **Backtest**: the verdict in handwriting, then the per-asset, per-timeframe table, equity curves as small multiples on a shared log scale, the variant table, baselines and the bias table.
- **Method**: the data window first, then sources, then what can go wrong.
- Spacing unit 8px; gaps 8, 16, 24, 40, 64; hairlines 1px; measure 1120px. Radius 0 everywhere except crayon shapes, which are not boxes.

### Charts and diagrams

Follow diagram-design-2 where it does not conflict with the crayon brief: one idea per figure, direct labels instead of legends, labels masked where they cross a line, orthogonal connectors in the flow diagram, a 4px structural grid, at most nine nodes, no shadows, no legend inside the plot. Colour is used by role (table above), not for decoration. Each chart has `role="img"`, a `<title>`, a `<desc>`, and a numeric table equivalent on the same tab.

### Voice

Degen, and says so. The headings, signal labels, empty and error states, the strategy explainer and the backtest verdict swear and use crude trader slang. The README carries a lighter version.

1. Swear at the market, the herd and ourselves. Never at a person or a group.
2. The number comes first and is exact; the joke never changes the number.
3. The verdict is unambiguous even when the sentence is rude.
4. "Not financial advice" is stated plainly in the masthead and at the foot of every tab. The handwritten jokey version is extra, never a substitute.

| State | Handwritten label |
| --- | --- |
| LONG | APE LONG: the whales are fucking bidding |
| SHORT | SHORT IT: the top wallets are dumping |
| NEUTRAL | SIT ON YOUR HANDS: the herd can't make up its shit |
| Thin herd | NOBODY'S HOME: too few top wallets to call it |
| Load error | the data fetch got rekt: reload, or open an issue |
| Stale snapshot | this reading is old as hell |
| Backtest, not profitable | NOT PROFITABLE: this herd is cooked |
| Backtest, profitable but thin | PROFITABLE ON PAPER: tiny sample, don't go ape on it |

### Accessibility

Body text at least 4.5:1 on paper. Handwritten images are decorative duplicates of their `alt` text, which carries the sentence. Tabs are real buttons with `role="tab"`; focus ring is a 2px blue outline. No motion. Greyscale-safe (see colour).

## Update, 29 Nov 2026: more colour, lava logos, 3D, fur frame

The owner asked for more colour and some spectacle. This overrides the no-glow and single-accent rules for the elements listed here only. Everything else (flat paper, ruled layout, tables in Plex, no gradients on content) is unchanged.

| Crayon | Value | Job |
| --- | --- | --- |
| Lava | `#E8590C` | Accent: active filters and the 3D mode buttons, the lava logos |
| Rose | `#C2185B` | Kiss marks (winning calls, the hero), the herd-version note, link hover |
| Teal | `#0E7C86` | HYPE labels |
| Violet | `#6B3FA0` | SOL labels |

Green is still long, a profit and verified; red is still short, a loss and cooked; blue is still the call, links and structure.

- **Lava logos**: HYPE and SOL as molten lava with a soft aura, drawn by a WebGL fragment shader (`site/js/lava.js`, no library) from the coins' own icon paths as served by Hyperliquid. A reserved 160 px box holds a static SVG poster until the shader is ready, so nothing moves.
- **3D charts**: `site/js/herd3d.js`, three.js (a trimmed build, about 126 KB gzipped, `site/vendor/`). The herd cloud puts each verified (green) or probable (blue) trader in space (x equity, y 30-day ROI, z human probability, size by ROI). The bar chart shows out-of-sample return per variant and cell. Loaded only when the band nears the viewport; drag to rotate; paused when off screen or the tab is hidden; a fixed-aspect box with a PNG poster reserves the space.
- **Low-end devices**: reduced motion, 4 or fewer cores, 2 GB or less memory, or a coarse pointer under 700 px get the still poster and a "load 3D" button instead of the animation. Lava shows one still frame.
- **Kiss marks**: a drawn lip stamp (`#kiss` symbol), on the hero and next to each winning live call. Decorative, with a text alternative.
- **Fur frame**: four fixed strips of hair strands along the viewport edge (`site/img/fur-*.svg`), `pointer-events: none`, narrower than the content padding so they never cover text; hidden in print.
- **Copy**: a few light cheeky lines only (the hero line, the size-matters caption). Suggestive humour at most, never explicit; no toggle.
