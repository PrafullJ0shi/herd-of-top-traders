/* Inline SVG charts in crayon. Axes and gridlines are clean hairlines; data marks are crayon. */
import { C, crayonFilter, nextId, rng } from "./scribble.js";

const FONT = `font-family="IBM Plex Sans, system-ui, sans-serif"`;
const f1 = (n) => Math.round(n * 10) / 10;
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");

function svgOpen(w, h, title, desc, id) {
  return `<svg viewBox="0 0 ${w} ${h}" role="img" aria-labelledby="${id}-t ${id}-d"><title id="${id}-t">${esc(title)}</title><desc id="${id}-d">${esc(desc)}</desc>`;
}

/* 0..1 scale with thresholds, the P(long) pointer and its interval */
export function pointer({ p, lo, hi, w = 520, title }) {
  const h = 76, id = nextId("pt"), x0 = 12, x1 = w - 12, X = (v) => x0 + (x1 - x0) * v;
  let s = svgOpen(w, h, title, `Weighted P(long) ${p == null ? "unavailable" : p.toFixed(2)} on a 0 to 1 scale with thresholds at 0.40 and 0.60.`, id);
  s += `<defs>${crayonFilter(id, w, h, { seed: 7 })}</defs>`;
  s += `<line x1="${x0}" x2="${x1}" y1="44" y2="44" stroke="${C.ink}" stroke-width="1"/>`;
  for (const [v, lab] of [[0, "0"], [0.4, "0.40"], [0.5, "0.50"], [0.6, "0.60"], [1, "1"]]) {
    s += `<line x1="${X(v)}" x2="${X(v)}" y1="40" y2="${v === 0.4 || v === 0.6 ? 52 : 48}" stroke="${C.ink}" stroke-width="1"/>`;
    s += `<text x="${X(v)}" y="68" text-anchor="middle" font-size="12" fill="${C.muted}" ${FONT}>${lab}</text>`;
  }
  s += `<text x="${X(0.2)}" y="34" text-anchor="middle" font-size="12" fill="${C.red}" ${FONT}>short zone</text>`;
  s += `<text x="${X(0.8)}" y="34" text-anchor="middle" font-size="12" fill="${C.green}" ${FONT}>long zone</text>`;
  if (p != null) {
    s += `<g filter="url(#${id})">`;
    if (lo != null && hi != null) s += `<line x1="${X(lo)}" x2="${X(hi)}" y1="44" y2="44" stroke="${C.blue}" stroke-width="6" stroke-linecap="round" opacity="0.45"/>`;
    s += `<path d="M${X(p)},40 L${X(p) - 8},20 L${X(p) + 8},20 Z" fill="${C.blue}" stroke="${C.blue}" stroke-width="2" stroke-linejoin="round"/>`;
    s += `<line x1="${X(p)}" x2="${X(p)}" y1="22" y2="52" stroke="${C.blue}" stroke-width="3" stroke-linecap="round"/></g>`;
  }
  return s + "</svg>";
}

