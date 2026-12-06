/* Meter section: one BUY / SELL / NEUTRAL reading per coin, read from data/meter.json at load (built by research/meter.py, rules in docs/meter-prereg.md).
   Self-contained: fills <section id="meter"> (or adds one after #x-now), unhides the contents link, and brings its own scoped styles. See DESIGN.md:
   one accent (the needle), long to the right of the midline and short to the left, no gradients, shadows or motion. */
const C = { ink: "currentColor", muted: "var(--muted, #5D5A53)", rule: "var(--rule, #D8D3C8)", paper2: "var(--paper-2, #F1EEE6)", accent: "var(--accent, #A3123A)" };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (x, d = 1) => (x == null || isNaN(x) ? "–" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`);
const pct = (x, d = 0) => (x == null || isNaN(x) ? "–" : `${(100 * x).toFixed(d)}%`);
const pxf = (x) => (x == null ? "–" : x >= 10 ? x.toFixed(2) : x.toFixed(3));
const T = (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-family="IBM Plex Sans, sans-serif" font-size="${o.size || 12}" font-weight="${o.w || 400}" style="fill:${o.fill || C.ink}" text-anchor="${o.a || "start"}">${esc(s)}</text>`;

const CSS = `
#meter .mt-grid{display:grid;grid-template-columns:1fr 1fr;gap:32px;margin:0 0 24px}
#meter .mt-coin{border-top:1px solid currentColor;padding-top:12px}
#meter .mt-head{display:flex;align-items:baseline;gap:12px;font:600 16px/1.3 "IBM Plex Sans",sans-serif;margin:0 0 4px}
#meter .mt-label{font:600 26px/1.2 "Source Serif 4",Georgia,serif;letter-spacing:.01em}
#meter .mt-score{font:500 14px/1.45 "IBM Plex Sans",sans-serif;color:${C.muted};font-variant-numeric:tabular-nums}
#meter svg{display:block;width:100%;height:auto;max-width:100%}
#meter ul.mt-why{margin:8px 0 12px;padding-left:18px;font:400 14px/1.5 "IBM Plex Sans",sans-serif}
#meter ul.mt-why li{margin:0 0 4px}
#meter .mt-sub{font:600 14px/1.3 "IBM Plex Sans",sans-serif;margin:16px 0 6px}
#meter table{border-collapse:collapse;width:100%;font:400 14px/1.45 "IBM Plex Sans",sans-serif;font-variant-numeric:tabular-nums;margin:0 0 8px}
#meter th,#meter td{text-align:left;padding:6px 12px 6px 0;border-bottom:1px solid ${C.rule};vertical-align:top}
#meter th{font-weight:500;background:${C.paper2}}
#meter td.r,#meter th.r{text-align:right}
#meter .mt-tw{overflow-x:auto}
#meter .mt-cap{font:400 13px/1.45 "IBM Plex Sans",sans-serif;color:${C.muted};margin:4px 0 16px;max-width:none}
#meter .mt-paper{font:500 13px/1.4 "IBM Plex Sans",sans-serif;letter-spacing:.06em;text-transform:uppercase;color:${C.muted};margin:0 0 16px}
@media (max-width:720px){#meter .mt-grid{grid-template-columns:1fr;gap:24px}}`;

/* horizontal gauge: -100 (all short) .. +100 (all long), neutral band between the two thresholds, the needle is the one accent mark */
function gauge(coin, r, th, w = 480) {
  const h = 74, L = 16, Rr = w - 16, X = (v) => L + ((v + 100) / 200) * (Rr - L), y = 30, sc = Math.max(-100, Math.min(100, r.score));
  let s = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-labelledby="mt-${coin}-t mt-${coin}-d"><title id="mt-${coin}-t">${esc(coin)} meter: ${esc(r.label)} at ${num(r.score)}</title>`
    + `<desc id="mt-${coin}-d">Scale from minus 100, every input points short, to plus 100, every input points long. Sell at ${th.sell} or below, buy at ${th.buy} or above. The needle is at ${num(r.score)}.</desc>`;
  s += `<rect x="${X(th.sell)}" y="${y - 8}" width="${X(th.buy) - X(th.sell)}" height="16" style="fill:${C.paper2}"/>`;
  s += `<line x1="${L}" x2="${Rr}" y1="${y}" y2="${y}" style="stroke:${C.ink}"/>`;
  for (const v of [-100, -50, th.sell, 0, th.buy, 50, 100]) {
    const big = v === 0 || v === th.sell || v === th.buy;
    s += `<line x1="${X(v)}" x2="${X(v)}" y1="${y - (big ? 8 : 4)}" y2="${y + (big ? 8 : 4)}" style="stroke:${big ? C.ink : C.muted}"/>`;
    s += T(X(v), y + 22, v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0", { a: v === -100 ? "start" : v === 100 ? "end" : "middle", fill: C.muted });
  }
  s += T(L, 12, "SELL", { w: 600, size: 12 }) + T((X(th.sell) + X(th.buy)) / 2, 12, "NEUTRAL", { a: "middle", size: 12, fill: C.muted }) + T(Rr, 12, "BUY", { a: "end", w: 600, size: 12 });
  const nx = X(sc);
  s += `<line x1="${nx}" x2="${nx}" y1="${y - 14}" y2="${y + 10}" style="stroke:${C.accent}" stroke-width="3"/><path d="M${nx - 6} ${y - 20}L${nx + 6} ${y - 20}L${nx} ${y - 13}Z" style="fill:${C.accent}"/>`;
  return s + `</svg>`;
}

/* contributions: one row per input, short to the left of the midline, long to the right; inputs without data this cycle are listed in grey */
function bars(coin, r, w = 480) {
  const rows = (r.inputs || []).filter((x) => x.key !== "scalp_trigger" && !/scalp/i.test(x.name || "")), rh = 20, top = 8, h = top + rows.length * rh + 18, lw = 190, mid = lw + (w - lw) / 2, half = (w - lw) / 2 - 8;
  const mx = Math.max(10, ...rows.map((x) => Math.abs(x.contribution || 0)));
  let s = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-labelledby="mb-${coin}-t mb-${coin}-d"><title id="mb-${coin}-t">${esc(coin)}: what each input adds to the score</title>`
    + `<desc id="mb-${coin}-d">Bars to the right of the midline point long, bars to the left point short. Inputs in grey had no data this cycle and are left out of the average.</desc>`;
  s += `<line x1="${mid}" x2="${mid}" y1="${top - 4}" y2="${top + rows.length * rh}" style="stroke:${C.ink}"/>`;
  rows.forEach((x, i) => {
    const y = top + i * rh, used = x.used, c = x.contribution || 0, bw = (Math.abs(c) / mx) * half;
    s += T(0, y + 14, x.name, { size: 12, fill: used ? C.ink : C.muted });
    if (used && bw > 0.5) s += `<rect x="${c > 0 ? mid : mid - bw}" y="${y + 4}" width="${bw}" height="${rh - 8}" style="fill:${C.ink}"/>`;
    s += used ? T(c >= 0 ? mid + bw + 4 : mid - bw - 4, y + 14, num(c), { size: 12, a: c >= 0 ? "start" : "end" }) : T(mid + 4, y + 14, "no data", { size: 12, fill: C.muted });
  });
  s += T(mid - 6, h - 4, "← short", { a: "end", size: 12, fill: C.muted }) + T(mid + 6, h - 4, "long →", { size: 12, fill: C.muted });
  return s + `</svg>`;
}

function planTable(p) {
  if (!p) return `<p class="mt-cap">No trade plan: the score is inside the neutral band.</p>`;
  return `<div class="mt-tw"><table><caption class="mt-cap" style="caption-side:bottom;text-align:left">${esc(p.rule)}</caption><thead><tr><th>Side</th><th class="r">Entry</th><th class="r">Stop</th><th class="r">TP1 (2R)</th><th class="r">TP2 (4R)</th><th class="r">Stop distance</th></tr></thead>`
    + `<tbody><tr><td>${esc(p.side)}</td><td class="r">${pxf(p.entry)}</td><td class="r">${pxf(p.stop)}</td><td class="r">${pxf(p.tp1)}</td><td class="r">${pxf(p.tp2)}</td><td class="r">${p.stop_pct.toFixed(2)}%</td></tr></tbody></table></div>`;
}

function coinBlock(coin, r, th) {
  const why = [...(r.reasons_for || []).filter((x) => !/scalp/i.test(x)).map((x) => `<li>${esc(x)}</li>`), ...(r.reasons_against || []).filter((x) => !/scalp/i.test(x)).map((x) => `<li>Against: ${esc(x)}</li>`)].join("");
  return `<div class="mt-coin"><div class="mt-head"><span>${esc(coin)}</span><span class="mt-label">${esc(r.label)}</span><span class="mt-score">score ${num(r.score)} · ${r.inputs_used} of ${r.inputs_total} inputs had data · mark ${pxf(r.mark)}${r.high_volatility ? " · high volatility, score × 0.75" : ""}</span></div>`
    + gauge(coin, r, th) + `<ul class="mt-why">${why || "<li>No input is strong enough to name.</li>"}</ul>`
    + `<p class="mt-sub">What each input adds</p>` + bars(coin, r) + `<p class="mt-sub">Trade plan</p>` + planTable(r.plan) + `</div>`;
}

function row(name, s) {
  if (!s || !s.trades) return `<tr><td>${name}</td><td class="r">0</td><td class="r">–</td><td class="r">–</td><td class="r">–</td><td class="r">–</td></tr>`;
  return `<tr><td>${name}</td><td class="r">${s.trades}</td><td class="r">${pct(s.hit_rate)}</td><td class="r">${num(s.expectancy_R, 3)}</td><td class="r">${num(s.total_R, 1)}</td><td class="r">${pct(s.tp1_rate)}</td></tr>`;
}

function testsBlock(b, sc) {
  let h = "";
  if (b) {
    const ok = (k) => (b.pass_rule && b.pass_rule[k] ? "pass" : "fail");
    h += `<p class="mt-sub">Backtest of the inputs that have history (${esc(b.period[0])} to ${esc(b.period[1])}, holdout from ${esc(b.holdout_from)})</p>`
      + `<div class="mt-tw"><table><thead><tr><th>Window</th><th class="r">Trades</th><th class="r">Hit rate</th><th class="r">Expectancy (R)</th><th class="r">Total (R)</th><th class="r">Reached TP1</th></tr></thead><tbody>`
      + row("Whole period", b.all) + row("Holdout (last 40%)", b.holdout) + `</tbody></table></div>`
      + `<div class="mt-tw"><table><thead><tr><th>Preregistered check</th><th>Result</th><th>Verdict</th></tr></thead><tbody>`
      + `<tr><td>Holdout expectancy above 0R</td><td>${num(b.holdout && b.holdout.expectancy_R, 3)}R</td><td>${ok("holdout_expectancy_gt_0")}</td></tr>`
      + `<tr><td>Bootstrap p of the holdout mean below 0.05</td><td>${b.holdout_boot_p ?? "–"}</td><td>${ok("holdout_boot_p_lt_0.05")}</td></tr>`
      + `<tr><td>Beats 95% of random-direction runs</td><td>${num(b.all && b.all.total_R, 1)}R vs ${num(b.random_p95_total_R, 1)}R</td><td>${ok("beats_random_direction_p95")}</td></tr>`
      + `<tr><td>Deflated Sharpe ratio at least 0.95</td><td>${b.dsr ?? "–"}</td><td>${ok("dsr_ge_0.95")}</td></tr>`
      + `<tr><td>Reality check over the 3 thresholds below 0.05</td><td>${b.reality_check_p ?? "–"}</td><td>${ok("reality_check_p_lt_0.05")}</td></tr>`
      + `</tbody></table></div>`
      + `<p class="mt-cap">${esc(b.verdict)} Tested inputs: ${esc((b.inputs_tested || []).filter((n) => !/scalp/i.test(n)).join(", "))}. No history, so not tested: ${esc((b.inputs_not_testable || []).filter((n) => !/scalp/i.test(n)).join(", "))}. Costs: ${esc(b.costs)}.</p>`;
  }
  if (sc) {
    const rec = (sc.recent || []).map((e) => `<tr><td>${esc(e.time_ist)}</td><td>${esc(e.coin)}</td><td>${esc(e.side)}</td><td class="r">${num(e.score)}</td><td class="r">${pxf(e.mark)}</td><td class="r">${pxf(e.stop)}</td><td class="r">${pxf(e.tp1)}</td><td>${e.status === "closed" ? `${esc(e.exit)}, ${num(e.R, 2)}R` : e.tp1_hit ? "open, TP1 reached" : "open"}</td></tr>`).join("");
    h += `<p class="mt-sub">Live scorecard</p><p class="mt-cap" style="margin-top:0">${sc.logged} calls logged, ${sc.closed} resolved, ${sc.open} open${sc.closed ? `; hit rate ${pct(sc.hit_rate)}, average ${num(sc.avg_R, 2)}R, total ${num(sc.total_R, 1)}R` : ""}. Each BUY or SELL is logged at the mark and resolved on later 15-minute candles with the same costs. Like the backtest, the scorecard holds one open call per coin and pauses 4 hours after an exit, so a new reading on a coin that already has an open call is shown above but not logged again.</p>`
      + (rec ? `<div class="mt-tw"><table><thead><tr><th>Logged</th><th>Coin</th><th>Side</th><th class="r">Score</th><th class="r">Entry</th><th class="r">Stop</th><th class="r">TP1</th><th>Result</th></tr></thead><tbody>${rec}</tbody></table></div>` : "");
  }
  return h;
}

function v3Block(v) {
  if (!v) return "";
  if (v.error) return `<p class="mt-sub">Meter v3, real human traders only</p><p class="mt-cap">Not built this cycle.</p>`;
  const u = v.universe || {}, n = (x) => (x == null ? "–" : Number(x).toLocaleString("en-IN"));
  const rows = Object.entries(v.coins || {}).map(([c, r]) => `<tr><td>${esc(c)}</td><td class="r">${r.score == null ? "–" : num(r.score)}</td><td>${r.score == null ? esc(r.why_none || "no score") : esc(r.label)}</td><td class="r">${r.long} / ${r.short}</td><td class="r">${num(r.inputs.count, 2)}</td><td class="r">${num(r.inputs.size_capped, 2)}</td><td class="r">${num(r.inputs.quality_count, 2)}</td></tr>`).join("");
  const sc = v.scorecard || {};
  return `<p class="mt-sub">Meter v3, real human traders only (${esc(v.label)})</p>`
    + `<p class="mt-cap" style="margin-top:0">Of ${n(u.universe)} wallets scanned, ${n(u.unscreened)} are still waiting in the queue, ${n(u.excluded_mm)} were taken out as market-maker or hedging accounts, ${n(u.excluded_fake)} as fake or automated accounts, and ${n(u.not_qualified_other)} did not qualify for other reasons (dust, too few trades, not profitable). ${n(u.voters)} real human traders vote. ${n(v.reads && v.reads.fresh_reads)} of them were read in the last 90 minutes.</p>`
    + `<div class="mt-tw"><table><thead><tr><th>Coin</th><th class="r">v3 score</th><th>Reading</th><th class="r">Long / short</th><th class="r">Count</th><th class="r">Size (capped)</th><th class="r">Quality count</th></tr></thead><tbody>${rows}</tbody></table></div>`
    + `<p class="mt-cap">${esc(v.method)} v1 above stays the live meter. v3 calls are logged separately (${sc.logged || 0} so far); first honest read on ${esc(v.first_read)} with at least ${v.min_closed_calls} closed calls. Rules: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/${esc(v.prereg)}">${esc(v.prereg)}</a>.</p>`;
}

async function renderMeter() {
  let d;
  try { const r = await fetch("data/meter.json", { cache: "no-cache" }); if (!r.ok) return; d = await r.json(); } catch { return; }
  if (!d || !d.coins) return;
  if (!document.getElementById("mt-css")) { const st = document.createElement("style"); st.id = "mt-css"; st.textContent = CSS; document.head.appendChild(st); }
  let sec = document.getElementById("meter");
  if (!sec) { sec = document.createElement("section"); sec.id = "meter"; sec.className = "sec"; const now = document.getElementById("x-now"); (now && now.parentNode ? now.parentNode.insertBefore(sec, now.nextSibling) : document.querySelector("main")?.appendChild(sec)); }
  sec.classList.remove("slot"); sec.setAttribute("aria-labelledby", "h-meter"); sec.removeAttribute("aria-label");
  const th = d.thresholds || { buy: 30, sell: -30 };
  sec.innerHTML = `<div class="sec-head"><span class="sec-n">1A</span><h2 id="h-meter">Meter</h2><p>Every input we have, folded into one reading per coin: BUY at ${th.buy} or more, SELL at ${th.sell} or less, NEUTRAL in between. Built ${esc(d.built_at_ist)}.</p></div>`
    + `<div class="sheet mt-sheet"><p class="mt-paper">${esc(d.label)}</p>`
    + `<div class="mt-grid">${Object.entries(d.coins).map(([c, r]) => coinBlock(c, r, th)).join("")}</div>`
    + `<p class="mt-cap">${esc(d.method)} Inputs and weights were fixed before any test, in <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/${esc(d.prereg)}">${esc(d.prereg)}</a>.</p>`
    + testsBlock(d.backtest, d.scorecard) + v3Block(d.v3) + `</div>`;
  sec.hidden = false;
  document.querySelectorAll('a[href="#meter"]').forEach((a) => { a.hidden = false; });
}
renderMeter();
