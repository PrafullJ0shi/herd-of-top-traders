"""Original degen quote cards about this project's journey, for the pop-up. 1024x538, monochrome, one crayon accent, a drawn motif.
Text is converted to outlines (IBM Plex Sans Condensed, SIL OFL) so the SVG looks the same everywhere. No photos, no stock art.
Run:  .venv/bin/python research/memes/make_memes.py   (then research/memes/render_png.sh for the PNGs)"""
from __future__ import annotations
import math, random
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

OUT = Path(__file__).resolve().parents[2] / "site" / "memes"
FD = Path("/usr/share/fonts/truetype/sand-box/google")
BOLD = TTFont(FD / "IBM Plex Sans Condensed" / "IBMPlexSansCondensed-Bold.ttf")
SEMI = TTFont(FD / "IBM Plex Sans" / "IBMPlexSans-SemiBold.ttf") if (FD / "IBM Plex Sans" / "IBMPlexSans-SemiBold.ttf").exists() else BOLD
W, H, SPLIT = 1024, 538, 512
ACC = "#E2563F"            # the one crayon accent
INK, MID, DIM, DARK = "#F2F2F2", "#9A9A9A", "#5A5A5A", "#1A1A1A"


def run_width(font, s, size):
    cmap = font.getBestCmap(); hmtx = font["hmtx"]; upm = font["head"].unitsPerEm
    return sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in s) * size / upm


def text_path(font, s, x, y, size):
    """Outlines for a string, baseline at y, starting at x."""
    cmap = font.getBestCmap(); gs = font.getGlyphSet(); hm = font["hmtx"]; upm = font["head"].unitsPerEm; k = size / upm
    d, cx = [], x
    for c in s:
        g = cmap.get(ord(c), cmap[32])
        if c != " ":
            pen = SVGPathPen(gs); gs[g].draw(TransformPen(pen, (k, 0, 0, -k, cx, y))); d.append(pen.getCommands())
        cx += hm[g][0] * k
    return " ".join(d), cx


def crayon_line(x1, y1, x2, y2, seed, wob=2.2, w=5):
    r = random.Random(seed); n = 14; pts = []
    for i in range(n + 1):
        t = i / n; pts.append((x1 + (x2 - x1) * t + r.uniform(-wob, wob) * 0.4, y1 + (y2 - y1) * t + r.uniform(-wob, wob)))
    return f'<path d="M{pts[0][0]:.1f},{pts[0][1]:.1f}' + "".join(f" L{x:.1f},{y:.1f}" for x, y in pts[1:]) + f'" stroke="{ACC}" stroke-width="{w}" fill="none" stroke-linecap="round"/>'


# ---------------------------------------------------------------- motifs, drawn in the left panel (0..512 x 0..538)
def candles(seed, n=11, x0=40, x1=472, base=300, amp=120, trend=0.0, crash_at=None):
    r = random.Random(seed); out = []; p = base; step = (x1 - x0) / n; xs = []
    for i in range(n):
        o = p; move = r.uniform(-amp * 0.35, amp * 0.35) - trend * amp * 0.12
        if crash_at is not None and i == crash_at: move = amp * 1.8
        c = o + move; hi = min(o, c) - r.uniform(5, amp * 0.25); lo = max(o, c) + r.uniform(5, amp * 0.25); x = x0 + step * (i + .5)
        up = c < o; col = INK if up else DIM
        out.append(f'<line x1="{x:.1f}" y1="{hi:.1f}" x2="{x:.1f}" y2="{lo:.1f}" stroke="{MID}" stroke-width="3"/>')
        out.append(f'<rect x="{x - step * .28:.1f}" y="{min(o, c):.1f}" width="{step * .56:.1f}" height="{max(abs(c - o), 4):.1f}" fill="{col if up else DARK}" stroke="{col if up else MID}" stroke-width="3"/>')
        xs.append((x, o, c)); p = c
    return "".join(out), xs


