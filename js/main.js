/* Herd of Top Traders: every number on the page is read from site/data/*.json at load time. See DESIGN.md. */
import("./meter.js").catch(() => { const m = document.getElementById("meter"); if (m) { m.hidden = false; m.innerHTML = `<p class="cap">The meter could not be loaded. Reload the page, or read <a href="data/meter.json">meter.json</a> directly.</p>`; } });   // Meter section: self-contained module that fills #meter from data/meter.json
const $ = (id) => document.getElementById(id);
const memo = new Map();
const get = (f) => { if (!memo.has(f)) memo.set(f, fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`); return r.json(); })); return memo.get(f); };
const opt = (f) => get(f).catch(() => null);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
const pct = (x, d = 1) => (x == null || isNaN(x) ? "–" : `${(100 * x).toFixed(d)}%`);
const spct = (x, d = 1) => (x == null || isNaN(x) ? "–" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(100 * x).toFixed(d)}%`);
function usd(n, signed = false) {
  if (n == null || isNaN(n)) return "–";
  const a = Math.abs(n), s = signed ? (n > 0 ? "+" : n < 0 ? "−" : "") : n < 0 ? "−" : "";
  if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${s}$${(a / 1e3).toFixed(0)}K`;
  if (a >= 1e3) return `${s}$${(a / 1e3).toFixed(1)}K`;
  return `${s}$${a.toFixed(a < 10 ? 2 : 0)}`;
}
const usdFull = (n, signed = true) => (n == null ? "–" : `${signed ? (n > 0 ? "+" : n < 0 ? "−" : "") : ""}$${Math.round(Math.abs(n)).toLocaleString("en-US")}`);
const median = (xs) => { const a = xs.filter((x) => x != null && !isNaN(x)).sort((p, q) => p - q); if (!a.length) return null; const m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
const istOf = (unix) => unix ? new Date(unix * 1000).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) + " IST" : "–";
function updatedAgo(unix) {
  if (unix == null || !isFinite(+unix)) return "";
  const min = Math.max(0, Math.round((Date.now() / 1000 - unix) / 60));
  if (min < 1) return "updated just now";
  if (min < 60) return `updated ${min} min ago`;
  const hr = Math.round(min / 60);
  if (hr < 48) return hr === 1 ? "updated 1 hour ago" : `updated ${hr} hours ago`;
  const d = Math.round(hr / 24);
  return d === 1 ? "updated 1 day ago" : `updated ${d} days ago`;
}
const table = (cap, head, rows, cls = "") => `<div class="tw"><table class="tbl ${cls}"><caption>${cap}</caption><thead><tr>${head.map((h) => `<th${h.startsWith(">") ? ' class="r"' : ""}>${h.replace(/^>/, "")}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const tr = (cells, cls = "") => `<tr${cls ? ` class="${cls}"` : ""}>${cells.map((c) => (typeof c === "object" && c && "r" in c ? `<td class="r">${c.r}</td>` : `<td>${c}</td>`)).join("")}</tr>`;
const R = (v) => ({ r: v });
const fail = (el, e) => { el.removeAttribute("aria-busy"); el.innerHTML = `<p class="note">Could not load this section's data (${esc(e.message || e)}). The raw files are linked in the footer.</p>`; };
const svgOpen = (id, w, h, title, desc) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" role="img" aria-labelledby="${id}-title ${id}-desc"><title id="${id}-title">${esc(title)}</title><desc id="${id}-desc">${esc(desc)}</desc>`;
const C = { ink: "#1B1A18", muted: "#5D5A53", rule: "#D8D3C8", paper: "#FBFAF6", paper2: "#F1EEE6", accent: "#A3123A", mid: "#B9B3A7" };
const T = (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-family="IBM Plex Sans, sans-serif" font-size="${o.size || 12}" font-weight="${o.w || 400}" fill="${o.fill || C.ink}" text-anchor="${o.a || "start"}">${esc(s)}</text>`;

/* ---------- 1. Herd now ---------- */
const LEAN = 0.7;
function leanOf(t) { if (!t || !t.voters) return "none"; return t.p_long >= LEAN ? "long" : t.p_long <= 1 - LEAN ? "short" : "none"; }
/* semicircle gauge: needle at the share long of holders, ticks at 30% and 70% */
function gauge(coin, t) {
  const p = t.voters ? t.p_long : 0.5, side = leanOf(t), cx = 180, cy = 170, r = 140, L = Math.PI * r;
  const pt = (f, rr) => [cx - rr * Math.cos(Math.PI * f), cy - rr * Math.sin(Math.PI * f)];
  const tick = (f) => { const [x1, y1] = pt(f, r - 18), [x2, y2] = pt(f, r + 10); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${C.ink}" stroke-width="1.5"/>`; };
  const lab = (f, s) => { const [x, y] = pt(f, r + 26); return T(x, y + 4, s, { size: 12, fill: C.muted, a: "middle" }); };
  return `<svg class="gauge" viewBox="0 0 360 210" role="img" aria-labelledby="g-${coin}-title g-${coin}-desc"><title id="g-${coin}-title">${coin} lean gauge</title><desc id="g-${coin}-desc">${t.long ?? 0} long and ${t.short ?? 0} short of ${t.voters ?? 0} persistent holders; ${pct(p, 0)} long.</desc>
    <path d="M${cx - r} ${cy} A${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="${C.paper2}" stroke-width="22"/>
    <path class="arc-fill" d="M${cx - r} ${cy} A${r} ${r} 0 0 1 ${cx + r} ${cy}" fill="none" stroke="${side === "none" ? C.mid : C.accent}" stroke-width="22" stroke-dasharray="${L}" stroke-dashoffset="${L}" data-off="${L * (1 - p)}"/>
    ${tick(0.3)}${tick(0.7)}${lab(0.3, "70% short")}${lab(0.7, "70% long")}
    ${T(cx - r, cy + 30, "SHORT", { size: 11, w: 600, fill: C.muted, a: "middle" })}${T(cx + r, cy + 30, "LONG", { size: 11, w: 600, fill: C.muted, a: "middle" })}
    <g class="needle" style="transform: rotate(-90deg)" data-rot="${-90 + 180 * p}"><line x1="${cx}" y1="${cy}" x2="${cx}" y2="${cy - r + 26}" stroke="${C.ink}" stroke-width="3" stroke-linecap="round"/></g>
    <circle cx="${cx}" cy="${cy}" r="9" fill="${C.ink}"/>
    <text x="${cx}" y="${cy - 40}" font-family="Source Serif 4, Georgia, serif" font-size="40" font-weight="600" fill="${C.ink}" text-anchor="middle">${pct(p, 0)}</text>
    ${T(cx, cy - 18, "of holders long", { size: 12, fill: C.muted, a: "middle" })}</svg>`;
}
const TIERS = [["persistent", "Persistent", "kept making money after they were picked"], ["verified", "All tracked", "verified wallets with a HYPE or SOL record"], ["live_herd", "Live herd", "current sweep of the most active"]];
function coinBlock(coin, c, sn) {
  const p = c.persistent || {}, side = leanOf(p);
  const fresh = (c.fresh_entries_60m || []).length;
  const state = side === "none"
    ? `No lean: ${pct(p.p_long, 0)} of the ${p.voters} persistent holders are long, inside the 30 to 70% band.`
    : `${side === "long" ? "Long" : "Short"} lean: ${pct(side === "long" ? p.p_long : 1 - p.p_long, 0)} of the ${p.voters} persistent holders are ${side}.`;
  const rows = TIERS.filter(([k]) => c[k]).map(([k, name, sub]) => { const t = c[k]; const net = t.net_usd; return tr([`${name}<span class="sub">${sub}</span>`, R(int(t.tier_total)), R(int(t.voters)), R(int(t.long)), R(int(t.short)), R(pct(t.p_long, 0)), R(net == null ? "–" : `<span class="${net < 0 ? "side-s" : "side-l"}">${net < 0 ? "short" : "long"} ${usd(Math.abs(net))}</span>`)], k === "persistent" ? "hl" : ""); });
  const fund = sn.funding_hourly?.[coin], atr = sn.atr_1h?.[coin], mark = sn.marks?.[coin];
  return `<article class="coin sheet tilt reveal"><div class="top"><h3>${coin}</h3><small>mark ${mark ?? "–"}</small></div>
    ${gauge(coin, p)}
    <p class="state${side === "none" ? "" : " lean"}">${state}</p>
    ${table(`<b>${coin} positions by tier.</b> Net is long minus short notional.`, ["Tier", ">Wallets", ">Hold", ">Long", ">Short", ">% long", ">Net"], rows)}
    <div class="kv"><div>Funding per hour<b>${fund == null ? "–" : `${(fund * 100).toFixed(4)}%`}</b></div><div>1-hour ATR<b>${atr == null ? "–" : `$${atr.toFixed(2)}`}</b></div><div>New entries, 60 min<b>${fresh}</b></div></div></article>`;
}
async function renderNow() {
  const el = $("now-body");
  try {
    const sn = await get("signals_now");
    el.innerHTML = Object.entries(sn.coins).map(([coin, c]) => coinBlock(coin, c, sn)).join("") + `<p class="sec-foot" style="grid-column:1/-1">Read at ${esc(sn.built_at_ist)}, every 10 to 15 minutes${sn.built_at_unix && Date.now() / 1000 - sn.built_at_unix > 7200 ? " (this reading is more than 2 hours old)" : ""}. ${esc(sn.label || "")}. A lean describes what these wallets hold; it is not a forecast.</p>`;
    el.removeAttribute("aria-busy");
    FX.watch(el);
  } catch (e) { fail(el, e); }
}

/* ---------- 2. How to use it ---------- */
function planFig(sp, w) {
  const h = 300, r = sp.tp2_r || 4, unit = 46, ax = Math.min(150, w * 0.3), top = 30;
  const Y = (k) => top + (r - k) * unit;
  const lx = ax + 40, lvl = [[r, `TP2 +${r}R`, "close the second half"], [sp.tp1_r || 2, `TP1 +${sp.tp1_r || 2}R`, "take half off"], [0, "Entry", "limit order"], [-1, "Stop −1R", `${sp.stop_atr || 3} × 1-hour ATR`]];
  let s = svgOpen("plan", w, h, "Trade plan for a long", "Stop one R below entry, TP1 two R above, TP2 four R above; at TP1 take half off and move the stop to entry.");
  s += `<line x1="${ax}" x2="${ax}" y1="${Y(r)}" y2="${Y(-1)}" stroke="${C.ink}"/>`;
  // right-angle connector: after TP1, the stop moves to entry (accent, the one focal path)
  const cx = ax - 44, y1 = Y(sp.tp1_r || 2), y0 = Y(0);
  s += `<defs><marker id="pa" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L8 4L0 8z" fill="${C.accent}"/></marker></defs>`;
  s += `<path d="M${ax - 6} ${y1} H${cx + 8} Q${cx} ${y1} ${cx} ${y1 + 8} V${y0 - 8} Q${cx} ${y0} ${cx + 8} ${y0} H${ax - 8}" fill="none" stroke="${C.accent}" stroke-width="1.5" marker-end="url(#pa)"/>`;
  const my = (y1 + y0) / 2; s += `<rect x="${cx - 4 - 88}" y="${my - 18}" width="84" height="36" fill="${C.paper}"/>` + T(cx - 10, my - 3, "STOP TO", { size: 11, w: 600, fill: C.accent, a: "end" }) + T(cx - 10, my + 11, "ENTRY", { size: 11, w: 600, fill: C.accent, a: "end" });
  for (const [k, name, note] of lvl) {
    const y = Y(k), foc = k === (sp.tp1_r || 2);
    s += `<line x1="${ax - 6}" x2="${ax + 6}" y1="${y}" y2="${y}" stroke="${foc ? C.accent : C.ink}" stroke-width="${foc ? 2 : 1}"/><line x1="${ax + 10}" x2="${lx - 6}" y1="${y}" y2="${y}" stroke="${C.rule}"/>`;
    s += T(lx, y - 2, name, { size: 13, w: 600, fill: foc ? C.accent : C.ink }) + T(lx, y + 14, note, { size: 12, fill: C.muted });
  }
  s += `<rect x="${ax + 2}" y="${Y(0)}" width="4" height="${unit}" fill="${C.ink}" opacity=".25"/>` ;
  return s + T(0, h - 4, "Long shown. For a short, flip it.", { size: 12, fill: C.muted }) + "</svg>";
}
async function renderUse() {
  const calls = await opt("calls"), sn = await opt("signals_now");
  const sp = calls?.spec || {};
  document.querySelectorAll("[data-k]").forEach((e) => { const k = e.dataset.k; if (k === "risk" && sp.risk_usd != null) e.textContent = `$${sp.risk_usd} of a $${sp.account} account`; else if (sp[k] != null) e.textContent = sp[k]; });
  const f = $("plan-fig"); let pw = 0; const draw = () => { const w = Math.max(300, Math.min(520, Math.round(f.clientWidth - 8))); if (w === pw) return; pw = w; f.innerHTML = planFig(sp, w); }; draw(); new ResizeObserver(draw).observe(f);
  if (sn?.atr_1h) $("atr-note").textContent = `Right now ${sp.stop_atr || 3} × the 1-hour ATR is ` + Object.entries(sn.atr_1h).map(([c, a]) => `$${((sp.stop_atr || 3) * a).toFixed(2)} for ${c}`).join(" and ") + ` (read ${sn.built_at_ist}). That is the stop distance, 1R. The page never places orders; the plan is yours to run or skip.`;
}

/* ---------- 3. The traders ---------- */
function funnelSvg(rows, w) {
  const rh = 46, h = rows.length * rh + 8, max = Math.log10(rows[0][1]), vw = 84, bw = w - vw;
  let s = svgOpen("funnel", w, h, "From addresses to real traders", rows.map(([l, v]) => `${l}: ${int(v)}`).join("; "));
  rows.forEach(([label, v, foc], i) => {
    const y = i * rh + 4, L = Math.max(2, (Math.log10(Math.max(v, 1)) / max) * bw);
    s += T(0, y + 13, label, { size: 13, w: foc ? 600 : 400, fill: foc ? C.accent : C.ink });
    s += `<rect class="bar" style="transition-delay:${i * 120}ms" x="0" y="${y + 20}" width="${L}" height="14" fill="${foc ? C.accent : i === 0 ? C.ink : C.mid}"/>` + T(L + 8, y + 32, int(v), { size: 13, w: 500 });
  });
  return s + "</svg>";
}
async function renderTraders() {
  const el = $("traders-body");
  try {
    const [u, ps, tp, ab] = await Promise.all([get("universe"), get("profitability_study"), get("trader_pnl"), opt("active_baseline")]);
    const bs = ps.funnel?.by_status || {};
    const real = u.real_humans_total ?? ps.funnel?.passed_scored_or_strict, strict = u.real_humans_fastscan ?? bs.real_human, prob = u.probable_fastscan ?? bs.probable;
    const screened = u.total - (u.unscreened ?? 0), filled = (bs.C_fail || 0) + (bs.probable || 0) + (bs.real_human || 0);
    FX.count($("c-universe"), u.total); FX.count($("c-screened"), screened); FX.count($("c-real"), real);
    const age = $("c-age");
    if (age) age.textContent = updatedAgo(u.updated_unix);
    const funnel = [["Addresses that have traded on Hyperliquid", u.total], ["Screened so far", screened], ["Passed the size and month-profit screens", u.stage_b_pass], ["Checked fill by fill", filled], ["Real traders (strict or probable)", real, true], ["Passed the strict checks", strict]];
    // why wallets drop out
    const nr = ps.funnel?.c_fail_nreason || {};
    const grp = (keys) => keys.reduce((a, k) => a + (nr[k] || 0), 0);
    const drop = [
      ["Bulk screen: wash trading, market-maker economics or a scheduled bot", bs.hf_screened],
      ["Account under $2,000", u.stage_a_tiny ?? bs.A_tiny],
      ["On the leaderboard but failed the basic month screen", bs.lb_basic_fail],
      ["Seen in account files, no perp fills in the window", bs.av_dormant],
      ["Fill check: not profitable after fees", nr.not_profitable],
      ["Fill check: low quality (one big win, short record, too few trades)", nr.low_quality],
      ["Fill check: market maker or hedger", grp(["mm_fill_rate", "mm_two_sided", "mm_tiny_edge", "hedger"])],
      ["Fill check: bot-like timing or sizes, or low human score", grp(["low_human_prob", "scheduled_bot", "bot_sizes"])],
      ["Month-profit screen failed", bs.B_fail],
    ].filter((r) => r[1]).sort((a, b) => b[1] - a[1]);
    // PnL groups
    const P = ps.profitability || {}, W = tp.wallets || [];
    const byTier = (t) => W.filter((w) => (t ? w.tier === t : true) && w.pnl_30d_after_fees != null);
    const roiMed = (ws) => median(ws.map((w) => w.roi_30d_lb));
    const sum = (ws) => ws.reduce((a, w) => a + w.pnl_30d_after_fees, 0), big = (ws) => ws.filter((w) => w.pnl_30d_after_fees > 1e5).length;
    const g = (label, ws, cls) => tr([label, R(int(ws.length)), R(pct(ws.filter((w) => w.pnl_30d_after_fees > 0).length / ws.length)), R(usdFull(median(ws.map((w) => w.pnl_30d_after_fees)))), R(spct(roiMed(ws))), R(usd(sum(ws), true)), R(int(big(ws)))], cls);
    const vW = byTier("verified"), pW = byTier("probable"), aW = byTier(null);
    const pnlRows = [g("Verified (strict checks)", vW), g("Probable", pW), g("All real traders", aW, "hl")];
    if (ab) for (const [k, label] of [["all", "Every wallet with a fill"], ["min_10_fills", "Every wallet with 10 or more fills"]]) { const x = ab[k]; pnlRows.push(tr([`${label}<span class="sub">baseline</span>`, R(int(x.n)), R(pct(x.share_positive)), R(usdFull(x.median_net_usd)), R("–"), R("–"), R("–")])); }
    const fa = { n: aW.length };
    const top = [...aW].sort((a, b) => b.pnl_30d_after_fees - a.pnl_30d_after_fees).slice(0, 10);
    const topRows = top.map((w, i) => tr([R(i + 1), `<span class="mono">${esc(w.a)}</span>`, w.tier, R(usdFull(w.pnl_30d_after_fees)), R(usd(w.equity)), R(pct(w.win_rate, 0)), R(int(w.fills_30d))]));
    el.innerHTML = `
      <div class="sheet reveal"><p class="verdict">${int(real)} of ${int(u.total)} addresses pass as real, consistent traders: <em>${pct(real / u.total, 2)}</em>. ${int(u.unscreened)} are still in the queue.</p>
      <div class="split"><figure class="fig funnel" id="funnel-fig"></figure>
      <div>${table("<b>Where wallets drop out.</b> Counts so far; one wallet is counted once, at the first check it fails.", ["Reason", ">Wallets"], drop.map(([l, v]) => tr([l, R(int(v))])))}</div></div>
      <p class="cap">Each stage keeps only wallets that passed the one before. Bars on a log scale. Updated ${esc(u.updated_ist || istOf(u.updated_unix))}.</p></div>
      <div class="sheet reveal"><h3>Profit and loss, last 30 days</h3>
      <p>The real traders are mostly in profit. Every active wallet taken together is mostly not. That gap is what the screen selects for, so it shows who has been good, not who will be good next month.</p>
      ${table(`<b>30-day PnL after fees.</b> Fills ${esc(ps.window_fills || "")}; realised PnL minus fees, funding not included. ROI is Hyperliquid's own 30-day leaderboard figure, median over the wallets that have it.${ab ? ` Baseline rows: every address in the public fill files for ${esc(ab.window_fills)}.` : ""}`, ["Group", ">Wallets", ">In profit", ">Median PnL", ">Median ROI", ">Total PnL", ">Over $100K"], pnlRows)}
      </div><div class="sheet reveal"><h3>Largest 30-day profits</h3>
      ${table(`<b>Top ten real traders by 30-day PnL after fees.</b> Addresses are shortened. A large profit with a small account usually means the profit was withdrawn. Updated ${esc(tp.updated_ist || "")}.`, [">#", "Wallet", "Tier", ">30d PnL", ">Account", ">Win rate", ">Fills, 30d"], topRows)}
      <p class="note">${int(fa.n)} of ${int(real)} real traders have full 30-day fill data. The full list is in <a href="data/trader_pnl.json">trader_pnl.json</a>.</p></div>`;
    FX.watch(el);
    el.removeAttribute("aria-busy");
    const ff = $("funnel-fig"); let fw = 0; const draw = () => { const w = Math.max(280, Math.round(ff.clientWidth)); if (w === fw) return; fw = w; ff.innerHTML = funnelSvg(funnel, w); }; draw(); new ResizeObserver(draw).observe(ff);
  } catch (e) { fail(el, e); }
}

/* ---------- 4. Tests ---------- */
const firstSentence = (v) => { const t = String(v || "").replace(/^EDGE NOT SHOWN: /, "").split(/(?<=\.)\s/)[0]; return t.charAt(0).toUpperCase() + t.slice(1); };
const notShown = (v) => !v || /not shown|no variant|does not pass|neither|not pass|fail/i.test(v);
async function renderTests() {
  const el = $("tests-body");
  try {
    const f = ["backtest", "cand_wf", "fastbt", "wf_results", "wf_hf2", "asym_wf", "scalp_wf", "fastbt_ideas", "profit_ideas", "hf_models", "winners", "profitability_study", "ofx_forward", "feat_forward", "research_sources_results", "meter", "edge_v3"];
    const D = Object.fromEntries(await Promise.all(f.map(async (k) => [k, await opt(k)])));
    const rows = [];
    const add = (name, what, result, pass, doc) => rows.push({ name, what, result, pass, doc });
    const ps = D.profitability_study;
    if (ps?.oos_copy_test) { const o = ps.oos_copy_test; add("Copy the most consistent traders", `Picked ${o.picked_on_A} wallets on 19 Oct to 2 Nov, followed their vote on 3 to 17 Nov, HYPE and SOL hourly`, `green hours ${pct(o.green_hour_share)}, permutation p ${o.permutation_p}`, !!o.passed, "docs/profitability-study.md"); }
    if (ps?.oos_copy_test_costed?.results) { const o = ps.oos_copy_test_costed, r = o.results.OOS || {}, fr = o.results.FRESH || {}; add("Same wallets, with fees and slippage", "One limit entry per coin per day, live-call costs", `${r.filled ?? 0} trades out of sample, total ${usd(r.total_usd, true)}, reality-check p ${o.reality_check?.OOS?.p ?? "–"}; ${fr.filled ?? 0} trades since 18 Nov`, !!o.passed, "docs/profitability-study.md"); }
    const pc = ps?.persistence?.recheck_18_nov_onward?.picked_vs_control; if (pc) add("Picked traders against rejected profitable ones", "Return on account from 18 Nov, picked wallets against a control the screen rejected", `median difference ${spct(pc.median_diff)}, p ${pc.permutation_p} for picked being better`, pc.permutation_p < 0.05 && pc.median_diff > 0, "docs/fastscan.md");
    if (D.backtest?.verdict) { const v = D.backtest.verdict, w = D.backtest.window, pl = D.backtest.pool; add("Follow the herd lean", `${pl?.wallets ?? "–"} wallets, ${w ? w.days.toFixed(0) : "–"} days, 4 timeframes × 2 coins, fees and funding charged`, `${v.printed} of ${v.cells} cells pass`, v.printed > 0, "README.md#results"); }
    if (D.cand_wf) { const c = D.cand_wf; add("Re-test the two best cells", `${Object.keys(c.candidates).join(" and ")} on ${c.days} days, preregistered`, Object.entries(c.candidates).map(([k, v]) => `${k}: ${v.trades} trades, $100 → $${(100 * (1 + v.total_return)).toFixed(2)}`).join("; "), Object.values(c.candidates).some((v) => v.passed), "docs/backtest-candidates.md"); }
    if (D.fastbt) { const fr = D.fastbt.reality_check?.FRESH; add("Replay of the live call", `${fr?.variants ?? "–"} variants, in-sample, out-of-sample and fresh data`, `fresh data reality-check p ${fr?.p ?? "–"}`, !notShown(D.fastbt.verdict), "docs/fastbt.md"); }
    for (const [k, name, what, doc] of [["wf_results", "A year of public fills, walked forward", "point-in-time herd, day by day", "docs/fastbt-walkforward.md"], ["wf_hf2", "Order flow and liquidations", "walk-forward, preregistered", "docs/fastbt-hf2.md"], ["fastbt_ideas", "Ideas on the clean window", "preregistered variants", "docs/fastbt-ideas.md"], ["asym_wf", "Asymmetric herd rule", "walk-forward, preregistered", "docs/herd-asymmetric.md"], ["scalp_wf", "Herd scalp setups", "walk-forward, preregistered", "docs/herd-scalp.md"], ["profit_ideas", "Profitability-study ideas", "preregistered, fresh-data rule", "docs/profit-ideas-results.md"]]) {
      const d = D[k]; if (!d) continue; const days = d.days ? `${d.days} days, ` : ""; add(name, days + what, esc(firstSentence(d.verdict)), !notShown(d.verdict), doc);
    }
    if (D.winners) { const w = D.winners; add("Turn the winners' habits into rules", "three rules from the traders' fills, tested on two earlier years", `reality-check p ${w.reality_check_p?.out_of_sample_pre_2026_08?.toFixed(2)}, deflated Sharpe probability ${w.deflated_sharpe_prob?.toFixed(2)}`, !!w.passes, "docs/winners.md"); }
    const rs = D.research_sources_results;
    if (rs?.test1_oi_funding) { const t = rs.test1_oi_funding; add("Open interest and funding rules", `${Object.keys(t.variants || {}).length} variants on HYPE and SOL daily bars, ${t.n_oos_days} out-of-sample days, preregistered`, `best out of sample: ${esc(t.best_by_oos_mean)}; reality-check p ${t.reality_check_p?.toFixed(2)}, deflated Sharpe probability ${t.dsr_best?.toFixed(2)}`, !!t.pass, "docs/research-sources-results.md"); }
    if (rs?.test2_pbo) { const o = rs.test2_pbo.oi_family, l = rs.test2_pbo.long_lab_family; add("Chance the best rule was picked by luck (PBO)", `combinatorial cross-validation over ${o?.n_combinations ?? "–"} splits; under 0.5 would be good`, `open-interest rules ${o?.pbo?.toFixed(2)}; ${l?.n_variants ?? "–"} technical rules ${l?.pbo?.pbo?.toFixed(2)} (reality-check p ${l?.reality_check_p_daily?.toFixed(2)})`, (o?.pbo ?? 1) < 0.5 && (l?.pbo?.pbo ?? 1) < 0.5, "docs/research-sources-results.md"); }
    if (rs?.test3_weekly_persistence) { const t = rs.test3_weekly_persistence, e = t.eval_W3_W4 || {}, m = t.models?.M2 || {}; add("Do this week's winners win next week?", `${int(e.n_eligible_W3_W4)} wallets, four weeks of fills, model trained on weeks 1 to 3`, `model AUC ${m.auc?.toFixed(2)} (0.5 is a coin flip); top tenth green next week ${pct(e.top_green_rate)} vs ${pct(e.all_green_rate)} for everyone`, !!t.pass, "docs/research-sources-results.md"); }
    const mb = D.meter?.backtest; if (mb?.holdout) { const h = mb.holdout, pr = mb.pass_rule || {}; add("The meter (BUY, SELL or WAIT)", `inputs with history, ${esc((mb.period || []).join(" to "))}, holdout from ${esc(mb.holdout_from)}, costs included`, `holdout ${h.trades} trades, hit rate ${pct(h.hit_rate)}, ${h.expectancy_R?.toFixed(3)}R per trade; reality-check p ${mb.reality_check_p?.toFixed(2)}`, Object.values(pr).every(Boolean), "docs/meter.md"); }
    const ev = D.edge_v3; if (ev?.holdout) { const [k, h] = Object.entries(ev.holdout)[0] || []; add("Edge v3: liquidation flushes, funding, herd exits", `${ev.n_trials} variants on HYPE and SOL, picked on 18 Dec 2025 to 31 Jul 2026, holdout 1 Aug to 17 Nov 2026 run once, costs included`, h ? `${ev.n_trials} tried, 0 passed. Best pick ${esc(k)} on holdout: ${h.trades} trades, hit rate ${pct(h.hit)}, ${h.mean_R?.toFixed(2)}R per trade, p ${h.p?.toFixed(3)}` : "no pick", !!(h && h.pass), "docs/edge-v3.md"); }
    if (D.hf_models) { const h = D.hf_models; add("Forecasting models from Hugging Face", Object.values(h.models).filter((m) => !/skipped/.test(m)).map((m) => m.split(" ")[0]).join(", ") + ", zero-shot, 4-hour horizon", `fresh data reality-check p ${h.reality_check?.FRESH?.p ?? "–"}`, !notShown(h.verdict), "docs/hf-models-results.md"); }
    const waiting = [];
    if (D.ofx_forward) waiting.push(["Fading taker flow", D.ofx_forward.evaluate_at_unix]);
    if (D.feat_forward) waiting.push(["New signal sources", D.feat_forward.evaluate_at_unix]);
    const passed = rows.filter((r) => r.pass).length;
    const body = rows.map((r) => tr([`${esc(r.name)}<span class="sub">${r.what}</span>`, r.result, `<span class="tag ${r.pass ? "pass" : "fail"}">${r.pass ? "passed" : "no edge"}</span>`, `<a class="nw" href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/${r.doc}">Write-up</a>`]));
    for (const [n, t] of waiting) body.push(tr([`${esc(n)}<span class="sub">forward test, rule fixed in advance</span>`, `collecting; read once on ${t ? new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "the set date"}`, `<span class="tag wait">waiting</span>`, ""]));
    el.innerHTML = `<div class="sheet reveal"><p class="verdict">${passed ? `${passed} of ${rows.length} tests passed.` : `<em>None</em> of the ${rows.length} completed tests has shown an edge.`} The traders are profitable; copying them has not been.</p>
      <p>Each test fixes its pass rule before it sees the test data: positive after costs, enough trades, and better than random entries (reality check, p below 0.05). Results that look good in one window and fail the next are listed as failures.</p>
      ${table("<b>Every test, latest result.</b> Read from the result files on each page load.", ["Test", "Result", "Verdict", ""], body)}</div>`;
    FX.watch(el);
    el.removeAttribute("aria-busy");
  } catch (e) { fail(el, e); }
}

/* ---------- 6. Method ---------- */
const SRC = { "hf:hub": "Hugging Face datasets, all Hyperliquid repos scanned", "hf:reservoir": "Hydromancer Reservoir fills on Hugging Face", trades: "Live public trade feed", leaderboard: "Hyperliquid leaderboard", "hf:account_values": "Daily account values on Hugging Face", vault_leader: "Vault leaders", explorer: "Block explorer", "social:github": "Addresses posted on GitHub", vault_depositor: "Vault depositors", "social:leaderboard-name": "Leaderboard display names", "social:telegram": "Public Telegram posts", hypurrscan: "Hypurrscan labels" };
async function renderMethod() {
  const el = $("method-body");
  try {
    const u = await get("universe");
    const src = Object.entries(u.by_source || {}).filter(([k]) => !/^lb:/.test(k)).sort((a, b) => b[1] - a[1]);
    const main = src.filter(([k]) => SRC[k]), rest = src.filter(([k]) => !SRC[k]);
    const rows = main.map(([k, v]) => tr([SRC[k], R(int(v))]));
    if (rest.length) rows.push(tr([`Other public sites and posts<span class="sub">${[...new Set(rest.map(([k]) => esc(k.replace(/^(web|social):/, "").replace("_", " "))))].join(", ")}</span>`, R(int(rest.reduce((a, [, v]) => a + v, 0)))]));
    el.innerHTML = `<div class="sheet reveal"><div class="split"><div>
      <h3>How a wallet becomes a "real trader"</h3>
      <p>Every address that has traded on Hyperliquid is collected from the sources in the table. Each one goes through the same checks in order: a minimum account size, a month-profit screen, then a fill-by-fill check that drops wash trading, market makers, hedgers, bots and one-off wins, and keeps wallets that made money after fees across both halves of the window. Wallets that pass every strict check are <b>verified</b>; those that pass a scored model of the same checks are <b>probable</b>. Account size never adds weight.</p>
      <h3>What this cannot tell you</h3>
      <p>The fill files cover a fixed 30-day window and do not include funding. Picking wallets by past profit guarantees that past profit looks good. Positions are read every 10 to 15 minutes, so fast scalps are missed. A wallet's name is shown only when its owner has linked it publicly, and even then ownership is not verified here.</p>
      <p class="note">Long write-ups: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/fastscan.md">the screen</a>, <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/profitability-study.md">profitability study</a>, <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/hf-sources.md">Hugging Face sources</a>, <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/related-work.md">related work</a>.</p>
      </div><div>${table(`<b>Where the addresses come from.</b> One address can appear in several sources. Total distinct: ${int(u.total)}.`, ["Source", ">Addresses"], rows)}</div></div></div>`;
    FX.watch(el);
    el.removeAttribute("aria-busy");
  } catch (e) { fail(el, e); }
}

/* ---------- 4. Public wallets ---------- */
const KIND = { person: "Trader", org_fund: "Fund", org_mm: "Market maker", org_protocol: "Protocol" };
function pwCard(w) {
  const pos = ["HYPE", "SOL"].map((c) => { const p = w.positions?.[c]; return p ? `<span>${c}</span><span class="${p.side === "short" ? "side-s" : "side-l"}">${p.side} ${usd(p.position_value)} at ${p.entry}</span><span>${usd(p.unrealized_pnl, true)}</span>` : `<span>${c}</span><span class="note">no position</span><span></span>`; }).join("");
  return `<article class="pw tilt reveal" data-kind="${esc(w.kind)}"><h4>${esc(w.handle)} <small>${KIND[w.kind] || esc(w.kind)}</small></h4>
    <p class="addr"><span class="mono">${esc(w.a)}</span> · <a href="${esc(w.source_url)}" rel="noopener">${esc(w.confidence || "source")}</a></p>
    <div class="pos">${pos}</div>
    <div class="meta"><span>Account ${usd(w.equity)}</span><span>30d ${usd(w.pnl_30d_after_fees ?? w.pnl_30d_lb, true)}</span>${w.win_rate != null ? `<span>win ${pct(w.win_rate, 0)}</span>` : ""}${w.real_trader_tier ? `<span>${esc(w.real_trader_tier)} real trader</span>` : ""}</div></article>`;
}
async function renderPublic() {
  const el = $("public-body");
  try {
    const d = await get("public_wallets"), rows = d.rows || [];
    const people = rows.filter((r) => r.kind === "person").length, holding = rows.filter((r) => r.positions && Object.keys(r.positions).length).length;
    const kinds = [["all", "All"], ["person", "Traders"], ["org_fund", "Funds"], ["org_mm", "Market makers"], ["org_protocol", "Protocols"]].filter(([k]) => k === "all" || rows.some((r) => r.kind === k));
    el.innerHTML = `<div class="filters" role="group" aria-label="Filter public wallets">${kinds.map(([k, n], i) => `<button type="button" data-k="${k}" aria-pressed="${i === 0}">${n}</button>`).join("")}</div>
      <div class="cards3">${rows.map(pwCard).join("")}</div>
      <p class="sec-foot">${rows.length} wallets: ${people} named traders and ${rows.length - people} firms, funds and protocols; ${holding} hold HYPE or SOL right now. ${esc(d.note || "")} Names and figures updated ${esc(d.updated_ist || "")}${d.positions_updated_ist ? `; positions and account values read ${esc(d.positions_updated_ist)}` : ""}. Write-up: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/public-wallets.md">public wallets</a>.</p>`;
    el.removeAttribute("aria-busy");
    el.querySelectorAll(".filters button").forEach((b) => b.addEventListener("click", () => {
      el.querySelectorAll(".filters button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      el.querySelectorAll(".pw").forEach((c) => { c.hidden = !(b.dataset.k === "all" || c.dataset.kind === b.dataset.k); });
    }));
    FX.watch(el);
  } catch (e) { fail(el, e); }
}

/* ---------- motion: reveal, counters, gauges, tilt, contents spy ---------- */
const FX = (() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(pointer: fine)").matches;
  const settle = (el) => {
    el.classList.add("in");
    el.querySelectorAll(".needle[data-rot]").forEach((n) => { n.style.transform = `rotate(${n.dataset.rot}deg)`; });
    el.querySelectorAll(".arc-fill[data-off]").forEach((a) => { a.style.strokeDashoffset = a.dataset.off; });
  };
  const io = "IntersectionObserver" in window && !reduce ? new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { io.unobserve(e.target); requestAnimationFrame(() => settle(e.target)); } }), { rootMargin: "0px 0px -8% 0px" }) : null;
  const tilt = (el) => {
    if (reduce || !fine || el.dataset.t) return; el.dataset.t = 1;
    let raf = 0;
    el.addEventListener("pointermove", (e) => { const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
      cancelAnimationFrame(raf); raf = requestAnimationFrame(() => { el.classList.add("hot"); el.style.setProperty("--ry", `${(x * 7).toFixed(2)}deg`); el.style.setProperty("--rx", `${(-y * 5).toFixed(2)}deg`); }); });
    el.addEventListener("pointerleave", () => { cancelAnimationFrame(raf); el.classList.remove("hot"); el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); });
  };
  const watch = (root = document) => {
    root.querySelectorAll(".reveal:not(.in)").forEach((el) => (io ? io.observe(el) : settle(el)));
    root.querySelectorAll(".tilt").forEach(tilt);
  };
  const count = (el, to) => {
    if (!el || to == null) return;
    if (reduce) { el.textContent = int(to); return; }
    const t0 = performance.now(), dur = 1800, from = +(el.dataset.at || 0);
    const step = (t) => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = int(from + (to - from) * e); if (k < 1) requestAnimationFrame(step); else el.dataset.at = to; };
    requestAnimationFrame(step);
  };
  return { watch, count, reduce };
})();
window.FX = FX;

