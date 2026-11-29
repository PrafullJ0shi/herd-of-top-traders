/* Two flat SVG charts for the top band, drawn at the container's own pixel size (re-drawn on resize), no library.
   1. Scatter: each verified (green) or probable (blue) wallet by account size (log) and 30-day ROI, labelled directly, no legend.
   2. Heat table: out-of-sample return of every backtest variant in every coin/timeframe cell, value printed in the cell. */
const NS = "http://www.w3.org/2000/svg";
const INK = "#23201B", MUTED = "#56503F", HAIR = "#B9AF98", GREEN = "#26743B", RED = "#C8321E", BLUE = "#2B4FB8", PAPER2 = "#EDE6D6";
const el = (n, a = {}, txt) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; };
const money = (v) => (v >= 1e6 ? `$${v / 1e6}M` : v >= 1e3 ? `$${v / 1e3}k` : `$${v}`);

export function scatter(box, nodes) {
  const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return;
  const s = el("svg", { viewBox: `0 0 ${w} ${h}`, width: w, height: h, role: "img", "aria-label": "Scatter of verified and probable traders: account size against 30-day ROI" });
  const L = 48, R = 12, T = 12, B = 36, pw = w - L - R, ph = h - T - B, CAP = 4;      // ROI axis capped at 400%
  const lg = (v) => Math.log10(Math.max(v, 1000)); const x0 = 3, x1 = 7;
  const X = (v) => L + ((Math.min(Math.max(lg(v), x0), x1) - x0) / (x1 - x0)) * pw, Y = (r) => T + ph - (Math.min(Math.max(r, 0), CAP) / CAP) * ph;
  for (let i = 0; i <= 4; i++) { s.append(el("line", { x1: L, x2: L + pw, y1: Y(i), y2: Y(i), stroke: HAIR, "stroke-width": 1 }), el("text", { x: L - 6, y: Y(i) + 4, "text-anchor": "end", "font-size": 11, fill: MUTED }, `${i * 100}%`)); }
  for (let k = 3; k <= 7; k++) { const x = L + ((k - x0) / (x1 - x0)) * pw; s.append(el("line", { x1: x, x2: x, y1: T + ph, y2: T + ph + 4, stroke: INK }), el("text", { x, y: T + ph + 18, "text-anchor": "middle", "font-size": 11, fill: MUTED }, money(10 ** k))); }
  s.append(el("line", { x1: L, x2: L + pw, y1: T + ph, y2: T + ph, stroke: INK }), el("text", { x: L + pw / 2, y: h - 4, "text-anchor": "middle", "font-size": 11, fill: MUTED }, "account value (log scale)"),
    el("text", { x: 4, y: T + 8, "font-size": 11, fill: MUTED }, "30-day ROI"));
  const sorted = nodes.slice().sort((a, b) => b.roi - a.roi);
  for (const n of nodes.slice().sort((a, b) => (a.t === "P" ? -1 : 1) - (b.t === "P" ? -1 : 1))) {
    const c = n.t === "V" ? GREEN : BLUE, cx = X(n.eq), cy = Y(n.roi), off = n.roi > CAP;
    const g = el("g"); g.append(el("title", {}, `${n.a} ${n.t === "V" ? "verified" : "probable"}: ROI ${(n.roi * 100).toFixed(0)}%, account $${n.eq.toLocaleString("en-US")}`));
    if (off) g.append(el("path", { d: `M${cx - 5} ${cy + 6}L${cx} ${cy - 3}L${cx + 5} ${cy + 6}Z`, fill: c, "fill-opacity": 0.8 }));
    else g.append(el("circle", { cx, cy, r: 3 + 4 * (n.q || 0.3), fill: c, "fill-opacity": 0.55, stroke: c, "stroke-width": 1.2 }));
    s.append(g);
  }
  const lab = (n, dx, dy, anchor) => { const x = X(n.eq), y = Y(n.roi); s.append(el("text", { x: Math.min(Math.max(x + dx, L + 4), w - 4), y: Math.max(y + dy, T + 10), "text-anchor": anchor, "font-size": 11, fill: INK, stroke: "#F7F2E7", "stroke-width": 3, "paint-order": "stroke" }, `${n.a} ${(n.roi * 100).toFixed(0)}%`)); };
  sorted.slice(0, 3).forEach((n, i) => lab(n, 10, 14 + i * 2, "start"));
  const v = nodes.filter((n) => n.t === "V").length, p = nodes.length - v;
  s.append(el("text", { x: L + pw - 4, y: T + 16, "text-anchor": "end", "font-size": 12, "font-weight": 600, fill: GREEN }, `${v} verified`), el("text", { x: L + pw - 4, y: T + 32, "text-anchor": "end", "font-size": 12, "font-weight": 600, fill: BLUE }, `${p} probable`));
  box.replaceChildren(s);
}

export function heat(box, bars) {
  const w = box.clientWidth, h = box.clientHeight; if (!w || !h || !bars.length) return;
  const vs = [...new Set(bars.map((b) => b.v))], cs = [...new Set(bars.map((b) => b.c))];
  const narrow = w < 520, LW = narrow ? 84 : 128, T = 40, rh = Math.min(30, (h - T - 8) / vs.length), cw = (w - LW - 4) / cs.length;
  const s = el("svg", { viewBox: `0 0 ${w} ${h}`, width: w, height: h, role: "img", "aria-label": "Out-of-sample return of each backtest variant in each coin and timeframe cell" });
  const mx = Math.max(...bars.map((b) => Math.abs(b.ret)), 0.1), get = (v, c) => bars.find((b) => b.v === v && b.c === c);
  cs.forEach((c, j) => { const [coin, tf] = c.split("|"); s.append(el("text", { x: LW + j * cw + cw / 2, y: 16, "text-anchor": "middle", "font-size": 11, "font-weight": 600, fill: coin === "HYPE" ? "#0E7C86" : "#6B3FA0" }, coin), el("text", { x: LW + j * cw + cw / 2, y: 30, "text-anchor": "middle", "font-size": 11, fill: MUTED }, tf)); });
  vs.forEach((v, i) => {
    s.append(el("text", { x: LW - 8, y: T + i * rh + rh / 2 + 4, "text-anchor": "end", "font-size": narrow ? 10 : 11, fill: INK }, narrow ? v.replace("Final + pool + EMA", "F+pool+EMA").replace("Quality votes", "Quality").replace("Final + EMA", "F+EMA").replace("Final + pool", "F+pool") : v));
    cs.forEach((c, j) => {
      const b = get(v, c), x = LW + j * cw, y = T + i * rh; if (!b) return;
      const col = b.ret >= 0 ? GREEN : RED, a = 0.12 + 0.55 * Math.min(Math.abs(b.ret) / mx, 1);
      const g = el("g"); g.append(el("title", {}, `${v}, ${c.replace("|", " ")}: ${(b.ret * 100).toFixed(0)}% on ${b.n} out-of-sample trades`));
      g.append(el("rect", { x: x + 1, y: y + 1, width: cw - 2, height: rh - 2, fill: col, "fill-opacity": a }), el("text", { x: x + cw / 2, y: y + rh / 2 + 4, "text-anchor": "middle", "font-size": 11, "font-weight": 600, fill: INK }, `${b.ret >= 0 ? "+" : "−"}${Math.abs(b.ret * 100).toFixed(0)}`));
      s.append(g);
    });
  });
  box.replaceChildren(s);
}