def m_whale(seed):
    body = "M30,330 C30,262 110,205 230,205 C330,205 405,244 440,296 C452,262 470,236 500,218 C500,252 494,282 480,308 C500,316 514,332 518,350 C494,344 470,340 452,338 C420,380 330,420 220,420 C110,420 30,392 30,330 Z"
    belly = "M60,350 C140,392 280,402 400,368"
    fish = "".join(f'<path d="M{x},{y} q14,-9 28,0 q-14,9 -28,0 z M{x + 28},{y} l9,-7 v14 z" fill="none" stroke="{ACC}" stroke-width="3.5" stroke-linejoin="round"/>' for x, y in ((92, 150), (136, 132), (70, 118)))
    waves = "".join(f'<path d="M{20 + i * 60},{440 + j * 22} q15,-12 30,0 t30,0" fill="none" stroke="{DIM}" stroke-width="3"/>' for j in range(4) for i in range(8))
    spout = f'<path d="M300,205 C300,170 285,150 270,140 M300,205 C305,165 325,150 345,142 M300,205 L300,150" fill="none" stroke="{MID}" stroke-width="3.5" stroke-linecap="round"/>'
    return (f'<path d="{body}" fill="#202020" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/><path d="{belly}" fill="none" stroke="{MID}" stroke-width="3.5"/>'
            f'<circle cx="112" cy="300" r="7" fill="{INK}"/><path d="M82,326 q22,16 52,6" fill="none" stroke="{INK}" stroke-width="3.5"/>{spout}{waves}{fish}')


def m_liq(seed):
    c, xs = candles(seed, n=9, base=170, amp=70, trend=-0.2, crash_at=6)
    yl = 330
    return (c + f'<line x1="24" y1="{yl}" x2="488" y2="{yl}" stroke="{ACC}" stroke-width="4.5" stroke-dasharray="14 9"/>'
            f'<text x="30" y="{yl + 30}" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="21" font-weight="700">LIQUIDATION</text>'
            f'<path d="M388,462 l36,36 m0,-36 l-36,36" stroke="{ACC}" stroke-width="7" stroke-linecap="round"/><text x="30" y="500" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="19">10x isolated</text>')


def m_bot(seed):
    r = random.Random(seed)
    head = (f'<rect x="150" y="150" width="212" height="190" rx="16" fill="#202020" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="256" y1="150" x2="256" y2="108" stroke="{INK}" stroke-width="5"/><circle cx="256" cy="98" r="11" fill="none" stroke="{ACC}" stroke-width="5"/>'
            f'<rect x="188" y="205" width="48" height="38" fill="none" stroke="{INK}" stroke-width="5"/><rect x="276" y="205" width="48" height="38" fill="none" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="212" cy="224" r="7" fill="{ACC}"/><circle cx="300" cy="224" r="7" fill="{ACC}"/>'
            f'<path d="M196,300 H316" stroke="{INK}" stroke-width="5"/>' + "".join(f'<path d="M{206 + i * 20},292 v16" stroke="{INK}" stroke-width="4"/>' for i in range(6)) +
            f'<rect x="120" y="215" width="30" height="64" fill="#202020" stroke="{INK}" stroke-width="4"/><rect x="362" y="215" width="30" height="64" fill="#202020" stroke="{INK}" stroke-width="4"/>'
            f'<path d="M190,340 v36 h132 v-36" fill="none" stroke="{INK}" stroke-width="5"/>')
    rows = "".join(f'<text x="{28 + (i % 3) * 160}" y="{430 + (i // 3) * 24}" fill="{DIM}" font-family="IBM Plex Mono, monospace" font-size="16">{"".join(r.choice("01") for _ in range(10))}</text>' for i in range(6))
    return head + rows + f'<text x="150" y="70" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="19">sleep: none</text>'


def m_ticks():
    """330 trades against one a day: a storm of ticks on the left, one clean accent tick on the right."""
    r = random.Random(3); out = []
    for _ in range(330):
        x, y = r.uniform(26, 330), r.uniform(70, 470); out.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + r.uniform(6, 14):.1f}" y2="{y + r.uniform(-14, 14):.1f}" stroke="{MID if r.random() < .7 else DIM}" stroke-width="2.5"/>')
    return "".join(out) + (f'<line x1="372" y1="60" x2="372" y2="490" stroke="{DIM}" stroke-width="3" stroke-dasharray="6 8"/>'
                           f'<path d="M410,300 l22,-70 22,70 z" fill="none" stroke="{ACC}" stroke-width="6" stroke-linejoin="round"/><line x1="432" y1="300" x2="432" y2="430" stroke="{ACC}" stroke-width="6"/>'
                           f'<text x="26" y="500" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="22">330+</text><text x="412" y="470" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="22" font-weight="700">1/day</text>')


def m_funding():
    c, xs = candles(11, n=10, base=300, amp=60, trend=0.5)
    bars = "".join(f'<rect x="{40 + i * 43 + 6}" y="{470 - h}" width="28" height="{h}" fill="{ACC if i > 6 else "#2a2a2a"}" stroke="{ACC if i > 6 else DIM}" stroke-width="2.5"/>' for i, h in enumerate((10, 14, 12, 20, 26, 30, 38, 56, 70, 84)))
    arrow = f'<path d="M420,120 C440,170 440,215 420,250 M406,232 L420,254 L438,236" fill="none" stroke="{ACC}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
    return c.replace('y1=', 'y1=') + bars + arrow + f'<text x="40" y="505" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="19">funding, longs pay</text>'


