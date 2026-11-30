# Design

Herd of Top Traders is a public research page. It shows what a screened set of Hyperliquid traders hold in HYPE and SOL right now, how the screen was built, and every test of whether copying them pays. This file is written before the markup and describes the version that ships. It replaces the earlier notebook design (handwriting, crayon colours, lava logos, meme cards), which grew into six tabs and about 60,000 px of tables.

## Direction

A technical report, read top to bottom. The model is a NASA technical memorandum or a Tufte page: numbered sections, plain sentences, tables that carry the numbers, small figures that each make one point. Nothing on the page is decoration except the fur frame and the kiss stamps, which are kept from the previous version and stay at the edges.

Every figure on the page is read from a data file at load time. No number is typed into the HTML or the README by hand.

## Avoid

- Gradients of more than one hue, glows, shadows, blur, glass effects, neon.
- Emoji, icons used as decoration, pulsing "live" dots, any motion other than the browser's own scroll.
- Generic grids of equal cards, a hero with a big headline and two buttons, giant numbers that are not measured.
- Vague taglines. The subtitle says what the page measures.
- Perspective, depth or isometric charts, and any wording about depth effects.
- Claims of an edge, or of beating other traders. The page says plainly that no test has shown one.
- Inter, Roboto, Space Grotesk, Geist as the reading face.
- Raw Mermaid renders. Diagrams are hand-placed SVG.

## Type

Two families, both vendored as woff2 under `site/fonts/` (SIL Open Font License).

| Role | Family | Size / line height |
| --- | --- | --- |
| Page title | Source Serif 4, 600 | 40 / 1.1 (32 on phones) |
| Section title (h2) | Source Serif 4, 600 | 26 / 1.2 |
| Sub-head (h3) | IBM Plex Sans, 600 | 16 / 1.3 |
| Body | Source Serif 4, 400 | 17 / 1.55, measure 68ch |
| Tables, captions, labels, numbers | IBM Plex Sans 400/500, tabular figures | 14 / 1.45 (captions 13) |
| Figure labels | IBM Plex Sans | 12 |

Fixed scale (px): 12, 13, 14, 16, 17, 20, 26, 40. Nothing else.

## Colour

One accent. Everything else is ink on paper.

| Token | Value | Job |
| --- | --- | --- |
| `--paper` | `#FBFAF6` | Page ground, flat |
| `--paper-2` | `#F1EEE6` | Table header band, figure ground |
| `--ink` | `#1B1A18` | Text, axes, bars |
| `--muted` | `#5D5A53` | Captions, secondary text (7:1 on paper) |
| `--rule` | `#D8D3C8` | Hairlines, gridlines |
| `--accent` | `#A3123A` | Links, the one focal mark per figure, kiss stamps, the section numbers |

Long and short are never told apart by colour. They are told apart by the word, the sign and the position (long to the right of the midline, short to the left). The page works in greyscale.

## Spacing and layout

- Spacing unit 4 px; steps 4, 8, 12, 16, 24, 32, 48, 64.
- Content column 760 px for prose; tables and figures may use the full 1080 px measure.
- One page, no tabs. A thin sticky contents bar links to the numbered sections.
- Hairlines are 1 px `--rule`. Corner radius 0.
- Phones (under 720 px): single column, tables scroll sideways inside their own wrapper, figures redraw to the container width.

## Sections

1. **Herd now.** HYPE and SOL side by side: the lean of the persistent traders, the 70% bar, and a table of the three trader tiers. Short sentence with the state.
2. **How to use it.** Four numbered steps, the trade-plan figure (stop, entry, TP1, TP2) and the intro video.
3. **The traders.** The screening funnel figure, why wallets fail, 30-day PnL of the real traders against every active wallet, and the top ten by 30-day profit.
4. **Does copying them work?** One table, one row per preregistered or out-of-sample test, with its verdict read from the result file. A plain sentence above it says no test has shown an edge.
5. **Track record.** Graded calls and the signal scorecard, as logged.
6. **Method and data.** Sources with counts, the limits, and links to the long write-ups in `docs/`.

## Figures

Follow the diagram-design rules: editorial SVG drawn in code, accent on one or two elements only, at most nine nodes, right-angle connectors, labels written directly on the figure (no legend box), no shadows, no Mermaid renders. Each figure has `role="img"`, a `<title>` and a `<desc>`, and the same numbers appear in a table nearby.

- **Lean bar** (per coin): one horizontal bar split at the long/short count of the persistent traders who hold the coin, with ticks at 30% and 70%. The accent marks the side that is over the bar, if any.
- **Funnel**: five rows, log-scale bars, value printed at the end of each bar. The accent is on the final row (real traders).
- **Trade plan**: a vertical price ladder with stop, entry, TP1 and TP2 at their R distances, right-angle leader lines to the labels, and the two management notes (take half at TP1, stop to entry).

## Fur frame and kiss stamps

Kept from the previous version and styled to sit outside the reading column.

- **Fur frame**: fixed strips along the viewport edge (`site/img/fur-*.svg`), `pointer-events: none`, narrower than the page padding so it never covers text, hidden on phones under 480 px and in print.
- **Kiss stamps**: the drawn lip stamp (`#kiss` symbol) in the accent colour, used beside the page title and as the section-end mark. Decorative, `aria-hidden`.
- Wording around both is neutral. They are not described anywhere on the page.

## Voice

Plain and exact. Short sentences, numbers first, no slang and no swearing. Each section says what was measured, on what window, and what it does not show. "Not financial advice" sits in the header and the footer.

## Accessibility

Body text at least 4.5:1 on paper. Real headings in order. Links are underlined. Focus ring 2 px accent. No motion. Tables have captions. The page reads in full without JavaScript through the links to the raw data files.