/* the herd comb: one crayon tick per weighted wallet, long up, short down, tick length = weight */
export function comb({ positions, w = 520, h = 190, title }) {
  const id = nextId("cb"), mid = h / 2, top = positions.slice(0, 120);
  const wmax = Math.max(1e-9, ...top.map((r) => r.w));
  const n = Math.max(top.length, 1), pad = 12, step = Math.min(14, (w - 2 * pad) / n);
  const nl = positions.filter((r) => r.side === "L").length, ns = positions.length - nl;
  let s = svgOpen(w, h, title, `${positions.length} weighted wallets: ${nl} long ticks above the line, ${ns} short ticks below, tick length is weight.`, id);
  s += `<defs>${crayonFilter(id, w, h, { seed: 11 })}</defs>`;
  s += `<line x1="${pad}" x2="${w - pad}" y1="${mid}" y2="${mid}" stroke="${C.ink}" stroke-width="1"/>`;
  s += `<text x="${pad}" y="14" font-size="12" fill="${C.green}" ${FONT}>long</text><text x="${pad}" y="${h - 4}" font-size="12" fill="${C.red}" ${FONT}>short</text>`;
  s += `<text x="${w - pad}" y="14" text-anchor="end" font-size="12" fill="${C.muted}" ${FONT}>heaviest wallet on the left</text>`;
  if (!top.length) return s + `<text x="${w / 2}" y="${mid - 8}" text-anchor="middle" font-size="14" fill="${C.muted}" ${FONT}>no top wallet holds this right now</text></svg>`;
  const r = rng(5);
  s += `<g filter="url(#${id})" stroke-linecap="round" stroke-width="${Math.max(3, step * 0.5)}">`;
  top.forEach((p, i) => {
    const len = 6 + (mid - 26) * Math.sqrt(p.w / wmax), x = pad + 6 + i * step + (r() - .5);
    const y2 = p.side === "L" ? mid - len : mid + len;
    s += `<line x1="${f1(x)}" x2="${f1(x + (r() - .5) * 2)}" y1="${mid}" y2="${f1(y2)}" stroke="${p.side === "L" ? C.green : C.red}"/>`;
  });
  return s + "</g></svg>";
}

/* generic multi-series line chart. series: [{pts:[[t,v]...], color, label, dash}] */
export function lineChart({ series, w = 520, h = 220, title, desc, logy = false, ymin, ymax, yfmt = (v) => v, xfmt = (t) => t, hlines = [], labels = true, xticks = 4, shade }) {
  const id = nextId("lc"), m = { l: 52, r: 76, t: 12, b: 24 };
  const all = series.flatMap((s) => s.pts);
  const xs = all.map((p) => p[0]), vs = all.map((p) => p[1]).filter((v) => v != null);
  const xa = Math.min(...xs), xb = Math.max(...xs);
  let ya = ymin ?? Math.min(...vs), yb = ymax ?? Math.max(...vs);
  if (logy) { ya = Math.max(ya, 1e-3); }
  if (ya === yb) { ya -= 1; yb += 1; }
  const T = (v) => (logy ? Math.log(v) : v);
  const X = (t) => m.l + ((t - xa) / (xb - xa || 1)) * (w - m.l - m.r);
  const Y = (v) => h - m.b - ((T(Math.min(Math.max(v, ya), yb)) - T(ya)) / (T(yb) - T(ya) || 1)) * (h - m.t - m.b);
  let s = svgOpen(w, h, title, desc, id) + `<defs>${crayonFilter(id, w, h, { seed: 21 })}</defs>`;
  const ticks = logy ? [ya, 1, yb].filter((v, i, a) => a.indexOf(v) === i) : [ya, (ya + yb) / 2, yb];
  for (const v of ticks) {
    s += `<line x1="${m.l}" x2="${w - m.r}" y1="${f1(Y(v))}" y2="${f1(Y(v))}" stroke="${C.hair}" stroke-width="1"/>`;
    s += `<text x="${m.l - 6}" y="${f1(Y(v)) + 4}" text-anchor="end" font-size="12" fill="${C.muted}" ${FONT}>${yfmt(v)}</text>`;
  }
  for (const hl of hlines) {
    s += `<line x1="${m.l}" x2="${w - m.r}" y1="${f1(Y(hl.v))}" y2="${f1(Y(hl.v))}" stroke="${hl.color || C.ink}" stroke-width="1" stroke-dasharray="4 3"/>`;
    s += `<text x="${w - m.r + 6}" y="${f1(Y(hl.v)) + 4}" font-size="12" fill="${hl.color || C.muted}" ${FONT}>${esc(hl.label)}</text>`;
  }
  if (shade) s += `<rect x="${f1(X(shade.from))}" y="${m.t}" width="${f1(X(shade.to) - X(shade.from))}" height="${h - m.t - m.b}" fill="${C.paper2 || "#EDE6D6"}" opacity="0.7"/><text x="${f1((X(shade.from) + X(shade.to)) / 2)}" y="${m.t + 12}" text-anchor="middle" font-size="12" fill="${C.muted}" ${FONT}>${esc(shade.label)}</text>`;
  s += `<line x1="${m.l}" x2="${w - m.r}" y1="${h - m.b}" y2="${h - m.b}" stroke="${C.ink}" stroke-width="1"/>`;
  for (let i = 0; i < xticks; i++) {
    const t = xa + ((xb - xa) * i) / (xticks - 1);
    s += `<text x="${f1(X(t))}" y="${h - 6}" text-anchor="${i === 0 ? "start" : i === xticks - 1 ? "end" : "middle"}" font-size="12" fill="${C.muted}" ${FONT}>${xfmt(t)}</text>`;
  }
  s += `<g filter="url(#${id})" fill="none" stroke-linecap="round" stroke-linejoin="round">`;
  for (const se of series) {
    const pts = se.pts.filter((p) => p[1] != null);
    if (!pts.length) continue;
    let d = "";
    pts.forEach((p, i) => { d += `${i ? "L" : "M"}${f1(X(p[0]))},${f1(Y(p[1]))}`; });
    s += `<path d="${d}" stroke="${se.color}" stroke-width="${se.w || 3}" ${se.dash ? `stroke-dasharray="${se.dash}"` : ""}/>`;
  }
  s += "</g>";
  if (labels) {
    const used = [];
    for (const se of series) {
      const pts = se.pts.filter((p) => p[1] != null);
      if (!pts.length || !se.label) continue;
      const last = pts[pts.length - 1];
      let y = Y(last[1]) + 4;
      for (const u of used) if (Math.abs(u - y) < 13) y = u + 13;
      used.push(y);
      s += `<text x="${w - m.r + 6}" y="${f1(y)}" font-size="12" font-weight="600" fill="${se.color}" ${FONT}>${esc(se.label)}</text>`;
    }
  }
  return s + "</svg>";
}