def m_journal():
    page = (f'<path d="M256,120 V420 M256,120 C200,98 120,98 70,118 V418 C120,398 200,398 256,420 M256,120 C312,98 392,98 442,118 V418 C392,398 312,398 256,420" fill="#202020" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>')
    lines = "".join(f'<path d="M92,{150 + i * 30} q70,-6 140,6 M280,{150 + i * 30} q70,6 140,-6" fill="none" stroke="{DIM}" stroke-width="3"/>' for i in range(8))
    pencil = f'<path d="M360,70 L440,150 L420,170 L340,90 Z M340,90 L330,112 L352,100" fill="none" stroke="{ACC}" stroke-width="5" stroke-linejoin="round"/>'
    c, _ = candles(5, n=6, x0=288, x1=420, base=250, amp=36, trend=-0.4)
    return page + lines + pencil + f'<text x="94" y="188" fill="{INK}" font-family="IBM Plex Mono, monospace" font-size="19">chapter 16</text><text x="94" y="228" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="16">they profit.</text><text x="94" y="256" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="16">we write it down.</text>'


def m_wallets():
    out = []; k = 0; r = random.Random(8); human = set(r.sample(range(931), 12))
    for j in range(19):
        for i in range(49):
            x, y = 30 + i * 9.5, 120 + j * 13; h = k in human
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4.2 if h else 2.6}" fill="{ACC if h else MID}" opacity="{1 if h else .55}"/>'); k += 1
    return "".join(out) + f'<text x="30" y="92" fill="{INK}" font-family="IBM Plex Mono, monospace" font-size="22" font-weight="700">931 wallets</text><text x="30" y="406" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="22" font-weight="700">12 human</text><text x="30" y="436" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="17">the rest never sleep</text>'


