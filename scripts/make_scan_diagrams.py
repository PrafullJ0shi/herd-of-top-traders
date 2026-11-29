"""Generate docs/fastscan-stages.svg and docs/social-finder-flow.svg (editorial schematics, repo palette, 4px grid, straight connectors, no labels on arrows).
Run: python3 scripts/make_scan_diagrams.py"""
from pathlib import Path
from xml.sax.saxutils import escape as e
ROOT = Path(__file__).resolve().parents[1]
PAPER, INK, MUTED, ACC, RULE = "#F6F2E9", "#23201B", "#7A7468", "#2B4FB8", "#B9AF98"
SANS = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"; MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"; SERIF = "Georgia, 'Times New Roman', serif"


def box(x, y, w, h, tag, name, sub, focal=False):
    s = ACC if focal else INK
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}" stroke="{s}" stroke-width="{1.5 if focal else 1}"/>'
    out += f'<text x="{x + 12}" y="{y + 20}" font-family="{MONO}" font-size="10" letter-spacing="0.08em" fill="{s if focal else MUTED}">{e(tag)}</text>'
    out += f'<text x="{x + 12}" y="{y + 40}" font-family="{SANS}" font-size="13" font-weight="600" fill="{INK}">{e(name)}</text>'
    for i, line in enumerate(sub):
        out += f'<text x="{x + 12}" y="{y + 58 + 16 * i}" font-family="{MONO}" font-size="10" fill="{MUTED}">{e(line)}</text>'
    return out


def arrow(x1, x2, y, focal=False):
    c = ACC if focal else MUTED
    return f'<line x1="{x1}" y1="{y}" x2="{x2 - 6}" y2="{y}" stroke="{c}" stroke-width="1.25"/><path d="M{x2 - 7} {y - 4} L{x2} {y} L{x2 - 7} {y + 4} Z" fill="{c}"/>'


def svg(w, h, sid, title, desc, kicker, head, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="{sid}-title {sid}-desc">'
            f'<title id="{sid}-title">{e(title)}</title><desc id="{sid}-desc">{e(desc)}</desc><rect width="{w}" height="{h}" fill="{PAPER}"/>'
            f'<text x="32" y="32" font-family="{SANS}" font-size="11" font-weight="600" letter-spacing="0.08em" fill="{MUTED}">{e(kicker)}</text>'
            f'<text x="32" y="60" font-family="{SERIF}" font-size="22" fill="{INK}">{e(head)}</text>{body}</svg>\n')


# 1. fastscan stages
bw, bh, gap, x0, y = 140, 80, 28, 32, 104
steps = [("INGEST", "Union of sources", ["SQLite table,", "one row per wallet"], False), ("STAGE A", "Account value", ["clearinghouseState,", "weight 2, >= $2,000"], False),
         ("STAGE B", "Profit filter", ["portfolio, weight 20,", "month PnL > 0"], False), ("STAGE C", "Human checks", ["fills, weight 20+,", "app/quality.py"], True),
         ("VERDICT", "Real trader", ["human, profitable,", "ROI and source"], True), ("MERGE", "Census", ["dedupe, rank by", "month ROI %"], False)]
body = ""
for i, (t, n, s, f) in enumerate(steps):
    x = x0 + i * (bw + gap); body += box(x, y, bw, bh, t, n, s, f if i in (3,) else False)
    if i < len(steps) - 1:
        body += arrow(x + bw, x + bw + gap, y + bh // 2, i == 3)
W = x0 * 2 + 6 * bw + 5 * gap
body += f'<text x="32" y="228" font-family="{SANS}" font-size="12" fill="{MUTED}">Each stage costs more per wallet than the one before it. Only survivors move right, so the expensive fills call is spent on a small fraction of the universe.</text>'
body += f'<text x="32" y="248" font-family="{SANS}" font-size="12" fill="{MUTED}">Checkpoints are written after every batch of 200 wallets (stage A, B) or 50 (stage C); a restart resumes at the first unfinished wallet.</text>'
(ROOT / "docs/fastscan-stages.svg").write_text(svg(W, 280, "fastscan", "Fastscan staged funnel", "Wallets enter from an ingest table, pass an account value screen, a month profit filter and the human checks, and the survivors are ranked in the census.", "FASTSCAN", "Cheap screens first, expensive checks last", body))

# 2. social finder
sx, sw, sh = 32, 216, 44; ys = [92, 148, 204, 260]
srcs = [("Leaderboard display names", "owner-chosen public names"), ("Telegram channel previews", "t.me/s/<channel>, paged"), ("GitHub repository files", "md, json, csv, py"), ("X posts via the X plugin", "saved read-only results")]
body = ""
for yy, (n, sub) in zip(ys, srcs):
    body += f'<rect x="{sx}" y="{yy}" width="{sw}" height="{sh}" rx="6" fill="{PAPER}" stroke="{INK}"/><text x="{sx + 12}" y="{yy + 19}" font-family="{SANS}" font-size="12" font-weight="600" fill="{INK}">{e(n)}</text><text x="{sx + 12}" y="{yy + 34}" font-family="{MONO}" font-size="10" fill="{MUTED}">{e(sub)}</text>'
    body += arrow(sx + sw, 312, yy + sh // 2)
ex_y, ex_h = 92, 212
body += box(312, ex_y, 176, ex_h, "EXTRACT", "Full 0x addresses", ["40 hex characters only;", "shortened 0x12ab...cd34", "forms are discarded.", "", "Keeps platform, public", "handle and source URL."], False)
cy = ex_y + ex_h // 2
body += arrow(488, 552, cy)
body += box(552, cy - 40, 152, 80, "OUTPUT", "social.json", ["address, platform,", "handle, url"], False)
body += arrow(704, 768, cy)
body += box(768, cy - 40, 152, 80, "FASTSCAN", "Same screens", ["A, B, C: no check", "is loosened"], True)
W = 952
body += f'<text x="32" y="336" font-family="{SANS}" font-size="12" fill="{MUTED}">Public data and public handles only. The tool reads; it never posts, follows, messages or contacts anyone.</text>'
(ROOT / "docs/social-finder-flow.svg").write_text(svg(W, 368, "social", "Social finder flow", "Four public sources feed an extractor that keeps full addresses with their public handle and source link, writes social.json, and hands them to the same fastscan screens.", "SOCIAL FINDER", "From public handles to screened wallets", body))
print("ok")