/* price ladder drawn to scale for a LONG entry with R = 1; shorts mirror it */
export function ladder({ w = 520, h = 260 }) {
  const id = nextId("ld"), top = 20, bot = h - 20, R = (bot - top) / 4.2;
  const y = (r) => top + (3.0 - r) * R + 8;   // r in R units above entry
  let s = svgOpen(w, h, "Exit ladder for a long, in units of R", "Entry at zero. Stop at minus 1R. Take profit 1 at plus 1R, take profit 2 at plus 2R, then a trailing stop one R behind the best price.", id);
  s += `<defs>${crayonFilter(id, w, h, { seed: 31 })}</defs>`;
  const rows = [[3, "trail the rest, 1R behind the high", C.blue, "dash"], [2, "TP2: close 30%", C.green], [1, "TP1: close 40%, stop moves to breakeven", C.green], [0, "ENTRY, next bar open, 10x", C.ink], [-1, "STOP: 1R below entry", C.red]];
  s += `<line x1="64" x2="64" y1="${y(3)}" y2="${y(-1)}" stroke="${C.ink}" stroke-width="1"/>`;
  s += `<g filter="url(#${id})" stroke-linecap="round">`;
  for (const [r, , col, dash] of rows) s += `<line x1="64" x2="${w - 190}" y1="${f1(y(r))}" y2="${f1(y(r))}" stroke="${col}" stroke-width="${r === 0 ? 4 : 3}" ${dash ? 'stroke-dasharray="10 8"' : ""}/>`;
  s += "</g>";
  for (const [r, lab, col] of rows) {
    s += `<text x="56" y="${f1(y(r)) + 4}" text-anchor="end" font-size="12" fill="${C.muted}" ${FONT}>${r > 0 ? "+" : r < 0 ? "−" : ""}${Math.abs(r)}R</text>`;
    s += `<text x="${w - 182}" y="${f1(y(r)) + 4}" font-size="12" fill="${col}" font-weight="600" ${FONT}>${esc(lab)}</text>`;
  }
  return s + "</svg>";
}