function dockSpy() {
  const links = [...document.querySelectorAll(".dock a")];
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === `#${e.target.id}`)); }), { rootMargin: "-35% 0px -60% 0px" });
  document.querySelectorAll("main .sec").forEach((s) => io.observe(s));
  // the Meter section is filled by its own script; show its link once it has content
  const m = $("meter"), ml = document.querySelector(".meterlink");
  // it renders onto the dark stage, so its body goes on a paper sheet; its own heading gives way to the fold's summary
  const check = () => {
    const on = m && m.children.length > 0; if (m) m.hidden = !on; if (ml) ml.hidden = !on;
    if (!on) return;
    const head = m.querySelector(":scope > .sec-head"), n = head && head.querySelector(".sec-n");
    if (head) head.hidden = true;   // the fold's summary carries the heading
    const loose = [...m.children].filter((c) => c !== head && !c.classList.contains("mt-sheet"));
    if (!loose.length) return;
    let sheet = m.querySelector(":scope > .mt-sheet");
    if (!sheet) { sheet = document.createElement("div"); sheet.className = "sheet mt-sheet"; m.appendChild(sheet); }
    loose.forEach((c) => sheet.appendChild(c));
  };
  if (m) { check(); new MutationObserver(check).observe(m, { childList: true }); }
}

function notebookFold() {
  const p = $("nbp"), b = $("nb-open"); if (!p || !b) return;
  b.addEventListener("click", () => {
    const open = p.classList.toggle("clip") === false;
    b.setAttribute("aria-expanded", String(open)); b.textContent = open ? "Fold the panel back" : "Unfold the whole panel";
    if (!open) p.closest(".sheet").scrollIntoView({ behavior: FX.reduce ? "auto" : "smooth", block: "start" });
  });
}

// links to a folded section open it first
function openFolds() {
  const open = (id) => { const el = id && document.getElementById(id); const d = el && (el.matches("details") ? el : el.querySelector(":scope > details.fold") || el.closest("details.fold")); if (d && !d.open) d.open = true; };
  document.addEventListener("click", (e) => { const a = e.target.closest('a[href^="#"]'); if (a) open(a.getAttribute("href").slice(1)); });
  addEventListener("hashchange", () => open(location.hash.slice(1)));
  if (location.hash) open(location.hash.slice(1));
}

FX.watch(); notebookFold(); openFolds();
renderNow(); renderUse(); renderTraders(); renderPublic(); renderTests(); renderMethod(); dockSpy();