def m_fan():
    r = random.Random(21); out = []
    for s in range(24):
        y, pts = 330, []
        for i in range(30): y += r.gauss(-0.4, 12); pts.append((34 + i * 15.2, y))
        out.append('<path d="M' + " L".join(f"{x:.1f},{yy:.1f}" for x, yy in pts) + f'" fill="none" stroke="{DIM}" stroke-width="2.5" opacity=".85"/>')
    acc = [(34 + i * 15.2, 330 - i * 4.4 + (r.gauss(0, 9))) for i in range(30)]
    out.append('<path d="M' + " L".join(f"{x:.1f},{yy:.1f}" for x, yy in acc) + f'" fill="none" stroke="{ACC}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(out) + f'<text x="30" y="480" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="19">24 coin flips and my "edge"</text>'


def m_nfa():
    c, _ = candles(2, n=8, base=270, amp=70, trend=0.1)
    band = (f'<rect x="150" y="60" width="212" height="64" rx="6" transform="rotate(-6 256 92)" fill="#101010" stroke="{ACC}" stroke-width="5"/>'
            f'<text x="256" y="104" text-anchor="middle" transform="rotate(-6 256 92)" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="34" font-weight="700">N F A</text>')
    return c + band + f'<text x="30" y="500" fill="{MID}" font-family="IBM Plex Mono, monospace" font-size="19">probably not even advice</text>'


def m_bag():
    cl = [330, 300, 262, 236, 196, 160, 200, 262, 330, 392, 430]      # up to the top, down through the floor
    out, step = [], 42
    for i in range(len(cl) - 1):
        o, c = cl[i], cl[i + 1]; x = 44 + i * step; up = c < o; col = INK if up else MID
        out.append(f'<line x1="{x}" y1="{min(o, c) - 14}" x2="{x}" y2="{max(o, c) + 14}" stroke="{MID}" stroke-width="3"/><rect x="{x - 13}" y="{min(o, c)}" width="26" height="{abs(c - o)}" fill="{INK if up else DARK}" stroke="{col}" stroke-width="3.5"/>')
    mark = (f'<path d="M168,120 l-14,-26 h28 z" fill="{ACC}"/><text x="196" y="116" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="21" font-weight="700">BUY</text>'
            f'<path d="M386,452 l-14,26 h28 z" fill="none" stroke="{ACC}" stroke-width="4"/><text x="300" y="506" fill="{ACC}" font-family="IBM Plex Mono, monospace" font-size="21" font-weight="700">SELL</text>')
    return "".join(out) + mark


MEMES = [
    ("whale", ["I copy whales", "three hours late.", "Now I'm the *plankton*."], m_whale),
    ("liquidation", ["10x leverage:", "a 10% dip is", "a 100% *funeral*."], m_liq),
    ("bots", ["Top of the leaderboard", "is a *bot*. So is #2.", "So is my hope."], m_bot),
    ("330-vs-1", ["330 trades to lose it.", "One a day loses it", "with *dignity*."], lambda s: m_ticks()),
    ("funding", ["Everyone pays to be long.", "So I fade them.", "Alone. Scared. *Small size*."], lambda s: m_funding()),
    ("journal", ["They profit.", "We *journal*.", "Both are a record."], lambda s: m_journal()),
    ("wallets", ["12 of 931 wallets", "are *human*. I checked.", "The rest never sleep."], lambda s: m_wallets()),
    ("reality-check", ["Backtest: +58%.", "Reality check: p = 0.37.", "Translation: *lol*."], lambda s: m_fan()),
    ("nfa", ["Not financial advice.", "Not a financial plan.", "Not even *great* vibes."], lambda s: m_nfa()),
    ("bag", ["Bought the top,", "sold the bottom,", "kept the *screenshot*."], lambda s: m_bag()),
]

FILTER = f'''<defs>
<filter id="cr" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="3.2"/></filter>
<filter id="gr" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="9"/><feColorMatrix type="matrix" values="0.33 0.33 0.33 0 0  0.33 0.33 0.33 0 0  0.33 0.33 0.33 0 0  0 0 0 0.55 0"/></filter>
<radialGradient id="mo" cx="42%" cy="30%" r="85%"><stop offset="0" stop-color="#4a4a4a"/><stop offset="0.55" stop-color="#1c1c1c"/><stop offset="1" stop-color="#050505"/></radialGradient>
<linearGradient id="fog" x1="0" y1="0" x2="0" y2="1"><stop offset="0.55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="0.65"/></linearGradient>
<clipPath id="lp"><rect x="0" y="0" width="{SPLIT}" height="{H}"/></clipPath></defs>'''


def card(slug, lines, motif, idx):
    # text fit: the longest line must fit 430px, size capped at 54
    tx0, maxw = SPLIT + 44, W - SPLIT - 44 - 36
    clean = [l.replace("*", "") for l in lines]
    size = min(54, min(maxw / run_width(BOLD, l, 1) for l in clean))
    lh = size * 1.22; y0 = 215 - (len(lines) - 1) * lh / 2 + size * 0.35
    parts = []
    for i, l in enumerate(lines):
        y = y0 + i * lh; x = tx0
        for j, seg in enumerate(l.split("*")):
            if not seg: continue
            d, nx = text_path(BOLD, seg, x, y, size)
            hot = j % 2 == 1
            parts.append(f'<path d="{d}" fill="{ACC if hot else INK}"/>')
            if hot: parts.append(f'<g filter="url(#cr)">{crayon_line(x, y + 9, nx, y + 9, idx * 7 + i)}</g>')
            x = nx
    att, ax = text_path(SEMI, "- Prafull Joshi", tx0, 452, 26)
    hd, _ = text_path(SEMI, "@PrafullJ0shi", tx0, 484, 21)
    title = "Meme card: " + " ".join(clean)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{title.replace('"', "'")}"><title>{title}</title>
{FILTER}
<rect width="{W}" height="{H}" fill="#0A0A0A"/>
<g clip-path="url(#lp)"><rect width="{SPLIT}" height="{H}" fill="url(#mo)"/><g filter="url(#cr)">{motif(idx)}</g><rect width="{SPLIT}" height="{H}" fill="url(#fog)"/><rect width="{SPLIT}" height="{H}" filter="url(#gr)" opacity=".5"/></g>
<rect x="{SPLIT}" y="0" width="3" height="{H}" fill="#0A0A0A"/>
{"".join(parts)}
<path d="{att}" fill="{MID}"/><path d="{hd}" fill="{DIM}"/>
</svg>'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.svg"): f.unlink()
    idx = []
    for i, (slug, lines, motif) in enumerate(MEMES, 1):
        name = f"{i:02d}-{slug}"; (OUT / f"{name}.svg").write_text(card(slug, lines, motif, i))
        idx.append({"id": name, "png": f"memes/{name}.png", "svg": f"memes/{name}.svg", "alt": " ".join(l.replace('*', '') for l in lines) + " - Prafull Joshi @PrafullJ0shi"})
    import json; (OUT / "index.json").write_text(json.dumps(idx, indent=1))
    print("wrote", len(idx), "cards")


if __name__ == "__main__":
    main()