/* flow diagram: rank -> read -> lean -> gate -> enter -> exits (orthogonal connectors, 7 nodes) */
export function flow({ w = 1040, thresholds }) {
  const h = 300, id = nextId("fl");
  const [tl, ts] = thresholds;
  const nodes = [
    { x: 8, y: 32, w: 180, h: 76, t: "1  Rank wallets", s: "prior-7-day realised PnL", c: C.ink },
    { x: 232, y: 32, w: 180, h: 76, t: "2  Read positions", s: "HYPE and SOL, exact, from fills", c: C.ink },
    { x: 456, y: 32, w: 180, h: 76, t: "3  Herd lean", s: "weighted P(long), bootstrap CI", c: C.blue },
    { x: 680, y: 32, w: 180, h: 76, t: "4  Gate", s: `P ≥ ${tl} long, ≤ ${ts} short, ≥ 8 voters`, c: C.ink },
    { x: 680, y: 176, w: 180, h: 76, t: "5  Enter at 10x", s: "next bar open, taker + slippage", c: C.green },
    { x: 456, y: 176, w: 180, h: 76, t: "6  Exits", s: "stop, ladder, trail, time stop", c: C.red },
    { x: 232, y: 176, w: 180, h: 76, t: "7  Herd flips", s: "close and reverse next open", c: C.ink },
  ];
  let s = svgOpen(w, h, "Herd of Top Traders strategy flow", "Seven steps: rank wallets, read positions, compute the herd lean, gate it by thresholds, enter at ten times leverage, exit by stop, ladder, trail or time stop, or reverse when the herd flips.", id);
  s += `<defs>${crayonFilter(id, w, h, { seed: 41, warp: 2 })}<marker id="${id}a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M1,1 L9,5 L1,9" fill="none" stroke="${C.ink}" stroke-width="1.6"/></marker></defs>`;
  const arrow = (d) => `<path d="${d}" fill="none" stroke="${C.muted}" stroke-width="1.5" marker-end="url(#${id}a)"/>`;
  s += arrow(`M188,70 L232,70`) + arrow(`M412,70 L456,70`) + arrow(`M636,70 L680,70`);
  s += arrow(`M770,108 L770,176`) + arrow(`M680,214 L636,214`) + arrow(`M456,214 L412,214`);
  s += `<path d="M322,176 L322,142 L770,142" fill="none" stroke="${C.muted}" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#${id}a)" opacity="0"/>`;
  s += `<rect x="716" y="130" width="40" height="18" fill="#F7F2E7"/><text x="736" y="143" text-anchor="middle" font-size="12" fill="${C.muted}" ${FONT}>go</text>`;
  s += `<text x="${nodes[3].x + 90}" y="${nodes[3].y + 100}" font-size="12" fill="${C.muted}" ${FONT} opacity="0"></text>`;
  s += `<g filter="url(#${id})" fill="none" stroke-width="3" stroke-linejoin="round">`;
  for (const n of nodes) s += `<path d="M${n.x + 2},${n.y + 2} L${n.x + n.w - 1},${n.y} L${n.x + n.w + 1},${n.y + n.h - 2} L${n.x},${n.y + n.h} Z" stroke="${n.c}"/>`;
  s += "</g>";
  for (const n of nodes) {
    s += `<text x="${n.x + 14}" y="${n.y + 30}" font-size="16" font-weight="600" fill="${C.ink}" ${FONT}>${esc(n.t)}</text>`;
    s += `<text x="${n.x + 14}" y="${n.y + 54}" font-size="12" fill="${C.muted}" ${FONT}>${esc(n.s)}</text>`;
  }
  s += `<text x="8" y="284" font-size="12" fill="${C.muted}" ${FONT}>No keys, no orders, no wallet connect. Every step reads public data; the site never trades.</text>`;
  return s + "</svg>";
}
