"""Render short phrases as Ductus handwriting and turn them into crayon SVGs.

Needs the ductus package (github.com/PrafullJ0shi/ductus) installed with its models.
Uses only ductus's public default hand (preset + seed); no personal style profile.
Only the finished SVG files are committed (site/hand/*.svg). Nothing else leaves this box.

    python scripts/hand_render.py            # all phrases in scripts/phrases.json
    python scripts/hand_render.py --only live
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "hand"
CRAYON = {  # waxy crayon box colours
    "red": "#A3123A",
    "blue": "#A3123A",
    "green": "#1B1A18",
    "yellow": "#EADFC8",
    "ink": "#1B1A18",
}

# One feTurbulence-based wax filter. Displacement roughens the edge, the second
# turbulence punches paper-grain speckle out of the fill. No blur, no glow.
FILTER = """<filter id="wax" x="-12%" y="-25%" width="124%" height="150%" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.045" numOctaves="2" seed="{seed}" result="warp"/>
<feDisplacementMap in="SourceGraphic" in2="warp" scale="7" xChannelSelector="R" yChannelSelector="G" result="rough"/>
<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="{seed2}" result="grain"/>
<feColorMatrix in="grain" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.4 2.05" result="speck"/>
<feComposite in="rough" in2="speck" operator="in"/>
</filter>"""


def ink_bbox(png_path: Path) -> tuple[int, int, int, int]:
    import cv2
    img = cv2.imread(str(png_path), cv2.IMREAD_GRAYSCALE)
    ys, xs = np.where(img < 200)
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def paths_from_svg(svg_text: str) -> str:
    keep = re.findall(r"<(?:path|polyline|line|circle|ellipse)\b[^>]*/>", svg_text)
    return "\n".join(keep)


def crayon_svg(body: str, bbox: tuple[int, int, int, int], colour: str, seed: int, title: str,
               stroke: float = 6.0) -> str:
    x0, y0, x1, y1 = bbox
    pad = 30
    extra = int(0.07 * (x1 - x0))   # the traced SVG runs a little wider than its PNG
    vb = (x0 - pad, y0 - pad, (x1 - x0) + 2 * pad + extra, (y1 - y0) + 2 * pad)
    uid = f"h{seed}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb[0]} {vb[1]} {vb[2]} {vb[3]}" '
        f'role="img" aria-labelledby="{uid}-t"><title id="{uid}-t">{title}</title>\n'
        f"<defs>{FILTER.format(seed=seed % 97 + 1, seed2=seed % 53 + 3).replace('id=\"wax\"', f'id=\"{uid}\"')}</defs>\n"
        f'<g filter="url(#{uid})" fill="{colour}" stroke="{colour}" stroke-width="{stroke}" '
        f'stroke-linejoin="round" stroke-linecap="round">\n{body}\n</g></svg>\n'
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--phrases", default=str(ROOT / "scripts" / "phrases.json"))
    args = ap.parse_args()
    import cv2
    from ductus.page import Options, Writer
    from ductus.render import save_svg

    phrases = json.loads(Path(args.phrases).read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = Path("/tmp/hand_render")
    tmp.mkdir(exist_ok=True)
    writer = Writer()
    for i, p in enumerate(phrases):
        key = p["id"]
        if args.only and args.only != key:
            continue
        r = writer.write(p["text"], Options(look="neat", seed=p.get("seed", 2), bank=True,
                                            log=lambda *a: None, style=p.get("style", "loose")))
        png = tmp / f"{key}.png"
        svg = tmp / f"{key}.svg"
        cv2.imwrite(str(png), r.pages[0][..., ::-1])
        save_svg(r.layouts[0], r.words, str(svg), r.look.ink, r.stats["pen_px"], animate=False)
        body = paths_from_svg(svg.read_text())
        bbox = ink_bbox(png)
        for cname in p["colours"]:
            out = crayon_svg(body, bbox, CRAYON[cname], seed=100 + i, title=p["text"],
                             stroke=p.get("stroke", 6.0))
            (OUT / f"{key}-{cname}.svg").write_text(out)
        print(key, p["text"], r.stats.get("still_failing"), flush=True)


if __name__ == "__main__":
    main()
