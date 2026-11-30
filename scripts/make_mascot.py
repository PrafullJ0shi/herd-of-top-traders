"""Draw the cat-on-a-monitor mascot as inline SVG (site/img/mascot.svg, inlined into index.html by hand).
Fluffy outlines are polar shapes with small seeded bumps; animation lives in styles.css and js/mascot.js."""
import math
import random
from pathlib import Path

R = random.Random(7)


def fluff(cx, cy, rx, ry, n=46, amp=2.6, start=0.0, end=2 * math.pi, close=True, rot=0.0):
    pts = []
    for i in range(n + 1):
        t = start + (end - start) * i / n
        a = amp * (0.55 + 0.45 * R.random()) * (1 if i % 2 else -0.35)
        x, y = (rx + a) * math.cos(t), (ry + a) * math.sin(t)
        xr, yr = x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot)
        pts.append((cx + xr, cy + yr))
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(1, len(pts)):
        (x0, y0), (x1, y1) = pts[i - 1], pts[i]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        d += f" Q{x0:.1f},{y0:.1f} {mx:.1f},{my:.1f}"
    return d + (" Z" if close else "")


G1, G2, G3, G4 = "#7D7C86", "#6A6974", "#93929B", "#56555F"   # fur greys, light to dark
svg = f'''<svg class="cat" viewBox="0 0 220 262" role="img" aria-labelledby="cat-t cat-d">
<title id="cat-t">The herd cat</title><desc id="cat-d">A grey fluffy cat sits on a small monitor that shows today's HYPE and SOL calls. It follows your pointer.</desc>
<defs>
 <filter id="fuzz" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="1" seed="3" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="3.2"/></filter>
 <radialGradient id="bodyshade" cx=".45" cy=".35" r=".75"><stop offset="0" stop-color="{G3}"/><stop offset="1" stop-color="{G2}"/></radialGradient>
 <radialGradient id="headshade" cx=".45" cy=".4" r=".7"><stop offset="0" stop-color="{G3}"/><stop offset="1" stop-color="{G1}"/></radialGradient>
 <clipPath id="scr"><rect x="28" y="158" width="164" height="78" rx="3"/></clipPath>
</defs>
<g class="cat-tail-wrap"><path class="cat-tail" d="M150 128 C 176 132, 196 150, 197 178 C 198 196, 190 206, 182 214" fill="none" stroke="{G2}" stroke-width="15" stroke-linecap="round" filter="url(#fuzz)"/></g>
<g filter="url(#fuzz)">
 <path d="{fluff(112, 112, 46, 44, amp=3.2)}" fill="url(#bodyshade)"/>
 <path d="{fluff(112, 120, 24, 26, n=30, amp=2.4)}" fill="{G3}" opacity=".7"/>
</g>
<g class="cat-paws" filter="url(#fuzz)">
 <path d="{fluff(95, 152, 10, 8, n=20, amp=1.6)}" fill="{G1}"/>
 <path d="{fluff(128, 152, 10, 8, n=20, amp=1.6)}" fill="{G1}"/>
</g>
<g class="monitor">
 <rect x="20" y="150" width="180" height="94" rx="7" fill="#151418"/>
 <rect x="28" y="158" width="164" height="78" rx="3" fill="#0E0D10"/>
 <g clip-path="url(#scr)" class="cat-screen">
  <rect x="28" y="158" width="164" height="78" fill="#121116"/>
  <text x="36" y="172" class="cs-h">HERD NOW</text><circle class="cs-live" cx="182" cy="168.5" r="2.4"/>
  <text x="36" y="194" class="cs-coin">HYPE</text><text x="184" y="194" class="cs-v" id="cs-HYPE" text-anchor="end">…</text>
  <rect x="36" y="199" width="148" height="3" rx="1.5" class="cs-track"/><rect x="36" y="199" width="0" height="3" rx="1.5" class="cs-bar" id="csb-HYPE"/>
  <text x="36" y="219" class="cs-coin">SOL</text><text x="184" y="219" class="cs-v" id="cs-SOL" text-anchor="end">…</text>
  <rect x="36" y="224" width="148" height="3" rx="1.5" class="cs-track"/><rect x="36" y="224" width="0" height="3" rx="1.5" class="cs-bar" id="csb-SOL"/>
 </g>
 <path d="M96 244 h28 l6 12 h-40 z" fill="#151418"/><rect x="78" y="254" width="64" height="5" rx="2.5" fill="#1C1B20"/>
</g>
<g class="cat-paw-tips" filter="url(#fuzz)">
 <path d="{fluff(95, 152, 9, 5, n=18, amp=1.2, start=0, end=math.pi)}" fill="{G3}"/>
 <path d="{fluff(128, 152, 9, 5, n=18, amp=1.2, start=0, end=math.pi)}" fill="{G3}"/>
</g>
<g class="cat-head-wrap"><g class="cat-head" id="cat-head">
 <g class="cat-ear l"><path d="M80 52 L 78 16 L 104 36 Z" fill="{G2}" filter="url(#fuzz)"/><path d="M84 44 L 83 25 L 98 37 Z" fill="#B49AA0"/></g>
 <g class="cat-ear r"><path d="M144 52 L 148 16 L 121 36 Z" fill="{G2}" filter="url(#fuzz)"/><path d="M140 44 L 143 25 L 127 37 Z" fill="#B49AA0"/></g>
 <path d="{fluff(112, 58, 36, 31, n=52, amp=3.4)}" fill="url(#headshade)" filter="url(#fuzz)"/>
 <path d="{fluff(112, 74, 21, 12, n=26, amp=1.8)}" fill="{G3}" filter="url(#fuzz)"/>
 <g class="cat-eyes">
  <g class="cat-eye"><ellipse cx="99" cy="58" rx="7.4" ry="6.6" fill="#C8B36A"/><g class="cat-pupil"><ellipse cx="99" cy="58" rx="3.3" ry="5.4" fill="#141316"/><circle cx="100.6" cy="55.6" r="1.4" fill="#fff" opacity=".9"/></g></g>
  <g class="cat-eye"><ellipse cx="125" cy="58" rx="7.4" ry="6.6" fill="#C8B36A"/><g class="cat-pupil"><ellipse cx="125" cy="58" rx="3.3" ry="5.4" fill="#141316"/><circle cx="126.6" cy="55.6" r="1.4" fill="#fff" opacity=".9"/></g></g>
  <g class="cat-lids"><rect x="90" y="50" width="18" height="16" fill="{G1}"/><rect x="116" y="50" width="18" height="16" fill="{G1}"/></g>
 </g>
 <path d="M108.5 70 h7 l-3.5 4 z" fill="#B48A92"/>
 <path d="M112 74 q -3 4 -7 3 M112 74 q 3 4 7 3" fill="none" stroke="#4A4950" stroke-width="1.2" stroke-linecap="round"/>
 <g stroke="#D9D7DE" stroke-width=".7" opacity=".7" stroke-linecap="round"><path d="M96 73 L 72 69 M96 76 L 73 77 M128 73 L 152 69 M128 76 L 151 77"/></g>
</g></g>
</svg>'''
out = Path(__file__).resolve().parents[1] / "site" / "img" / "mascot.svg"
out.write_text(svg)
print(len(svg), "bytes ->", out)
