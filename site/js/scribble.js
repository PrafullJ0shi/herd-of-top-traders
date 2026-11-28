/* Crayon furniture drawn in code: filters, underline, circle, highlighter, ticks.
   Everything is seeded, so the marks are identical on every load. */
export const C = { ink: "#23201B", green: "#26743B", red: "#C8321E", blue: "#2B4FB8", yellow: "#E3A900", hair: "#B9AF98", muted: "#56503F" };

export function rng(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
let uid = 0;
export function nextId(p) { uid += 1; return `${p}${uid}`; }

/* a crayon filter whose region covers an svg of w x h user units */
export function crayonFilter(id, w, h, { warp = 2.6, grain = 0.85, seed = 3 } = {}) {
  return `<filter id="${id}" filterUnits="userSpaceOnUse" x="-12" y="-12" width="${w + 24}" height="${h + 24}" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.07" numOctaves="2" seed="${seed}" result="w"/>
<feDisplacementMap in="SourceGraphic" in2="w" scale="${warp}" xChannelSelector="R" yChannelSelector="G" result="d"/>
<feTurbulence type="fractalNoise" baseFrequency="${grain}" numOctaves="2" seed="${seed + 5}" result="g"/>
<feColorMatrix in="g" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.3 2.0" result="s"/>
<feComposite in="d" in2="s" operator="in"/></filter>`;
}

const f1 = (n) => Math.round(n * 10) / 10;

/* wobbly polyline through points, as a smooth path */
function smooth(pts) {
  let d = `M${f1(pts[0][0])},${f1(pts[0][1])}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2, my = (pts[i][1] + pts[i + 1][1]) / 2;
    d += ` Q${f1(pts[i][0])},${f1(pts[i][1])} ${f1(mx)},${f1(my)}`;
  }
  const l = pts[pts.length - 1];
  return d + ` L${f1(l[0])},${f1(l[1])}`;
}

/* hand-drawn double underline, as an svg string sized w x h */
export function underline(w, h, color, seed = 1) {
  const r = rng(seed), id = nextId("u");
  const wob = (y0) => { const pts = []; const n = Math.max(4, Math.round(w / 40)); for (let i = 0; i <= n; i++) pts.push([4 + (w - 8) * i / n + (r() - .5) * 4, y0 + (r() - .5) * h * 0.28]); return smooth(pts); };
  return `<svg class="ul" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { seed: seed % 40 + 1 })}</defs>
<g filter="url(#${id})" fill="none" stroke="${color}" stroke-width="3.2" stroke-linecap="round" vector-effect="non-scaling-stroke"><path d="${wob(h * 0.32)}" vector-effect="non-scaling-stroke"/><path d="${wob(h * 0.72)}" vector-effect="non-scaling-stroke"/></g></svg>`;
}

/* loose circle that overshoots its start, around an w x h box */
export function circle(w, h, color, seed = 2) {
  const r = rng(seed), id = nextId("c");
  const cx = w / 2, cy = h / 2, rx = w / 2 - 4, ry = h / 2 - 4, pts = [];
  const a0 = -2.4 + r() * .5, turns = 1.12;
  for (let i = 0; i <= 28; i++) {
    const a = a0 + (i / 28) * turns * Math.PI * 2, k = 1 + (i / 28) * 0.05 + (r() - .5) * 0.05;
    pts.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]);
  }
  return `<svg class="hl" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { seed: seed % 40 + 1 })}</defs>
<path d="${smooth(pts)}" filter="url(#${id})" fill="none" stroke="${color}" stroke-width="3.4" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>`;
}

/* rough yellow highlighter block, drawn as a slightly uneven polygon */
export function highlighter(w, h, seed = 5) {
  const r = rng(seed), id = nextId("y");
  const j = () => (r() - .5) * 5;
  const p = [[3 + j(), 4 + j()], [w * .5 + j(), 2 + j()], [w - 3 + j(), 5 + j()], [w - 2 + j(), h - 4 + j()], [w * .5 + j(), h - 2 + j()], [3 + j(), h - 5 + j()]];
  return `<svg class="hl" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { warp: 3.5, grain: 0.9, seed: seed % 40 + 1 })}</defs>
<polygon points="${p.map((q) => q.map(f1).join(",")).join(" ")}" fill="${C.yellow}" filter="url(#${id})" opacity="0.9"/></svg>`;
}

export function hand(id, colour, alt, cls = "") {
  return `<img class="hand ${cls}" src="hand/${id}-${colour}.svg" alt="${alt.replace(/"/g, "&quot;")}">`;
}
