"""Tiny editorial-SVG helpers: warm paper, ink, one blue accent, hairline rules, no glow, no shadow, right-angle connectors."""
from html import escape
PAPER, INK, MUTED, RULE, ACCENT, ACCENT_T = "#F6F2E9", "#23201B", "#7A7468", "#D9D2C3", "#2B4FB8", "#E4E9F6"
SANS = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"


class Svg:
    def __init__(self, w, h, slug, title, desc):
        self.w, self.h, self.slug = w, h, slug
        self.b = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="{slug}-title {slug}-desc">',
                  f'<title id="{slug}-title">{escape(title)}</title><desc id="{slug}-desc">{escape(desc)}</desc>',
                  f'<rect width="{w}" height="{h}" fill="{PAPER}"/>']

    def text(self, x, y, s, size=13, fill=INK, anchor="start", weight=400, family=SANS, italic=False):
        st = ' font-style="italic"' if italic else ""
        self.b.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{escape(str(s))}</text>')

    def rect(self, x, y, w, h, fill="none", stroke=None, sw=1, rx=0):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.b.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w,0):.1f}" height="{max(h,0):.1f}" rx="{rx}" fill="{fill}"{s}/>')

    def line(self, x1, y1, x2, y2, stroke=RULE, sw=1, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.b.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def path(self, d, stroke=INK, sw=1.5, fill="none", dash=None):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.b.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"{da}/>')

    def circle(self, x, y, r, fill=INK, stroke=None):
        s = f' stroke="{stroke}" stroke-width="1"' if stroke else ""
        self.b.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"{s}/>')

    def title(self, eyebrow, head, w=None):
        self.text(32, 34, eyebrow.upper(), 11, MUTED, weight=600)
        self.text(32, 62, head, 22, INK, family=SERIF)

    def foot(self, s):
        self.text(32, self.h - 14, s, 11, MUTED)

    def save(self, path):
        open(path, "w").write("\n".join(self.b + ["</svg>"]))


def orth(svg, pts, accent=False, r=8, arrow=True):
    """Right-angle connector through pts with rounded corners; arrowhead at the end."""
    col = ACCENT if accent else MUTED
    d = f"M{pts[0][0]},{pts[0][1]}"
    for i in range(1, len(pts) - 1):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
        import math
        l1 = math.hypot(x1 - x0, y1 - y0); l2 = math.hypot(x2 - x1, y2 - y1); rr = min(r, l1 / 2, l2 / 2)
        ax, ay = x1 - (x1 - x0) / l1 * rr, y1 - (y1 - y0) / l1 * rr
        bx, by = x1 + (x2 - x1) / l2 * rr, y1 + (y2 - y1) / l2 * rr
        d += f" L{ax:.1f},{ay:.1f} Q{x1},{y1} {bx:.1f},{by:.1f}"
    d += f" L{pts[-1][0]},{pts[-1][1]}"
    svg.path(d, col, 1.5)
    if arrow:
        (xa, ya), (xb, yb) = pts[-2], pts[-1]
        if abs(xb - xa) > abs(yb - ya):
            s = 1 if xb > xa else -1
            svg.path(f"M{xb-7*s},{yb-4} L{xb},{yb} L{xb-7*s},{yb+4}", col, 1.5)
        else:
            s = 1 if yb > ya else -1
            svg.path(f"M{xb-4},{yb-7*s} L{xb},{yb} L{xb+4},{yb-7*s}", col, 1.5)


def node(svg, x, y, w, h, name, sub=None, focal=False):
    svg.rect(x, y, w, h, ACCENT_T if focal else "#FFFFFF", ACCENT if focal else INK, 1.4 if focal else 1, 6)
    svg.text(x + w / 2, y + (h / 2 - (2 if sub else -5)), name, 13, INK, "middle", 600)
    if sub: svg.text(x + w / 2, y + h / 2 + 15, sub, 11, MUTED, "middle", family=MONO)


def fmt_usd(v):
    return f"${v:,.2f}" if v < 10 else f"${v:,.0f}"
