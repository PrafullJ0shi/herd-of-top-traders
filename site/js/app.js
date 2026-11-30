import { C, underline, circle, highlighter, hand } from "./scribble.js";
import { pointer, comb, lineChart, ladder, flow } from "./charts.js";
import { makeKit } from "./edge.js";
import { initMemes } from "./memes.js";

const $ = (s, r = document) => r.querySelector(s);
const COINS = ["HYPE", "SOL"];
const TFS = ["30m", "1h", "4h", "1d"];
const WIN = [["now", "now"], ["30m", "30m ago"], ["60m", "1h ago"], ["240m", "4h ago"]];

/* ---------- formatting ---------- */
const nf = (n, d = 2) => (n == null || Number.isNaN(n) ? "–" : Number(n).toFixed(d));
const pct = (n, d = 1) => (n == null ? "–" : `${n < 0 ? "−" : n > 0 ? "+" : ""}${Math.abs(n * 100).toFixed(d)}%`);
const pct0 = (n, d = 1) => (n == null ? "–" : `${(n * 100).toFixed(d)}%`);
function usd(n) {
  if (n == null) return "–";
  const a = Math.abs(n), s = n < 0 ? "−" : "";
  if (a >= 1e9) return `${s}$${(a / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `${s}$${(a / 1e3).toFixed(0)}k`;
  return `${s}$${a.toFixed(0)}`;
}
const d100 = (ret) => (ret == null ? "–" : `$${(100 * (1 + ret)).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const dol = (n, d = 2) => (n == null ? "–" : `${n < 0 ? "−" : ""}$${Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}`);
const sdol = (n, d = 2) => (n == null ? "–" : `${n > 0 ? "+" : ""}${dol(n, d)}`);
const sgnUsd = (n) => (n == null ? "–" : (n > 0 ? "+" : "") + usd(n));
const cls = (n) => (n > 0 ? "num-g" : n < 0 ? "num-r" : "");
const fmtPx = (p) => (p == null ? "–" : p >= 100 ? p.toFixed(2) : p.toFixed(3));
function istStamp(unix) {
  const d = new Date(unix * 1000);
  return d.toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true }) + " IST (UTC+5:30)";
}
const dayStamp = (ms) => new Date(ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });

/* ---------- state labels ---------- */
const VERDICT = {
  LONG: { big: ["v-long", "green", "APE LONG"], sub: ["s-long", "green", "the whales are fucking bidding"], word: "LONG" },
  SHORT: { big: ["v-short", "red", "SHORT IT"], sub: ["s-short", "red", "the top wallets are dumping"], word: "SHORT" },
  NEUTRAL: { big: ["v-neutral", "blue", "SIT ON YOUR HANDS"], sub: ["s-neutral", "blue", "the herd can't make up its shit"], word: "NO TRADE" },
  THIN: { big: ["v-thin", "ink", "NOBODY'S HOME"], sub: ["s-thin", "ink", "too few top wallets to call it"], word: "NO TRADE" },
};
const BT_VERDICT = {
  notprof: ["bt-notprof", "red", "NOT PROFITABLE", "bt-notprof-s", "red", "this herd is cooked"],
  thin: ["bt-thin", "green", "PROFITABLE ON PAPER", "bt-thin-s", "ink", "tiny sample, don't go ape on it"],
  mixed: ["bt-mixed", "blue", "MIXED BAG", "bt-mixed-s", "blue", "some timeframes print, some get rekt"],
  prof: ["bt-prof", "green", "PROFITABLE", "bt-prof-s", "green", "held up out of sample, still no promises"],
};
const WORD = { cooked: ["w-cooked", "red", "cooked"], rekt: ["w-rekt", "red", "rekt"], alive: ["w-alive", "green", "alive"], printed: ["w-printed", "green", "printed"], thin: ["w-thin", "blue", "too thin to say"], none: ["w-none", "ink", "no trades"] };
const H = (id, col, alt, c = "") => hand(id, col, alt, c);
const heading = (lvl, id, alt, col = "ink", seed = 1) => `<h${lvl} class="hh">${H(id, col, alt)}${underline(300, 12, C.blue, seed)}</h${lvl}>`;

const JSON_CACHE = new Map();
function getJSON(path) {                           // memoised: every file is fetched once, and boot starts them all in parallel
  if (!JSON_CACHE.has(path)) {
    JSON_CACHE.set(path, fetch(path, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${path} ${r.status}`); return r.json(); }));
  }
  return JSON_CACHE.get(path);
}
for (const f of ["herd", "history", "edge", "backtest", "backtest_uncapped", "final_backtest", "calls", "grades", "call_status", "liquidity", "herd_versions", "frozen_rules", "track_backtest", "universe", "winners", "public_traders", "audit", "census_all", "viz", "flags", "fastbt", "fastbt_ideas", "wf_results", "wf_hf2", "ofx_forward", "feat_forward", "cand_wf", "signals_now", "signal_log", "profitability_study", "trader_pnl", "profit_ideas", "hf_models"]) getJSON(`data/${f}.json`).catch(() => null);

/* ---------- tabs ---------- */
function initTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (name, push = true) => {
    for (const t of tabs) {
      const on = t.dataset.tab === name;
      t.setAttribute("aria-selected", on);
      t.tabIndex = on ? 0 : -1;
      $(`#${t.dataset.tab}`).hidden = !on;
    }
    if (push) { history.replaceState(null, "", `#${name}`); document.dispatchEvent(new CustomEvent("herd:tab", { detail: name })); }
  };
  for (const t of tabs) {
    t.addEventListener("click", () => show(t.dataset.tab));
    t.addEventListener("keydown", (e) => {
      const i = tabs.indexOf(t);
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); show(n.dataset.tab); }
    });
  }
  show(tabs.some((t) => t.dataset.tab === location.hash.slice(1)) ? location.hash.slice(1) : "live", false);
}

/* ---------- LIVE ---------- */
function errorBlock(msg) {
  return `<div class="err">${H("err", "red", "The data fetch got rekt")}<p>${msg}</p>${H("err-s", "ink", "Reload, or open an issue", "")}</div>`;
}

function liveColumn(coin, a, hist) {
  const w = a.windows.now, v = VERDICT[w.verdict] || VERDICT.THIN;
  const mk = a.market;
  const p = w.p_long;
  const pnum = p == null ? "–" : p.toFixed(2);
  let html = `<div class="col" data-coin="${coin}">`;
  html += `<div class="coinhead">${H(`coin-${coin.toLowerCase()}`, "blue", coin)}<span class="px">${fmtPx(mk.mark)}</span><span class="sub">hourly funding ${pct(mk.funding_hourly, 4)} · open interest ${usd(mk.open_interest * mk.mark)}</span></div>`;
  html += `<div class="verdict">${H(...v.big)}<div class="line">${H(...v.sub)}</div></div>`;
  html += `<div class="pfig"><div class="pnum">${highlighter(180, 72, coin === "HYPE" ? 5 : 9)}<span>${pnum}</span></div>
    <div class="pint"><b>weighted P(long)</b><br>${p == null ? "no voters" : `95% interval ${nf(w.ci_low)} – ${nf(w.ci_high)}`}<br>${w.n_voters} voters: ${w.n_long} long, ${w.n_short} short</div></div>`;
  html += `<figure>${pointer({ p, lo: w.ci_low, hi: w.ci_high, title: `${coin} herd P(long) scale` })}<figcaption>Fig. ${coin === "HYPE" ? 1 : 3}. Where the weighted P(long) sits against the 0.40 and 0.60 thresholds. Blue bar is the 95% bootstrap interval.</figcaption></figure>`;
  html += `<figure>${comb({ positions: a.positions, title: `${coin} herd comb` })}<figcaption>Fig. ${coin === "HYPE" ? 2 : 4}. The herd comb. One crayon tick per top-500 wallet holding ${coin} right now; up is long, down is short, length is the wallet's weight.</figcaption></figure>`;
  /* Table L */
  let rows = "";
  for (const [k, lab] of WIN) {
    const x = a.windows[k];
    rows += `<tr${k === "now" ? "" : ""}><td>${lab}</td><td>${nf(x.p_long)}</td><td>${x.n_long} / ${x.n_short}</td><td class="${cls(x.net_ntl)}">${sgnUsd(x.net_ntl)}</td><td>${fmtPx(x.price)}</td><td class="${cls(x.net_bought)}">${x.net_bought == null ? "–" : sgnUsd(x.net_bought)}</td></tr>`;
  }
  html += `<div class="t-wrap"><table><caption class="sr">Table L, ${coin}</caption><thead><tr><th>When</th><th>P(long)</th><th>Long / short</th><th>Net position</th><th>Price</th><th>Herd traded since</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table L${coin === "HYPE" ? "1" : "2"}. Same weights each row, so the rows differ only by who held what then. "Herd traded since" is the net position change since that time, valued at the current mark; positive means net buying.</p>`;
  /* Table F */
  let frows = "";
  for (const [k, lab] of WIN.slice(1)) {
    const x = a.windows[k], f = x.flows || {}, fn = x.flow_notional || {};
    frows += `<tr><td>last ${lab.replace(" ago", "")}</td>` + ["opened", "added", "trimmed", "closed", "flipped"].map((q) => `<td>${f[q] ?? 0}<span class="cap"> ${f[q] ? usd(fn[q]) : ""}</span></td>`).join("") + "</tr>";
  }
  html += `<div class="t-wrap"><table><caption class="sr">Table F, ${coin}</caption><thead><tr><th>Window</th><th>Opened</th><th>Added</th><th>Trimmed</th><th>Closed</th><th>Flipped</th></tr></thead><tbody>${frows}</tbody></table></div>
    <p class="cap">Table F${coin === "HYPE" ? "1" : "2"}. What the wallets did: counts, with the notional that moved. Rebuilt from public fills.${a.windows["240m"].unknown_wallets ? ` ${a.windows["240m"].unknown_wallets} wallets had unreadable fills and are left out of the older rows.` : ""}</p>`;
  /* history */
  const pts = hist.map((r) => [r.t, r[coin] && r[coin].p]).filter((q) => q[1] != null);
  html += `<div class="block rule-top" style="margin-bottom:0">${heading(3, "h-moved", "How the herd moved", "ink", coin === "HYPE" ? 3 : 4)}`;
  if (pts.length >= 3) {
    html += `<figure>${lineChart({ series: [{ pts, color: C.blue, label: "P(long)", w: 3 }], title: `${coin} P(long) history`, desc: `Weighted P(long) for ${coin} at each half-hourly refresh.`, ymin: 0, ymax: 1, yfmt: (v) => v.toFixed(1), xfmt: (t) => new Date(t * 1000).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }), hlines: [{ v: 0.6, label: "0.60 long", color: C.green }, { v: 0.4, label: "0.40 short", color: C.red }], h: 200 })}<figcaption>Fig. ${coin === "HYPE" ? 5 : 6}. P(long) at each refresh since this repo started recording (IST labels).</figcaption></figure>`;
  } else html += `<p class="cap">Nothing to plot yet. A point is added every 30 minutes, and the chart appears after three.</p>`;
  html += "</div></div>";
  return html;
}

function callLedger(d, bt) {
  let rows = "";
  for (const coin of COINS) {
    const a = d.assets[coin], w = a.windows.now, v = VERDICT[w.verdict] || VERDICT.THIN;
    const shift = w.p_long != null && a.windows["60m"].p_long != null ? w.p_long - a.windows["60m"].p_long : null;
    const mom = shift == null ? "no 1h comparison" : `${shift >= 0 ? "+" : "−"}${Math.abs(shift).toFixed(2)} vs 1h ago, ${Math.abs(shift) < 0.02 ? "flat" : shift > 0 ? "leaning more long" : "leaning more short"}`;
    rows += `<tr><td>${coin}</td><td>${H(...v.big, "")}</td><td>${nf(w.p_long)} (${nf(w.ci_low)} – ${nf(w.ci_high)})</td><td>${w.n_voters}</td><td>${mom}</td></tr>`;
  }
  return rows;
}

function planBlock(d) {
  if (!d.plan) return "";
  const pl = d.plan;
  let html = `<table><caption class="sr">Table C2, a $100 trade right now</caption><thead><tr><th>Coin</th><th>Call</th><th>Bars</th><th>Entry</th><th>Size</th><th>Stop (risk)</th><th>Targets (payout)</th><th>Liquidation</th></tr></thead><tbody>`;
  for (const coin of COINS) {
    const p = pl[coin];
    if (!p) continue;
    for (const tf of ["30m", "1h", "4h"]) {
      const r = p[tf];
      if (!r) continue;
      const no = p.call === "NO TRADE";
      const tps = r.tps.map((x) => `${fmtPx(x.px)} <span class="cap">${sdol(x.usd)}</span>`).join("<br>") || "trailing stop only";
      html += `<tr><td>${coin}</td><td>${p.call}</td><td>${tf}</td><td>${fmtPx(p.entry)}</td><td>${no ? "–" : `${dol(pl._notional, 0)} = ${p.size_coin.toFixed(coin === "SOL" ? 3 : 2)} ${coin}`}</td><td class="num-r">${no ? "–" : `${fmtPx(r.sl)} <span class="cap">${sdol(-r.risk_usd)}</span>`}</td><td class="num-g">${no ? "–" : tps}</td><td>${no ? "–" : fmtPx(r.liq)}</td></tr>`;
    }
  }
  return html + `</tbody></table><p class="cap">Table C2. What the backtested rules would set right now on a ${dol(pl._account, 0)} account at 10× (${dol(pl._notional, 0)} notional) if the call were taken at the mark, exit model "${pl._label}". Risk and payouts are before fees; a round trip costs about ${dol(pl._fee_round_trip_usd)} in taker fees. R is 1.0 × ATR(14) of the timeframe, floored at 0.4% and capped at 60% of the liquidation distance. "NO TRADE" rows show the entry only. Not financial advice.</p>`;
}

function calibTable(bt) {
  if (!bt || !bt.calibration) return "";
  let rows = "";
  for (const coin of COINS) {
    for (const hz of ["30m", "60m", "240m"]) {
      const c = bt.calibration[coin][hz];
      for (const k of ["LONG", "SHORT", "NEUTRAL", "ALL"]) {
        const x = c[k];
        rows += `<tr${k === "LONG" && hz === "30m" ? ' class="sep"' : ""}><td>${coin}</td><td>${hz === "60m" ? "1h" : hz === "240m" ? "4h" : hz}</td><td>${k === "ALL" ? "any reading" : k.toLowerCase()}</td><td>${x.n}</td><td>${x.n_indep}</td><td>${x.up_rate == null ? "–" : pct0(x.up_rate, 0)}</td><td class="${cls(x.mean_ret)}">${x.mean_ret == null ? "–" : pct(x.mean_ret, 2)}</td></tr>`;
      }
    }
  }
  return `<div class="t-wrap"><table><caption class="sr">Table C1, calibration</caption><thead><tr><th>Coin</th><th>Horizon</th><th>Herd reading</th><th>Samples</th><th>Independent</th><th>Price up after</th><th>Mean move</th></tr></thead><tbody>${rows}</tbody></table></div>
  <p class="cap">Table C1. From the reconstructed history (${dayStamp(bt.window.from_ms)} to ${dayStamp(bt.window.to_ms)}): how often price was higher a horizon later, given the herd reading at that moment. Samples are every 15 minutes and overlap, so "independent" divides by the horizon. This is a measurement, not a promise.</p>`;
}

let COHORT_CHOICE = null;
const CALLS = { status: null, calls: null, grades: null, liq: null, hv: null };
const usd2 = (v) => (v == null ? "–" : `${v < 0 ? "-" : ""}$${Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const px4 = (v) => (v == null ? "–" : v >= 100 ? v.toFixed(2) : v >= 1 ? v.toFixed(3) : v.toFixed(5));
const LIVE = { px: {}, src: "", at: 0 };
async function loadLivePrices(herd) {
  const out = {};
  try {
    const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 4000);
    const r = await fetch("https://api.hyperliquid.xyz/info", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ type: "allMids" }), signal: ctl.signal });
    clearTimeout(to);
    if (r.ok) { const m = await r.json(); for (const k of COINS) if (m[k]) out[k] = Number(m[k]); LIVE.src = "Hyperliquid allMids, just now"; }
  } catch (e) { /* offline or blocked: fall back to the last sweep */ }
  for (const k of COINS) if (out[k] == null && herd && herd.assets && herd.assets[k]) { out[k] = herd.assets[k].market.mark; LIVE.src = `last sweep, ${herd.built_at_ist || ""}`; }
  LIVE.px = out; LIVE.at = Date.now();
}
const istShort = (ms) => new Date(ms).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }).replace(" am", " am").replace(" pm", " pm") + " IST";
const gradeOf = (c) => (CALLS.grades && ((CALLS.grades.final || {})[c.id] || (CALLS.grades.open || {})[c.id])) || { phase: "waiting", status: "open" };
const phaseOf = (c) => { const g = gradeOf(c); return g.final ? "closed" : (g.phase || "waiting"); };
const PHASE_CHIP = { waiting: ["Waiting for entry", "c-wait"], open: ["Open", "c-open"], tp1_be: ["TP1 hit, stop at breakeven", "c-open"], closed: ["Closed", "c-closed"] };

function liqMap(c, ctx) {
  const lv = ctx.levels || {}, px = LIVE.px[c.coin] || lv.price || c.entry;
  const rows = [];
  const add = (p, label, kind) => { if (p) rows.push({ p: Number(p), label, kind }); };
  for (const q of (ctx.pools || [])) if (q.kind !== "wall") add(q.px, q.label.replace(/ \(.*\)/, ""), q.kind);
  add(px, `price ${px4(px)}`, "price");
  if (c.entry) { add(c.entry, "your limit", "call"); add(c.sl, "stop", "call"); add(c.tp1, "TP1", "call"); if (c.tp2) add(c.tp2, "TP2", "call"); }
  const e = (lv.ema || {})["4h"] || {};
  if (e["200"]) add(e["200"], "4h EMA 200", "ema"); if (e["50"]) add(e["50"], "4h EMA 50", "ema");
  const span = Math.abs(c.entry - c.sl) || px * 0.03, wlo = Math.min(c.sl, px) - 0.6 * span, whi = Math.max(c.tp1, px) + 0.6 * span;
  for (let i = rows.length - 1; i >= 0; i--) if (rows[i].kind !== "call" && (rows[i].p < wlo || rows[i].p > whi)) rows.splice(i, 1);   // only what is near the trade
  if (c.tp2 && (c.tp2 > whi || c.tp2 < wlo)) { const k = rows.findIndex((r) => r.label === "TP2"); if (k >= 0) rows.splice(k, 1); }
  const ps = rows.map((r) => r.p).concat([px]); let lo = Math.min(...ps), hi = Math.max(...ps); const pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad;
  const W = 460, H = 270, X0 = 150, X1 = 330, Y = (p) => 14 + (hi - p) / (hi - lo) * (H - 28);
  rows.sort((a, b) => b.p - a.p);
  // spread the labels so they never overlap
  let last = -99; const lab = rows.map((r) => { let y = Y(r.p); if (y - last < 14) y = last + 14; last = y; return { ...r, ly: y, y: Y(r.p) }; });
  const col = (k) => (k === "call" ? C.blue : k === "liq" ? C.ink : "#7A7468");
  let g = `<line x1="${X0}" y1="10" x2="${X0}" y2="${H - 10}" stroke="#23201B" stroke-width="1.5"/>`;
  g += `<line x1="${X0 - 14}" y1="${Y(px)}" x2="${X1 + 14}" y2="${Y(px)}" stroke="#23201B" stroke-width="2.5"/>`;
  for (const r of lab) {
    const k = r.kind, cc = col(k), bold = k === "call";
    if (k === "price") { g += `<text x="${X1 + 26}" y="${r.ly + 4}" font-size="12" font-weight="700" fill="#23201B" font-family="IBM Plex Sans, sans-serif">${esc(r.label)}</text>`; continue; }
    g += `<line x1="${X0}" y1="${r.y}" x2="${X1}" y2="${r.y}" stroke="${cc}" stroke-width="${bold ? 2.4 : 1.2}" ${k === "stops" || k === "wall" ? 'stroke-dasharray="5 4"' : k === "ema" ? 'stroke-dasharray="2 3"' : ""}/>`;
    g += `<text x="${X0 - 8}" y="${r.ly + 4}" text-anchor="end" font-size="11" fill="${cc}" font-weight="${bold ? 600 : 400}" font-family="IBM Plex Sans, sans-serif">${esc(r.label)}</text>`;
    g += `<text x="${X1 + 26}" y="${r.ly + 4}" font-size="11" fill="${cc}" font-family="IBM Plex Mono, monospace">${px4(r.p)}</text>`;
  }
  return `<figure class="liqmap"><svg viewBox="0 0 ${W + 70} ${H}" width="100%" role="img" aria-label="${c.coin} liquidity map: pools, EMAs and the call levels around the price">${g}</svg>
    <figcaption class="cap">Liquidity map. Blue = this call. Dashed = where stops probably sit (prior-day and swing highs/lows, round numbers); solid dark = liquidation clusters of the wallets we track; dotted = EMAs. Context, not a signal.</figcaption></figure>`;
}

function whyBlock(c) {
  const ctx = c.context || (CALLS.liq && CALLS.liq.coins && CALLS.liq.coins[c.coin] ? { ...CALLS.liq.coins[c.coin], levels: CALLS.liq.coins[c.coin].levels, pools: CALLS.liq.coins[c.coin].pools, ema: null } : {});
  const bbc = c.rule === "BBC", fze = c.rule === "FZE", ev = c.evidence || {};
  const conf = c.confidence;
  const reasons = conf ? `<ul class="why">${conf.reasons.map((r) => `<li class="${r.ok ? "ok" : "no"}">${r.ok ? "✓" : "✗"} ${esc(r.text)}</li>`).join("")}</ul><p class="cap">${esc(conf.note)}</p>` : `<p class="cap">This earlier call was logged before the confidence checks were added, and calls are never edited.</p>`;
  const trap = ctx.trap && ctx.trap.flag ? `<p class="trap"><b>Trap risk.</b> ${esc(ctx.trap.why)}.</p>` : "";
  const signal = fze ? `Funding is stretched (z-score ${nf(c.why.funding_z, 2)} against its own last 30 days): ${c.side === "LONG" ? "shorts are paying longs, so fade the shorts" : "longs are paying shorts, so fade the longs"}, and price (${px4(c.why.bar_close)}) is ${c.side === "LONG" ? "above" : "below"} its 4h EMA 200 (${px4(c.why.ema200_4h)}), so this is with the trend.` : bbc ? `The last 4h bar closed ${nf(Math.abs(c.why.bar_body_atr), 1)} ATR ${c.side === "LONG" ? "up" : "down"} (open ${px4(c.why.bar_open)}, close ${px4(c.why.bar_close)}): continuation.`
    : `Funding ${nf(100 * c.why.funding_hourly, 4)}% an hour (${nf(100 * c.why.funding_pct, 0)}th percentile of its last 7 days) and the real-trader herd ${nf(100 * c.why.herd_p_long, 0)}% long with ${c.why.herd_voters} voters: both lean to the side that pays, so fade it.`;
  const exp = fze && ev.n ? `In the 2-year backtest (20 coins) this rule made ${ev.n} trades, ${nf(100 * ev.win, 0)}% winners, average ${nf(ev.mean_pnl_pct, 2)}% of the account per trade after fees, 95% interval ${nf(ev.ci95[0], 2)}% to ${nf(ev.ci95[1], 2)}%. It did not pass the reality check once every variant tried was counted, so this is a forward test, not a proven edge.` : ev.win_rate != null ? `In the backtest of this rule ${nf(100 * ev.win_rate, 0)}% of ${ev.n} trades closed in profit and the average trade made ${usd2(100 * ev.avg_trade_pct_of_account)} on $100 after fees. ${esc(ev.caveat || "")}` : "";
  return `<details class="why-d"><summary>Why this call</summary>
    <p><b>Signal.</b> ${esc(signal)}</p>${trap}
    <p><b>Confidence ${conf ? esc(conf.level) : ""}</b> ${conf ? `(${esc(conf.score)})` : ""}</p>${reasons}
    ${ctx.pools && ctx.pools.length ? liqMap(c, ctx) : ""}
    <p><b>Probability and expected ROI.</b> ${exp || "n/a"}</p>
    <p><b>Valid.</b> ${esc(c.validity)}</p><p><b>Invalidation.</b> ${esc(c.invalidation)}</p>
    <p><b>Frozen rule (${esc(c.rule_name || "Funding + herd fade")}).</b> ${esc(c.frozen_params || "Funding at the 10th/90th percentile of its last 7 days and the real-trader herd on the paying side: fade both. 1h ATR stop 3, TP1 2R, TP2 4R, 50/50, breakeven after TP1, 24h expiry, 2% risk, 10x.")}</p>
    <p class="cap">Call ${esc(c.id)}, logged ${esc(c.created_ist)}.${c.headline === false ? " Forward-test record only: the day's headline call for this coin was already taken." : ""}</p></details>`;
}

function callCard(c) {
  const bbc = !!c.rule && c.rule !== "FHF", d = c.side === "LONG" ? 1 : -1, ph = phaseOf(c), g = gradeOf(c), px = LIVE.px[c.coin];
  const verb = d > 0 ? "BUY" : "SELL";
  const action = ph === "waiting" ? `${verb} ${c.coin} (${c.side}): post-only limit at ${px4(c.entry)}, 10×`
    : ph === "open" ? `HOLD ${c.coin} ${c.side}: filled at ${px4(c.entry)}, stop ${px4(c.sl)}`
    : ph === "tp1_be" ? `HOLD the rest of ${c.coin} ${c.side}: TP1 hit, stop now at entry ${px4(c.entry)}`
    : `CLOSED: ${esc(STATUS_WORD[g.status] || g.status)}`;
  const [chipTxt, chipCls] = PHASE_CHIP[ph] || PHASE_CHIP.waiting;
  const chipFull = ph === "closed" ? `Closed: ${STATUS_WORD[g.status] || g.status}` : chipTxt;
  const conf = c.confidence ? c.confidence.level : null;
  // live price and P&L on $100
  let live = "";
  if (px != null) {
    const dist = (px / c.entry - 1) * 100;
    if (ph === "waiting") live = `Live ${px4(px)} (${dist >= 0 ? "+" : ""}${nf(dist, 2)}% from your limit). Not filled yet, so no P&amp;L.`;
    else if (ph === "open" || ph === "tp1_be") {
      const m = d * (px / c.entry - 1); const pnl = ph === "open" ? c.notional_usd * m : 0.5 * c.notional_usd * d * (c.tp1 / c.entry - 1) + 0.5 * c.notional_usd * m;
      live = `Live ${px4(px)}. Open P&amp;L on $100: <b class="${cls(pnl)}">${pnl >= 0 ? "+" : ""}${usd2(pnl)}</b> (${pnl >= 0 ? "+" : ""}${nf(pnl, 2)}%), before fees${ph === "tp1_be" ? ", including half already booked at TP1" : ""}.`;
    } else live = g.roi_usd != null ? `Final result on $100: <b class="${cls(g.roi_usd)}">${g.roi_usd >= 0 ? "+" : ""}${usd2(g.roi_usd)}</b> after fees.` : "";
  }
  const tp2 = !bbc && c.tp2;
  return `<div class="callcard ${d > 0 ? "long" : "short"}">
    <div class="action">${action}</div>
    <p class="chips"><span class="chip st ${chipCls}">${esc(chipFull)}</span>${conf ? `<span class="chip cf ${conf === "Strong" ? "c-strong" : "c-weak"}">${conf}</span>` : ""}<span class="chip rl">${c.rule === "FZE" ? "Rule C" : bbc ? "Rule B" : "Rule A"}</span>${c.context && c.context.trap && c.context.trap.flag ? '<span class="chip c-trap">Trap risk</span>' : ""}</p>
    <div class="lvls">
      <div class="lv"><span class="k">Limit entry</span><span class="n">${px4(c.entry)}</span><span class="s">post-only, ${usd2(c.notional_usd)} position, ${usd2(c.margin_usd)} margin</span></div>
      <div class="lv sl"><span class="k">Stop loss</span><span class="n">${px4(c.sl)}</span><span class="s">loses <b>${usd2(c.risk_usd)}</b> (${nf(100 * c.stop_pct, 1)}% away)</span></div>
      <div class="lv tp"><span class="k">${tp2 ? "TP1 (book 50%)" : "Target (book all)"}</span><span class="n">${px4(c.tp1)}</span><span class="s">+<b>${usd2(c.reward_tp1_usd)}</b></span></div>
      ${tp2 ? `<div class="lv tp"><span class="k">TP2 (book 50%)</span><span class="n">${px4(c.tp2)}</span><span class="s">+<b>${usd2(c.reward_tp2_usd)}</b></span></div>` : ""}
    </div>
    <p class="rr">Risk <b>${usd2(c.risk_usd)}</b>, reward up to <b>${usd2(c.reward_if_all_usd)}</b> on $100. R:R ${nf(c.rr, 1)}. Win chance ${c.probability_win != null ? nf(100 * c.probability_win, 0) + "%" : "n/a"}, expected ROI ${c.expected_roi_usd != null ? usd2(c.expected_roi_usd) : "n/a"} per trade after fees (backtest prior, not a forecast).</p>
    <p class="livep">${live}</p>
    <ol class="todo"><li><b>Place</b> a post-only (maker) ${d > 0 ? "buy" : "sell"} limit on ${c.coin} at <b>${px4(c.entry)}</b>, size <b>${usd2(c.notional_usd)}</b> (${usd2(c.margin_usd)} margin, 10× isolated). It must fill by <b>${istShort(c.entry_valid_until_ms)}</b>; if not, cancel it. Do not chase.</li>
      <li><b>Attach</b> reduce-only orders: stop at <b>${px4(c.sl)}</b> and ${tp2 ? `take-profit at <b>${px4(c.tp1)}</b> for 50% and <b>${px4(c.tp2)}</b> for the other 50%` : `take-profit at <b>${px4(c.tp1)}</b> for the whole position`}.</li>
      <li>${tp2 ? `<b>At TP1</b> half is booked: move the stop to your entry ${px4(c.entry)}.` : "<b>Walk away.</b> Nothing else to do."} If nothing has hit by <b>${istShort(c.expires_ms)}</b>, close it.</li></ol>
    <p class="cap how">On Hyperliquid: choose Limit, tick Post Only (never market), set price and size above, set leverage to 10× isolated, then add the reduce-only TP/SL in the order panel.</p>
    ${whyBlock(c)}
  </div>`;
}

function noCallCard(coin, st, bst, cst) {
  const lq = CALLS.liq && CALLS.liq.coins && CALLS.liq.coins[coin];
  const pl = lq ? lq.pools.slice(0, 6) : [];
  return `<div class="callcard flat"><div class="action none">NO TRADE TODAY</div>
    <p class="cap">${coin}: no setup clears the bar. Doing nothing is a position.</p>
    <details class="why-d"><summary>Why no trade</summary>
      <p><b>Rule A, funding + herd fade:</b> ${st ? esc(st.reason) : "The call checker has not run yet."}</p>
      ${bst ? `<p><b>Rule B, big-bar continuation:</b> ${esc(bst.reason)}</p>` : ""}${cst ? `<p><b>Rule C, funding fade with the EMA 200:</b> ${esc(cst.reason)}</p>` : ""}
      ${lq ? `<p class="cap">Pools around the price now: ${pl.map((q) => `${esc(q.label.replace(/ \(.*\)/, ""))} ${px4(q.px)}`).join("; ")}.</p>` : ""}</details></div>`;
}

function callsBlock(cs, calls, gr) {
  const today = Math.floor(Date.now() / 86400000);
  const isOpen = (c) => !(gr && gr.final && gr.final[c.id]);
  const rows = COINS.map((coin) => {
    const st = cs && cs.coins && cs.coins[coin];
    const all = calls ? calls.calls.filter((c) => c.coin === coin) : [];
    const shown = all.filter((c) => isOpen(c) || c.day_utc === today).sort((a, b) => (b.headline !== false) - (a.headline !== false) || a.created_ms - b.created_ms).slice(0, 1);
    const bst = cs && cs.rules && cs.rules.BBC && cs.rules.BBC[coin], cst = cs && cs.rules && cs.rules.FZE && cs.rules.FZE[coin];
    return `<div class="col"><div class="coinhead">${H(`coin-${coin.toLowerCase()}`, "blue", coin)}</div>${shown.length ? shown.map(callCard).join("") : noCallCard(coin, st, bst, cst)}</div>`;
  }).join("");
  return `<div class="block rule-top">${heading(2, "h-todaycall", "Call of the day", "ink", 70)}
    <p class="lede">One card per coin: LONG, SHORT or NO TRADE. At most one call a day per coin. Entries are always post-only limit orders at a fixed price with a fill-by time, never market orders. Every call is logged with its timestamp on the <a href="#track" data-go="track">Track Record</a> tab and graded from public candles; past calls are never edited.${cs && cs.updated_ist ? ` Checked ${esc(cs.updated_ist)}.` : ""}</p>
    <div class="cols">${rows}</div>
    <p class="cap">Price source: ${esc(LIVE.src || "n/a")}. None of the rules is a proven edge: after counting every variant tried, the reality checks are nowhere near significant. Treat a call as a small, defined-risk bet, not a sure thing. Not financial advice.</p></div>`;
}


const HR_GROUPS = [["Market-making bots", ["market_maker", "maker share", "fill rate"]], ["Other bots", ["API-like sizes", "no sleep gap", "bot"]], ["Hedgers", ["hedger"]], ["Wash trading", ["wash"]],
  ["One-hit wonders", ["one_hit"]], ["Not profitable or erratic", ["not_profitable", "inconsistent", "inflated"]], ["Too few trades", ["too_few_trades", "short_record"]], ["Deposit games", ["cash_flow"]]];
function funnelBlock(d) {
  const f = d.cohort && d.cohort.quality && d.cohort.quality.funnel_live;
  if (!f || !f.leaderboard_rows) return "";
  const n0 = f.leaderboard_rows, n1 = f.universe || f.after_filters, n2 = f.holding != null ? (f.real_holding != null ? f.real_holding : f.holding) : null, n3 = f.human_passed != null ? f.human_passed : null;
  if (n1 == null || n2 == null || n3 == null) return "";
  const hr = f.human_reasons || {};
  const groups = HR_GROUPS.map(([name, keys]) => [name, keys.reduce((a, k) => a + (hr[k] || 0), 0)]).filter((g) => g[1] > 0).sort((a, b) => b[1] - a[1]);
  const known = new Set(HR_GROUPS.flatMap((g) => g[1])); const other = Object.entries(hr).filter(([k]) => !known.has(k)).reduce((a, [, v]) => a + v, 0); if (other) groups.push(["Other", other]);
  const stages = [[n0, "on the leaderboard", "every ranked wallet"], [n1, "pass the basic screen", "profitable, sane turnover, $2k or more"], [n2, "hold HYPE or SOL right now", "only these can vote today"], [n3, "real human traders", "pass bot, hedger, wash tests"]];
  const W = 640, X0 = 8, BX = 240, BW = 300, lg = (v) => Math.log10(Math.max(v, 1)), mx = lg(n0);
  let g = "";
  stages.forEach(([v, a, b], i) => {
    const y = 18 + i * 54, w = Math.max(6, BW * lg(v) / mx), last = i === stages.length - 1;
    g += `<text x="${X0}" y="${y + 14}" font-size="13" font-weight="600" fill="#23201B" font-family="IBM Plex Sans, sans-serif">${esc(a)}</text><text x="${X0}" y="${y + 30}" font-size="11" fill="#7A7468" font-family="IBM Plex Sans, sans-serif">${esc(b)}</text>`;
    g += `<rect x="${BX}" y="${y}" width="${w}" height="30" fill="${last ? C.blue : "#23201B"}" ${last ? "" : 'opacity="0.82"'}/><text x="${BX + w + 8}" y="${y + 21}" font-size="20" font-weight="700" fill="${last ? C.blue : "#23201B"}" font-family="IBM Plex Mono, monospace">${v.toLocaleString()}</text>`;
  });
  const maxg = groups.length ? groups[0][1] : 1;
  const dropped = n2 - n3;
  let g2 = "";
  groups.forEach(([name, v], i) => { const y = 12 + i * 26, w = Math.max(3, 250 * v / maxg); g2 += `<text x="190" y="${y + 13}" text-anchor="end" font-size="12" fill="#23201B" font-family="IBM Plex Sans, sans-serif">${esc(name)}</text><rect x="198" y="${y}" width="${w}" height="16" fill="#7A7468"/><text x="${206 + w}" y="${y + 13}" font-size="12" fill="#23201B" font-family="IBM Plex Mono, monospace">${v}</text>`; });
  const H2 = 20 + groups.length * 26;
  const when = f.updated_unix ? istStamp(f.updated_unix) : "";
  return `<div class="block funnel"><p class="kicker">The funnel</p>
    <h2 class="fh">${n0.toLocaleString()} wallets scanned <span class="arr">→</span> only <span class="acc">${n3}</span> real traders</h2>
    <p class="degen">${n0.toLocaleString()} wallets walk in. ${n3} are people who can actually trade. The rest are bots farming rebates, hedgers, wash machines and lucky one-hit lottery tickets. Do not copy the leaderboard, copy the ${n3}.</p>
    <figure><svg viewBox="0 0 ${W} ${18 + stages.length * 54}" width="100%" role="img" aria-label="Funnel from ${n0} leaderboard wallets to ${n3} real human traders"><title>${n0} wallets to ${n3} real traders</title>${g}</svg>
      <figcaption class="cap">Bar length is on a log scale so the last stage stays visible. Real numbers from the latest sweep${when ? ` (${when})` : ""}.</figcaption></figure>
    <p class="cap"><b>Where the ${dropped.toLocaleString()} holders were dropped</b> (each wallet is dropped once, for its first failing test):</p>
    <figure><svg viewBox="0 0 520 ${H2}" width="100%" role="img" aria-label="Why wallets were dropped">${g2}</svg></figure>
    <p class="cap">Votes are weighted by trader quality (ROI consistency, win rate times payoff, drawdown control, number of good periods and the human screens), never by account or position size. A small floor only keeps out dust accounts. The filters are fixed; they are not loosened to make the number bigger. Not financial advice.</p></div>`;
}
const SRC_NAMES = {"leaderboard": "Hyperliquid leaderboard", "x": "X (Twitter) posts", "vault": "Vault leaders", "web:alphayou": "Web: AlphaYou list", "web:github": "Web: GitHub research list",
  "web:hydromancer": "Web: Hydromancer top 10", "web:underhyper": "Web: Underhyper top 100", "web:reddit": "Web: Reddit posts", "web:hypertide": "Web: Hypertide directory", "web:wangr": "Web: Wangr wallets of interest", "lb:allwindows": "Leaderboard, week + all-time (month not green)"};
function censusBlock(c) {
  if (!c || !c.real_humans && c.real_humans !== 0) return "";
  const pct = Math.min(100, 100 * c.real_humans / (c.target || 100)), lb = c.leaderboard || {};
  const srcRows = Object.entries(c.per_source || {}).map(([k, v]) => `<tr><td>${esc(SRC_NAMES[k] || k)}</td><td class="num">${(v.found || 0).toLocaleString()}</td><td class="num">${(v.screened || 0).toLocaleString()}</td><td class="num">${v.passed || 0}</td></tr>`).join("");
  const rows = (c.top || []).slice(0, 15).map((r, i) => `<tr><td>${i + 1}</td><td>${esc(r.a)}</td><td class="num">${r.roi == null ? "n/a" : (100 * r.roi).toFixed(0) + "%"}</td><td class="num">$${Math.round(r.pnl30d).toLocaleString()}</td><td class="num">${r.score.toFixed(2)}</td><td>${esc(SRC_NAMES[r.source] || r.source)}</td></tr>`).join("");
  return `<div class="block census"><p class="kicker">The hunt for 100 real traders</p>
    <h3 class="fh2">${c.real_humans} real traders found so far (target ${c.target})</h3>
    <div class="bar" role="img" aria-label="${c.real_humans} of ${c.target} real traders"><span style="width:${pct.toFixed(1)}%"></span></div>
    <p class="cap">Every source goes through the same fixed tests as the funnel above; nothing is loosened to hit ${c.target}. A wallet found twice counts once. ${c.from_new_sources_only} of them were found only through the new sources below. The leaderboard check has covered ${(lb.screened || 0).toLocaleString()} of ${(lb.universe || 0).toLocaleString()} wallets${lb.complete ? "" : " and is still running"}. ${c.updated_unix ? istStamp(c.updated_unix) : ""}.</p>
    <table class="rec"><thead><tr><th>Source</th><th class="num">Addresses found</th><th class="num">Screened</th><th class="num">Real traders</th></tr></thead><tbody>${srcRows}</tbody></table>
    ${rows ? `<table class="rec"><thead><tr><th>#</th><th>Wallet</th><th class="num">Month ROI</th><th class="num">30d PnL</th><th class="num">Quality</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table><p class="cap">Ranked by month ROI % (month PnL over average account value), not by size. Shortened public addresses.</p>` : ""}</div>`;
}
function universeBlock(u) {
  if (!u || !u.total) return "";
  const stages = [[u.total, "addresses tracked", "leaderboard, public trades, vaults, web, social, fill archives"], [u.stage_b_pass || 0, "cleared month-profit screen", "stage B or later, including wallets still in the fill-level queue"], [u.scored_pass || 0, "real traders, scored or strict", (u.probable_fastscan || 0).toLocaleString() + " probable and " + (u.real_humans_fastscan || u.strict_pass_screened || 0).toLocaleString() + " verified"], [u.real_humans_fastscan || u.strict_pass_screened || 0, "verified, strict checks", "the same human checks as the live herd"]];
  const lg = (v) => Math.log10(Math.max(v, 1)), mx = lg(u.total), BX = 240, BW = 300;
  let g = ""; stages.forEach(([v, a, b], i) => { const y = 14 + i * 54, w = Math.max(6, BW * lg(v) / mx), last = i === stages.length - 1;
    g += `<text x="8" y="${y + 14}" font-size="13" font-weight="600" fill="#23201B" font-family="IBM Plex Sans, sans-serif">${esc(a)}</text><text x="8" y="${y + 30}" font-size="11" fill="#7A7468" font-family="IBM Plex Sans, sans-serif">${esc(b)}</text><rect x="${BX}" y="${y}" width="${w}" height="30" fill="${last ? C.blue : "#23201B"}" ${last ? "" : 'opacity="0.82"'}/><text x="${BX + w + 8}" y="${y + 21}" font-size="20" font-weight="700" fill="${last ? C.blue : "#23201B"}" font-family="IBM Plex Mono, monospace">${v.toLocaleString()}</text>`; });
  const r = u.rates_per_min || {};
  return `<div class="block census"><p class="kicker">The whole universe</p><h3 class="fh2">${u.total.toLocaleString()} addresses tracked, ${u.scored_pass || 0} real traders (scored or strict), ${u.real_humans_fastscan || u.strict_pass_screened || 0} verified</h3>
    <figure><svg viewBox="0 0 640 ${14 + stages.length * 54}" width="100%" role="img" aria-label="Universe funnel"><title>Universe funnel</title>${g}</svg></figure>
    <p class="cap">${u.unscreened.toLocaleString()} addresses are still waiting for the first screen. ${(u.trade_feed_wallets || 0).toLocaleString()} distinct wallets have been seen in public trades and ${(u.explorer_wallets || 0).toLocaleString()} more submitting orders or transfers (explorer feed) since the collectors started. Scan speed, wallets per minute: first screen ${r.rate_A_per_min || "n/a"}, profit filter ${r.rate_B_per_min || "n/a"}, human checks ${r.rate_C_per_min || "n/a"}. ${u.updated_unix ? istStamp(u.updated_unix) : ""}. See <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/fastscan.md">how the scanner works</a>.</p></div>`;
}
function winnersBlock(w) {
  if (!w || !w.traits) return "";
  const t = w.traits, pc = (x) => Math.round(x * 100) + "%", usd = (x) => (x < 0 ? "-$" : "$") + Math.abs(Math.round(x)).toLocaleString();
  const rows = w.rules.map((r) => `<tr><td>${esc(r.cell.replace("|", " / ").replace(/_/g, " "))}</td><td class="num">${r.oos_fills}</td><td class="num">${pc(r.oos_win)}</td><td class="num ${r.oos_total_usd < 0 ? "num-r" : "num-g"}">${usd(r.oos_total_usd)}</td><td class="num">${r.oos_sharpe.toFixed(2)}</td></tr>`).join("");
  return `<div class="block census"><p class="kicker">How the winners trade</p><h3 class="fh2">${t.traders} verified traders, ${t.episodes.toLocaleString()} round trips</h3>
    <p class="cap">Median hold ${Math.round(t.median_hold_h_median_trader)} hours; ${pc(t.hold_lt_1h)} of trades under an hour, ${pc(t.hold_ge_24h)} a day or more. Win rate ${pc(t.win_rate_pooled)}, average win ${t.avg_win_pct.toFixed(1)}% against average loss ${Math.abs(t.avg_loss_pct).toFixed(1)}%. They mostly take liquidity: the median trader opens ${pc(t.maker_entry_share_median_trader)} of volume with resting orders, and ${pc(t.scale_in_share)} of trades are built in several fills.</p>
    <figure><img src="winners-lift.svg" alt="Share of the winners' entries with each condition against all hours" style="width:100%;height:auto"></figure>
    <p class="cap">Three conditions repeat across traders: price stretched from its EMA20, a 24h move against the trade, funding against the trade. Turned into three fixed rules and run on two years of HYPE and SOL before the study window (post-only limit entry, one trade a day, $100 at 10x, fees, slippage, funding):</p>
    <table class="tbl"><thead><tr><th>Rule</th><th class="num">Fills</th><th class="num">Win</th><th class="num">Net</th><th class="num">Sharpe</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="cap">Reality-check p = ${w.reality_check_p.out_of_sample_pre_2026_08.toFixed(2)}, deflated Sharpe probability ${w.deflated_sharpe_prob.toFixed(2)}. ${w.passes ? "A rule passes." : "No rule passes, so none is frozen into the forward test and no edge is claimed."}</p></div>`;
}
function auditBlock(a) {
  if (!a || !a.bulk) return "";
  const b = a.bulk, h = a.humans, bo = a.bots, pc = (x) => Math.round(x * 100) + "%";
  const names = {market_maker: "Market maker (fills/day over 300 or maker share over 70%)", "maker_share>0.5": "Maker share over 50%", "fill_rate>100": "More than 100 fills a day", no_sleep_gap: "No 4-hour quiet stretch", regular_timing: "Metronome timing", api_sizes: "Repeated order sizes", too_few_trades: "Fewer than 12 trading hours", short_record: "Fewer than 7 active days", one_hit: "One hour holds over half the profit", not_profitable: "Not profitable in the window", cash_flow: "Deposits or withdrawals over 50% of equity"};
  const rows = Object.keys(names).map((k) => `<tr><td>${esc(names[k])}</td><td class="num">${pc(h.per_check_rejection_rate[k])}</td><td class="num">${pc(bo.per_check_rejection_rate[k])}</td></tr>`).join("");
  return `<div class="block census"><p class="kicker">Filter audit</p><h3 class="fh2">The old checks rejected ${h.old_flagged_nonhuman} of ${h.n} known human traders</h3>
    <p class="cap">Ground truth: ${h.n} publicly attributed discretionary traders with fills on record, and ${bo.n} known market-making or bot wallets. Share of each group that every old check rejects:</p>
    <table class="tbl"><thead><tr><th>Old check</th><th class="num">Humans</th><th class="num">Bots</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="cap">Most of the damage came from the maker-share rules: a trader who rests limit orders is not a market maker. Limit orders are now never a reject and never a penalty (a mild plus); market makers are caught by over 1,000 fills a day, cents per fill, evenly split buys and sells, or a hedged book. The old rule called ${b.old_market_maker_rejects.n.toLocaleString()} wallets market makers; the median made ${Math.round(b.old_market_maker_rejects.median_fills_per_day)} fills a day and ${pc(b.old_market_maker_rejects.share_below_100_fills_per_day)} made 100 or fewer. The new model keeps hard rejects only for clear signatures (over ${a.model.hard_fpd} fills a day, repeated API sizes, wash volume, hedged books) and scores the rest: human probability and profit quality are separate numbers. On the same ground truth it flags ${h.new_flagged_nonhuman} of ${h.n} humans and ${bo.new_flagged_nonhuman} of ${bo.n} bots as non-human on behaviour alone, and passes ${bo.new_pass_real_trader} of ${bo.n} bots as real traders (${h.new_pass_real_trader} of ${h.n} humans pass, the others lost money in the window). Separation of humans from bots by human probability alone: AUC ${a.auc.toFixed(2)} on this small set.</p>
    <p class="cap"><b>Old rules:</b> ${b.old_pass_approx} of ${b.wallets_with_cached_fills.toLocaleString()} wallets with fills on record pass. <b>New model:</b> ${b.new_pass} pass (${b.new_only} of them new). The old census count is kept above for comparison.</p></div>`;
}
function publicBlock(p) {
  if (!p || !p.rows) return "";
  const people = p.rows.filter((r) => r.kind === "person");
  const rows = people.map((r) => `<tr><td>${esc(r.handle)}</td><td class="num">${r.roi_month_pct == null ? "n/a" : r.roi_month_pct + "%"}</td><td>${esc(r.old)}</td><td>${esc(r.new)}</td><td><a href="${esc(r.source_url)}" rel="noopener">${esc(r.confidence)}</a></td></tr>`).join("");
  return `<div class="block census"><p class="kicker">Public traders</p><h3 class="fh2">${people.length} publicly attributed wallets, screened</h3>
    <table class="tbl"><thead><tr><th>Public handle</th><th class="num">Month ROI</th><th>Old verdict</th><th>New verdict</th><th>Attribution</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="cap">Public handles and public sources only; we do not verify who controls a wallet. ROI is the last 30 days of perp PnL over mean account value. Fills window: the 30 days ending at the wallet's last fill. Several of these traders lost money, which is why a human verdict and a profit verdict are separate.</p></div>`;
}

function profitStudyBlock(p) {
  if (!p || !p.funnel) return "";
  const f = p.funnel, g = p.profitability || {}, oos = p.oos_copy_test || {};
  const pc = (x) => x == null ? "n/a" : Math.round(x * 1000) / 10 + "%";
  const cell = (b) => (!b || !b.n) ? "n/a" : `${pc(b.share_positive)} of ${b.n.toLocaleString()}`;
  const rows = Object.values(g).map((x) => `<tr><td>${esc(x.label)}</td><td class="num">${(x.n || 0).toLocaleString()}</td><td class="num">${cell(x.leaderboard_week)}</td><td class="num">${cell(x.leaderboard_month)}</td><td class="num">${cell(x.leaderboard_alltime)}</td><td class="num">${cell(x.fills_7d_after_fees)}</td><td class="num">${cell(x.fills_30d_after_fees)}</td></tr>`).join("");
  const oosLine = oos.skipped ? `The preregistered copy test was not scored (${esc(oos.skipped)}).` :
    `Preregistered copy test of the top-consistency set: <b>${oos.passed ? "passed" : "failed"}</b> (${oos.oos_hours || 0} hours, green-hour share ${pc(oos.green_hour_share)}, permutation p = ${oos.permutation_p == null ? "n/a" : oos.permutation_p}). Costs were not charged. No paper rule is added unless this passes and a costed replay does too.`;
  const er = p.early_and_consistently_right || {};
  return `<div class="block census"><p class="kicker">Profitability study</p>
    <h3 class="fh2">${(f.real_human || 0).toLocaleString()} of ${(f.universe || 0).toLocaleString()} wallets pass the strict checks (${pc(f.share_strict)})</h3>
    <p class="cap">${(f.passed_scored_or_strict || 0).toLocaleString()} pass the strict or scored model (${pc(f.share_scored_or_strict)} of the universe). The checks are not loosened to raise that share. Leaderboard windows are Hyperliquid's published PnL. Fill-file figures are realised PnL after the fee column on the public 19 Oct to 17 Nov files; funding is not in that file. ${p.updated_ist ? "Updated " + esc(p.updated_ist) + "." : ""}</p>
    <div class="t-wrap"><table class="tbl"><thead><tr><th>Group</th><th class="num">N</th><th class="num">Week (board)</th><th class="num">Month (board)</th><th class="num">All-time (board)</th><th class="num">7d after fees</th><th class="num">30d after fees</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">${er.n_tagged || 0} wallets meet the "early and consistently right" tag (already positioned with a 3% HYPE or SOL hour at the open, on at least three such hours, and right on at least 70% of them). That is a timing description, not a claim of private information. ${oosLine} Write-up: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/profitability-study.md">docs/profitability-study.md</a>.</p></div>`;
}
function traderPnlBlock(t) {
  if (!t || !t.top || !t.top.length) return "";
  const usd = (x) => x == null ? "n/a" : ((x < 0 ? "-$" : "$") + (Math.abs(x) >= 1e6 ? (Math.abs(x)/1e6).toFixed(2) + "M" : Math.abs(x) >= 1e3 ? (Math.abs(x)/1e3).toFixed(1) + "k" : Math.abs(x).toFixed(0)));
  const pc = (x) => x == null ? "n/a" : Math.round(x * 100) + "%";
  const rows = t.top.slice(0, 15).map((r) => `<tr><td>${esc(r.a)}</td><td>${esc(r.tier)}</td><td class="num">${usd(r.pnl_7d_after_fees)}</td><td class="num">${usd(r.pnl_30d_after_fees)}</td><td class="num">${usd(r.pnl_alltime_lb)}</td><td class="num">${pc(r.win_rate)}</td><td class="num">${pc(r.max_dd_from_peak)}</td><td class="num">${r.fills_30d == null ? "n/a" : r.fills_30d.toLocaleString()}</td><td>${esc((r.tags || []).join(", "))}</td></tr>`).join("");
  return `<div class="block census" id="traderPnl"><p class="kicker">Filtered traders</p>
    <h3 class="fh2">Per-wallet PnL for ${t.n} verified and probable wallets</h3>
    <p class="cap">7-day and 30-day figures are realised PnL after the fee column in the public fill files. All-time is the published leaderboard window. Win rate and fill counts are from the same 30-day window. Max DD is the worst drop from a running peak of that after-fee path. Addresses are shortened. The top 15 by a descriptive consistency score are shown; the full table is in the repo.</p>
    <div class="t-wrap"><table class="tbl"><thead><tr><th>Wallet</th><th>Tier</th><th class="num">7d after fees</th><th class="num">30d after fees</th><th class="num">All-time (board)</th><th class="num">Win rate</th><th class="num">Max DD</th><th class="num">Fills (30d)</th><th>Tags</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}


function ideaTable(d, title, docHref, extra) {
  if (!d || !d.results) return "";
  const cell = (r, k) => r == null || r[k] == null ? "n/a" : r[k];
  const pc = (x) => x == null ? "n/a" : Math.round(x * 100) + "%";
  const rows = Object.entries(d.results).flatMap(([name, segs]) =>
    Object.entries(segs).map(([s, r]) => `<tr><td>${esc(name)}</td><td>${esc(s)}</td><td class="num">${cell(r,"signals")}</td><td class="num">${cell(r,"filled")}</td><td class="num">${pc(r.win_rate)}</td><td class="num">${cell(r,"mean_usd")}</td><td class="num">${cell(r,"total_usd")}</td><td class="num">${r.t == null ? "n/a" : r.t}</td></tr>`)
  ).join("");
  const p = (d.reality_check && d.reality_check.FRESH && d.reality_check.FRESH.p != null) ? d.reality_check.FRESH.p : "n/a";
  return `<div class="block census"><p class="kicker">${esc(title)}</p>
    <p class="cap">${esc(d.verdict || "")} FRESH reality-check p = ${p}. ${extra || ""} ${d.built_at_ist ? "Run " + esc(d.built_at_ist) + "." : ""} Write-up: <a href="${docHref}">${docHref.split("/").pop()}</a>.</p>
    <div class="t-wrap"><table class="tbl"><thead><tr><th>Variant</th><th>Segment</th><th class="num">Signals</th><th class="num">Filled</th><th class="num">Win%</th><th class="num">Mean $</th><th class="num">Total $</th><th class="num">t</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}
function profitIdeasBlock(d) {
  return ideaTable(d, "Profitability-idea tests", "https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/profit-ideas-results.md", "PF-1, PF-2 and PF-3 were preregistered before the run. Costs, slippage and funding are on. The early-and-consistently-right tag is not an insider label.");
}
function hfModelsBlock(d) {
  return ideaTable(d, "Hugging Face model tests", "https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/hf-models-results.md", "TimesFM 2.5 and Chronos-2 were used zero-shot from official checkpoints. TabPFN was skipped when license acceptance was not available. Moirai was not in the environment.");
}

const TR_STATE = { shown: 25 };
function tradersBlock(v) {
  if (!v || !v.nodes || !v.nodes.length) return "";
  const m = v.meta || {}, ns = v.nodes, nv = ns.filter((n) => n.t === "V").length;
  const row = (n) => `<tr><td>${esc(n.a)}</td><td>${n.t === "V" ? "verified" : "probable"}</td><td class="num">${dol(n.eq, 0)}</td><td class="num ${cls(n.pnl)}">${dol(n.pnl, 0)}</td><td class="num">${nf(n.roi * 100, 0)}%</td><td class="num">${n.hp == null ? "–" : nf(n.hp, 2)}</td><td class="num">${n.q == null ? "–" : nf(n.q, 2)}</td></tr>`;
  return `<div class="block rule-top" id="tradersBlock"><h2 class="fh2">The traders we found</h2>
    <p class="lede">${ns.length} wallets pass the checks so far: ${nv} verified and ${ns.length - nv} probable, found among ${m.universe ? m.universe.toLocaleString("en-US") : "many"} public wallets. Sorted by 30-day ROI.</p>
    <p class="cap herdnote">This display list is larger than the live herd. Live calls (rule A) keep voting with the frozen herd version 2 (123 traders, maker-neutral filter, see the Track Record tab); these extra wallets are shown, tracked and re-checked, but they do not vote.</p>
    <div class="t-wrap"><table class="rec trd"><caption class="sr">Verified and probable traders</caption><thead><tr><th>Wallet</th><th>Tier</th><th class="num">Account</th><th class="num">30d PnL</th><th class="num">30d ROI</th><th class="num">Human p</th><th class="num">Quality</th></tr></thead><tbody id="trdBody">${ns.slice(0, TR_STATE.shown).map(row).join("")}</tbody></table></div>
    <p class="cap"><button type="button" class="tf" id="trdMore">Show 25 more</button> <span id="trdCount">Showing ${Math.min(TR_STATE.shown, ns.length)} of ${ns.length}</span>. Verified = passes the strict checks; probable = passes the scored model. Short addresses only; a tier is a screen on public fills, not proof of skill.</p></div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest("#trdMore"); if (!b) return;
  getJSON("data/viz.json").then((v) => { TR_STATE.shown = Math.min(TR_STATE.shown + 25, v.nodes.length);
    const rows = v.nodes.slice(0, TR_STATE.shown).map((n) => `<tr><td>${esc(n.a)}</td><td>${n.t === "V" ? "verified" : "probable"}</td><td class="num">${dol(n.eq, 0)}</td><td class="num ${cls(n.pnl)}">${dol(n.pnl, 0)}</td><td class="num">${nf(n.roi * 100, 0)}%</td><td class="num">${n.hp == null ? "–" : nf(n.hp, 2)}</td><td class="num">${n.q == null ? "–" : nf(n.q, 2)}</td></tr>`).join("");
    $("#trdBody").innerHTML = rows; $("#trdCount").textContent = `Showing ${TR_STATE.shown} of ${v.nodes.length}`; if (TR_STATE.shown >= v.nodes.length) b.hidden = true; });
});
/* signals with a reason, what the verified and persistent traders hold, and the scored history (research/signals_now.py, refreshed every 12 minutes) */
const SIG_TYPES = { live_call: "Live call", persistent_lean: "Persistent herd", verified_lean: "Verified herd", live_herd: "Live herd", live_rule: "Live call rule", fresh_entry: "Fresh entry", entry_copy: "Entry copy" };
const sideCell = (x) => (x === "LONG" ? "<b>LONG</b>" : x === "SHORT" ? "<b>SHORT</b>" : "none");
function thesisBlock(x) {
  const t = x.thesis; if (!t) return "";
  const L = t.levels, lv = L ? `<dt>Suggested levels</dt><dd>${esc(L.side)}: entry ${nf(L.entry, 4)}, stop ${nf(L.stop, 4)} (${nf(L.stop_pct, 2)}% away), targets ${nf(L.tp1, 4)} and ${nf(L.tp2, 4)}. ${esc(L.basis)}.</dd>` : `<dt>Suggested levels</dt><dd>${esc(t.levels_note || "none")}</dd>`;
  return `<details class="thesis"><summary>Thesis and suggested levels</summary><dl><dt>Who is positioned</dt><dd>${esc(t.who)}</dd><dt>Size</dt><dd>${esc(t.size)}</dd><dt>Herd split</dt><dd>${esc(t.split)}</dd><dt>Average entry</dt><dd>${esc(t.avg_entry)}</dd><dt>Visible stops and targets</dt><dd>${esc(t.stops_tps)}</dd><dt>Funding</dt><dd>${esc(t.funding)}</dd><dt>Why</dt><dd>${esc(t.why)}</dd>${lv}</dl><p class="cap">Real numbers from the latest reading; paper and untested, not financial advice.</p></details>`;
}
function plScore(lg) {
  const c = lg && lg.persistent_lean_scorecard; if (!c) return "";
  const h = (x) => (x.scored ? `${x.right} of ${x.scored} right, mean ${x.mean_ret_pct > 0 ? "+" : ""}${nf(x.mean_ret_pct, 2)}%` : "none scored yet") + (x.pending ? `, ${x.pending} pending` : "");
  const rows = c.rows.map((r) => { const o = (v) => (v ? `${v.ret_pct > 0 ? "+" : ""}${nf(v.ret_pct, 2)}% ${v.right ? "right" : "wrong"}` : "pending"); return `<tr><td data-l="Time IST">${esc(r.time_ist)}</td><td data-l="Coin">${esc(r.coin)}</td><td data-l="Side">${sideCell(r.side)}</td><td class="num" data-l="Mark then">${nf(r.mark_then, 4)}</td><td class="num" data-l="Mark now">${nf(r.mark_now, 4)}</td><td class="num" data-l="Move since">${r.move_now_pct > 0 ? "+" : ""}${nf(r.move_now_pct, 2)}%</td><td class="num" data-l="After 4h">${o(r.out_4h)}</td><td class="num" data-l="After 24h">${o(r.out_24h)}</td></tr>`; }).join("");
  return `<h3 class="fh3">Persistent-lean scorecard</h3><p class="cap"><b>${c.logged}</b> persistent-lean signal${c.logged === 1 ? "" : "s"} logged. After 4 hours: ${h(c["4h"])}. After 24 hours: ${h(c["24h"])}. ${c.logged < 30 ? "Far too few to say anything about skill." : ""}</p>
    <div class="t-wrap"><table class="sigtbl"><caption class="sr">Persistent-lean signals scored</caption><thead><tr><th>Time IST</th><th>Coin</th><th>Side</th><th class="num">Mark then</th><th class="num">Mark now</th><th class="num">Move since</th><th class="num">After 4h</th><th class="num">After 24h</th></tr></thead><tbody>${rows}</tbody></table></div><p class="cap">Table S3. ${esc(c.note)}</p>`;
}
function asymNote(b) {
  const v = Object.entries(b.variants).map(([k, r]) => `${esc(k)}: ${r.filled} trades, win rate ${nf(100 * r.win_rate, 0)}%, avg win $${nf(r.avg_win_usd, 2)}, avg loss -$${nf(Math.abs(r.avg_loss_usd), 2)}, expectancy ${r.expectancy_usd < 0 ? "-" : "+"}$${nf(Math.abs(r.expectancy_usd), 2)} per trade (${nf(r.expectancy_r, 2)}R), total ${r.total_usd < 0 ? "-" : "+"}$${nf(Math.abs(r.total_usd), 2)}`).join("; ");
  return `<p class="cap"><b>Herd asymmetric backtest, not proven.</b> Small stop, 3R / 5R / trailing runner, ${b.days} days, after fees, slippage and funding. ${v}. Primary AS-1 bootstrap p = ${nf(b.boot_p, 3)}; reality check over all three p = ${nf(b.reality_check_p_all3, 3)}. ${esc(b.verdict)} Short-bias trades in that history: ${Object.entries(b.variants).map(([k, r]) => esc(k) + " " + r.short_filled).join(", ")}.</p>`;
}
function setupsBlock(sg) {
  if (!sg || !sg.setups_status) return "";
  const st = Object.entries(sg.setups_status).map(([c, t]) => `<li><b>${esc(c)}</b>: ${esc(t)}</li>`).join("");
  const rows = (sg.setups || []).map((x) => `<tr><td data-l="Coin">${esc(x.coin)}</td><td data-l="Side">${sideCell(x.side)}</td><td data-l="Setup">${x.kind === "herd_asymmetric" ? "Herd asymmetric" : "Herd scalp"} ${esc(x.variant)}<br><span class="cap">${esc(x.status)}${x.trigger_time_ist ? ", " + esc(x.trigger_time_ist) : ""}</span></td><td class="num" data-l="Entry zone">${nf(x.entry_zone[0], 3)} to ${nf(x.entry_zone[1], 3)}<br><span class="cap">limit ${nf(x.entry, 3)}</span></td><td class="num" data-l="Stop">${nf(x.stop, 3)}<br><span class="cap">${nf(x.stop_pct, 2)}% away</span></td><td class="num" data-l="TP1">${nf(x.tp1, 3)}<br><span class="cap">${nf(x.tp1_r, 1)}R, ${x.kind === "herd_asymmetric" ? "40% off" : "half off"}</span>${x.tp2 ? `<br>TP2 ${nf(x.tp2, 3)}<br><span class="cap">${nf(x.tp2_r, 1)}R, 30% off</span>` : ""}</td><td class="why" data-l="Plan"><span>${esc(x.reason)}<br><span class="cap">${x.kind === "herd_asymmetric" ? "Runner: " + esc(x.runner_rule) + ". Risk to reward " + esc(x.rr) + "." + (x.cluster_levels ? " Cluster: " + esc(x.cluster_levels.avg_entry) + "; " + esc(x.cluster_levels.visible_stops_targets) + "." : "") : "TP2: " + esc(x.tp2_rule) + "."} ${esc(x.time_stop)}. ${x.valid_until_ist ? "Limit valid until " + esc(x.valid_until_ist) + ". " : ""}${esc(x.paper_size)}. ${esc(x.label)}</span>${thesisBlock(x)}</span></td></tr>`).join("");
  const sc = sg.scalp_scorecard, bt = sg.scalp_backtest;
  const bts = bt ? Object.entries(bt.variants).map(([v, r]) => `${esc(v)}: ${r.filled} trades, ${r.total_usd < 0 ? "-" : "+"}$${nf(Math.abs(r.total_usd), 2)}`).join("; ") : "";
  return `<h3 class="fh3">Herd scalp setups (paper)</h3><p class="cap">When the persistent herd is at least 70% one side on a coin, a 15 minute trigger in that direction gives a setup with an entry zone, stop, TP1 (half off, stop to entry) and a trailing TP2. Funding at an extreme on the bias side skips it. Max 2 per coin per day.</p><ul class="notes">${st}</ul>
    ${rows ? `<div class="t-wrap"><table class="sigtbl"><caption class="sr">Herd scalp setups</caption><thead><tr><th>Coin</th><th>Side</th><th>Setup</th><th class="num">Entry zone</th><th class="num">Stop</th><th class="num">TP1</th><th>Plan</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="cap">No setup right now.</p>`}
    ${bt ? `<p class="cap"><b>Backtest, not proven.</b> ${bt.days} days (${esc(bt.period[0])} to ${esc(bt.period[1])}), after fees, slippage and funding: ${bts}. Reality-check p = ${nf(bt.reality_check_p, 3)}. ${esc(bt.verdict)} The history's persistent-herd bias was almost always long (HYPE ${nf(100 * bt.bias.HYPE.long_bias_share, 0)}% of bars long, ${nf(100 * bt.bias.HYPE.short_bias_share, 1)}% short; SOL ${nf(100 * bt.bias.SOL.long_bias_share, 0)}% long, ${nf(100 * bt.bias.SOL.short_bias_share, 1)}% short), so the short side such as today's SOL lean is barely tested.</p>` : ""}
    ${sg.asym_backtest ? asymNote(sg.asym_backtest) : ""}${sc ? `<p class="cap"><b>Forward paper log:</b> ${sc.logged} setups logged${sc.by_kind ? " (" + sc.by_kind.scalp.logged + " scalp, " + sc.by_kind.asym.logged + " asymmetric)" : ""}, ${sc.resolved} resolved, ${sc.filled} filled, ${sc.wins} winners, ${sc.total_usd < 0 ? "-" : "+"}$${nf(Math.abs(sc.total_usd), 2)} net. Nothing here says anything about skill until about 60 filled trades. Paper and untested, not financial advice.</p>` : ""}`;
}
function tierOf(x, fallback) {
  const long = x.long ?? 0, short = x.short ?? 0;
  const tot = x.tier_total ?? fallback ?? null;
  const flat = x.flat ?? (tot != null ? tot - long - short : null);
  return { long, short, flat, tier_total: tot, long_usd: x.long_usd, short_usd: x.short_usd, p_long: x.p_long, voters: x.voters ?? (long + short), net_usd: x.net_usd };
}
function holdersLabel(x, coin) {
  const n = x.voters, pl = x.p_long;
  if (!n || pl == null) return "no holders' lean (too few wallets hold at least $100)";
  const side = pl >= 0.5 ? "long" : "short";
  return `${Math.round(100 * Math.max(pl, 1 - pl))}% ${side} of the ${n} that hold ${coin}`;
}
function pctTier(n, tot) { return (n == null || !tot) ? "–" : `${((100 * n) / tot).toFixed(0)}%`; }
function sideCellUsd(n, tot, usdN) {
  if (n == null) return "–";
  const bits = [`${n}`];
  if (tot) bits.push(`${pctTier(n, tot)} of ${tot}`);
  if (usdN != null && usdN !== 0) bits.push(usd(usdN).replace(/^−/, ""));
  return bits.join(", ");
}
function splitBar(x, coin, lab) {
  const tot = x.tier_total;
  if (!tot) return "";
  const segs = [["short", x.short, x.short_usd], ["long", x.long, x.long_usd], ["flat", x.flat, 0]];
  const W = 640, H = 36, barH = 14, y = 4, pad = 1.5, inner = W - 2 * pad;
  let x0 = pad, rects = "", labs = "";
  for (const [k, n] of segs) {
    const sw = tot ? (Math.max(n, 0) / tot) * inner : 0;
    if (sw > 0) {
      rects += `<rect x="${x0.toFixed(2)}" y="${y}" width="${sw.toFixed(2)}" height="${barH}" class="${k}"/>`;
      if (sw >= 64) labs += `<text x="${(x0 + sw / 2).toFixed(2)}" y="${y + barH + 13}" text-anchor="middle">${n} ${k}</text>`;
      x0 += sw;
    }
  }
  const title = `${lab}: ${x.short} short / ${x.long} long / ${x.flat} flat of ${tot}`;
  const cap = segs.map(([k, n, u]) => `${n} ${k} (${pctTier(n, tot)} of ${tot}${k === "flat" || u == null ? "" : ", " + usd(u).replace(/^−/, "")})`).join(" · ");
  return `<figure class="tierfig"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img"><title>${esc(title)}</title><desc>${esc(cap + ". " + holdersLabel(x, coin))}</desc><g class="fills">${rects}</g><rect class="track" x="0.75" y="${y}" width="${W - 1.5}" height="${barH}"/><g class="blabs">${labs}</g></svg><figcaption>${esc(cap)}. ${esc(holdersLabel(x, coin))}.</figcaption></figure>`;
}
function signalsInner(sg, lg) {
  if (!sg || !sg.coins) return `<p class="cap">No reading yet.</p>`;
  const nm = (n) => (n == null ? "–" : (n < 0 ? "−" : "") + usd(Math.abs(n)).replace(/^−/, ""));
  const fallback = { live_herd: sg.live_herd_wallets, verified: sg.tracked_wallets, persistent: sg.persistent_wallets };
  const row = (lab, x, coin, key) => {
    const t = tierOf(x, fallback[key]);
    const hold = holdersLabel(t, coin);
    return `<tr><td>${lab}${splitBar(t, coin, lab)}</td><td class="num" data-l="Short">${sideCellUsd(t.short, t.tier_total, t.short_usd)}</td><td class="num" data-l="Long">${sideCellUsd(t.long, t.tier_total, t.long_usd)}</td><td class="num" data-l="Flat">${sideCellUsd(t.flat, t.tier_total, null)}</td><td data-l="Of the holders">${esc(hold)}</td><td class="num" data-l="Net">${nm(t.net_usd)}</td></tr>`;
  };
  const sigs = (sg.signals || []).map((x) => `<tr><td data-l="Signal">${esc(SIG_TYPES[x.type] || x.type)}</td><td data-l="Coin">${esc(x.coin)}</td><td data-l="Side">${sideCell(x.side)}</td><td class="why" data-l="Reason"><span>${esc(x.text)} <span class="cap">${esc(x.label)}</span>${thesisBlock(x)}</span></td></tr>`).join("");
  const sigTable = sigs ? `<div class="t-wrap"><table class="sigtbl"><caption class="sr">Current signals with reasons</caption><thead><tr><th>Signal</th><th>Coin</th><th>Side</th><th>Reason</th></tr></thead><tbody>${sigs}</tbody></table></div>
    <p class="cap">Table S1. Each line is built from the counts in the latest reading (${esc(sg.built_at_ist)}). "Lean" needs at least 3 traders and 70% on one side; below that the line says no lean. Paper and untested, not financial advice.</p>` : `<p class="cap">No signal lines yet.</p>`;
  const coin = (c) => { const x = sg.coins[c]; const fe = x.fresh_entries_60m.length ? `<ul class="notes">${x.fresh_entries_60m.map((e) => `<li>${esc(e.who)} (${esc(e.tier)}) opened ${esc(e.side)} ${dol(e.usd, 0)} at ${esc(e.time_ist)}</li>`).join("")}</ul>` : `<p class="cap">No fresh entries in the last hour.</p>`;
    const lh = x.live_herd, nLive = lh.tier_total ?? sg.live_herd_wallets;
    return `<div class="live-wide"><h3 class="fh3">${c} positions</h3><p class="cap">Short, long and flat are counts of the whole group (flat means no position in ${c}, or under $100). The holders' lean is only among wallets that hold ${c}, and is not a share of the whole group.</p><div class="t-wrap"><table class="tiertbl"><caption class="sr">${c} short, long and flat by group</caption><thead><tr><th>Group</th><th class="num">Short</th><th class="num">Long</th><th class="num">Flat</th><th>Of the holders</th><th class="num">Net position</th></tr></thead><tbody>
      ${row(`Live herd v${lh.herd_version} (${nLive ?? "–"} wallets, read ${lh.age_min} min ago)`, lh, c, "live_herd")}${row(`Verified traders (${sg.tracked_wallets} wallets)`, x.verified, c, "verified")}${row(`Persistent traders (${sg.persistent_wallets} wallets)`, x.persistent, c, "persistent")}</tbody></table></div><p class="cap">Table ${c === "HYPE" ? "S4" : "S5"}. Dollars are notional size on that side. Paper and untested, not financial advice.</p>${fe}</div>`; };
  const nLive = sg.live_herd_wallets;
  return `<p class="lede">Read ${esc(sg.built_at_ist)}. ${sg.tracked_wallets} verified wallets that traded HYPE or SOL, ${sg.persistent_wallets} of them persistent (up over 18 to 23 Nov)${nLive != null ? `, and ${nLive} wallets in the live herd v2 this reading` : ""}. Marks: HYPE ${nf(sg.marks.HYPE, 3)}, SOL ${nf(sg.marks.SOL, 3)}. For each group the page shows how many are short, long, or doing nothing, as a share of the whole group; the "% of the N that hold the coin" figure is the lean among holders only. <b>Every signal is paper and untested, not advice.</b></p>
    ${coin("HYPE")}${coin("SOL")}${setupsBlock(sg)}<h3 class="fh3">Signals right now</h3>${sigTable}${plScore(lg)}<p class="cap">${esc(sg.note)}</p>${logInner(lg)}`;
}
function logInner(lg) {
  if (!lg || !lg.rows) return "";
  const out = (o) => (o ? `${o.ret_pct > 0 ? "+" : ""}${nf(o.ret_pct, 2)}% ${o.right ? "right" : "wrong"}` : "pending");
  const body = lg.rows.slice().reverse().slice(0, 40).map((r) => `<tr><td data-l="Time IST">${esc(r.time_ist)}</td><td data-l="Coin">${esc(r.coin)}</td><td data-l="Side">${sideCell(r.side)}</td><td data-l="Signal">${esc(SIG_TYPES[r.type] || r.type)}</td><td class="why" data-l="Reason"><span>${esc(r.reason)} <span class="cap">${esc(r.label)}</span></span></td><td class="num" data-l="Mark then">${nf(r.mark, 3)}</td><td class="num" data-l="After 4h">${out(r.out_4h)}</td><td class="num" data-l="After 24h">${out(r.out_24h)}</td></tr>`).join("");
  const sc = Object.entries(lg.scorecard || {}).map(([t, h]) => Object.entries(h).map(([k, x]) => `${esc(SIG_TYPES[t] || t)} at ${k}: ${x.right} of ${x.n} right`).join(", ")).join("; ");
  return `<h3 class="fh3">Signal history</h3><p class="cap">${lg.rows.length} logged, newest first (latest 40 shown). ${sc ? "Scored so far: " + sc + ". " : "Nothing is scored yet. "}Small counts say nothing about skill.</p>
    <div class="t-wrap"><table class="sigtbl"><caption class="sr">Signal history with 4 hour and 24 hour outcomes</caption><thead><tr><th>Time IST</th><th>Coin</th><th>Side</th><th>Signal</th><th>Reason</th><th class="num">Mark then</th><th class="num">After 4h</th><th class="num">After 24h</th></tr></thead><tbody>${body}</tbody></table></div>
    <p class="cap">Table S2. ${esc(lg.note)}</p>`;
}
const signalsNowBlock = (sg, lg) => `<div class="block" id="sigNow"><h2 class="fh2">Signals, with reasons</h2><div id="sigBody">${signalsInner(sg, lg)}</div></div>`;
setInterval(async () => { const el = document.getElementById("sigBody"); if (!el) return; try { const g = (f) => fetch(`data/${f}.json?t=${Date.now()}`, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)); const [a, b] = await Promise.all([g("signals_now"), g("signal_log")]); if (a) el.innerHTML = signalsInner(a, b); } catch (e) { /* keep the last reading */ } }, 180000);

async function renderLive(bt, edge, kit) {
  const root = $("#live");
  let d, hist = [];
  try { d = await getJSON("data/herd.json"); } catch (e) { root.innerHTML = errorBlock(`Could not load <code>data/herd.json</code>: ${e.message}`); return; }
  try { hist = await getJSON("data/history.json"); } catch (e) { hist = []; }
  const age = (Date.now() / 1000 - d.built_at_unix) / 3600;
  $("#built").textContent = istStamp(d.built_at_unix);
  let html = "";
  if (age > 3) html += `<div class="err">${H("stale", "red", "This reading is old as hell")}<p class="cap">Built ${istStamp(d.built_at_unix)}. The sweep is meant to run every 30 minutes; if it keeps missing, check the Actions tab of the repo.</p></div>`;
  try { html += signalsNowBlock(await getJSON("data/signals_now.json"), await getJSON("data/signal_log.json").catch(() => null)); } catch (e) { /* not published yet */ }
  html += funnelBlock(d);
  try { html += universeBlock(await getJSON("data/universe.json")); } catch (e) { /* universe stats not published yet */ }
  try { html += profitStudyBlock(await getJSON("data/profitability_study.json")); } catch (e) { /* study not published yet */ }
  try { html += traderPnlBlock(await getJSON("data/trader_pnl.json")); } catch (e) { /* table not published yet */ }
  try { html += profitIdeasBlock(await getJSON("data/profit_ideas.json")); } catch (e) { /* ideas test not published yet */ }
  try { html += hfModelsBlock(await getJSON("data/hf_models.json")); } catch (e) { /* model test not published yet */ }
  try { html += winnersBlock(await getJSON("data/winners.json")); } catch (e) { /* study not published yet */ }
  try { html += publicBlock(await getJSON("data/public_traders.json")); } catch (e) { /* not published yet */ }
  try { html += auditBlock(await getJSON("data/audit.json")); } catch (e) { /* not published yet */ }
  try { html += censusBlock(await getJSON("data/census_all.json")); } catch (e) { /* census not published yet */ }
  try { html += tradersBlock(await getJSON("data/viz.json")); } catch (e) { /* not published yet */ }
  const lq = d.cohort.quality;
  let coh = "clean";
  if (edge && kit) {
    const have = (c) => COINS.every((k) => d.assets[k][kit.LIVEKEYS[c].w]);
    const enough = (c) => have(c) && COINS.every((k) => d.assets[k][kit.LIVEKEYS[c].w].now.n_voters >= 8);
    const cc = edge.cohort_compare.cohorts;
    // default: the cohort whose backtested second half lost least among those with at least 8 live voters in both coins
    const def = enough("human") ? "human" : enough("real") ? "real" : enough("broad") ? "broad" : Object.keys(cc).filter(enough).sort((a, b) => cc[b].oos_log_growth - cc[a].oos_log_growth)[0] || "raw";
    coh = COHORT_CHOICE && have(COHORT_CHOICE) ? COHORT_CHOICE : def;
    kit.setCohort(coh);
    const view = {};
    for (const k of COINS) view[k] = { ...d.assets[k], windows: d.assets[k][kit.LIVEKEYS[coh].w] || d.assets[k].windows, state: d.assets[k][kit.LIVEKEYS[coh].s] || d.assets[k].state };
    d._view = view;
    const tcount = (c) => { const q = d.cohort.quality && d.cohort.quality.by_set; return q && q[c] != null ? q[c] : null; };
    html += `<div class="block">${heading(2, "h-pick", "Pick your herd", "ink", 50)}<div class="cohpick" role="group" aria-label="Choose the herd">${["human", "broad", "real", "raw", "clean", "roi_raw", "roi_clean"].map((c) => `<button class="cohbtn" data-c="${c}" aria-pressed="${c === coh}" ${have(c) ? "" : "disabled"}>${kit.CNAME[c]}${tcount(c) != null ? ` <span class="cap">${tcount(c)} wallets</span>` : ""}${c === def ? ' <span class="cap">default</span>' : ""}${have(c) && !enough(c) ? ' <span class="cap">too thin to read now</span>' : ""}</button>`).join("")}</div>
      <p class="cap">The real-trader herd comes from a wide search of the whole leaderboard; the other four are the PnL and ROI top 500, each raw and after the wallet check. The default is the wide-search real-trader herd when it has at least 8 live voters in both coins, otherwise the set whose backtested second half lost least (every set loses in the backtest). Everything below, the playbook and the edge meter included, follows the choice.${["human", "broad", "real", "raw", "clean", "roi_raw", "roi_clean"].some((c) => !have(c)) ? " A greyed button has no live reading yet." : ""}</p></div>`;
  }
  if (edge && kit) {
    const acts = {};
    for (const coin of COINS) {
      const st = (d._view || d.assets)[coin].state || {};
      acts[coin] = ["30m", "1h", "4h"].map((tf) => { const c = st[tf] && st[tf].state ? kit.cellOf(edge, tf, coin, st[tf].state) : null; return { tf, act: c ? c.action : "DO NOTHING" }; });
    }
    const big = (coin) => {
      const a = acts[coin].filter((x) => x.act !== "DO NOTHING");
      if (!a.length) return [["v-nothing", "blue", "DO NOTHING"], ["v-nothing-s", "blue", "no edge here, keep your cash"]];
      return a[0].act === "FOLLOW" ? [["v-follow", "green", "FOLLOW THEM"], ["v-follow-s", "green", "the numbers say go with the herd"]] : [["v-fade", "red", "FADE THEM"], ["v-fade-s", "red", "the numbers say bet against the herd"]];
    };
    await loadLivePrices(d);
    html += callsBlock(CALLS.status, CALLS.calls, CALLS.grades);
    html += `<div class="block">${heading(2, "h-meter", "The edge meter", "ink", 51)}
      <div class="cols">${COINS.map((coin) => { const b = big(coin); return `<div class="col"><div class="coinhead">${H(`coin-${coin.toLowerCase()}`, "blue", coin)}<span class="px">${fmtPx(d.assets[coin].market.mark)}</span></div><div class="verdict">${H(...b[0])}<div class="line">${H(...b[1])}</div></div></div>`; }).join("")}</div>
      <p class="lede">The playbook, not the herd's mood, decides what you do. Below: where each coin's herd stands right now, what that state did on the second half of the backtest, and the maths on it.</p>
      ${kit.meter(edge, d)}</div>
      <div class="block rule-top">${heading(2, "h-playbook", "If the herd does this, you do that", "ink", 52)}${kit.playbook(edge, d)}</div>`;
  }
  html += `<div class="block rule-top"><p class="lede">${lq ? `Of the ${lq.screened} top wallets by one-month perp PnL, <b>${lq.passed}</b> passed the wallet check (no market makers, hedgers, one-hit wonders, wash or cash-flow games) and vote below. ` : `${d.cohort.size} top wallets by one-month perp PnL. `}For each coin: who is long, who is short, and what they did in the last 30 minutes, 1 hour and 4 hours. Refreshed ${istStamp(d.built_at_unix)}.</p>
    <div class="cols">${COINS.map((c) => liveColumn(c, (d._view || d.assets)[c], hist)).join("")}</div>
    <p class="cap">Herd reading only. The big words above the P(long) number say what the herd is doing, not what you should do; the edge meter and the playbook at the top of this tab decide that. ${COINS.map((c) => { const r = d.assets[c].windows_raw && d.assets[c].windows_raw.now; return r && r.p_long != null ? `The unscreened top 500 read ${nf(r.p_long)} for ${c} (${r.n_voters} voters).` : ""; }).join(" ")} The Edge maths tab has the wallet check counts.</p></div>`;

  html += `<div class="block rule-top">${heading(2, "h-call", "The call", "ink", 8)}
    <div><div><div class="t-wrap"><table><caption class="sr">Table C, the call</caption><thead><tr><th>Coin</th><th>Call</th><th>P(long) (95% interval)</th><th>Voters</th><th>Shift</th></tr></thead><tbody>${callLedger(d, bt)}</tbody></table></div>
    <p class="cap">Table C. The herd reading for context. The words come from the herd-lean bar of 0.60 and 0.40 and are not a trade. The only calls that count are the ones in "Today's call" above: one a day per asset at most, and only when funding is extreme and the herd is stacked. "Shift" is context only; it is not part of the rule.</p></div>
    </div></div></div>
    <div class="block rule-top">${heading(2, "h-ignore", "If you ignore all that anyway", "red", 9)}<p class="lede">This is the plan the old strategy would set right now on a $100 account at 10×, if you took the herd's call regardless of the playbook. It is here so you can see the size of the risk, not as a recommendation.</p><div class="t-wrap">${planBlock(d)}</div></div>`;
  html += `<div class="block rule-top">${heading(2, "h-calib", "Does the lean mean shit?", "ink", 12)}${calibTable(bt)}</div>`;
  html += nfaBlock();
  root.innerHTML = html;
  root.querySelectorAll(".cohbtn").forEach((b) => b.addEventListener("click", () => { COHORT_CHOICE = b.dataset.c; renderLive(bt, edge, kit); }));
}

const nfaBlock = () => `<div class="nfa">${H("nfa-foot", "red", "Not financial advice, you absolute degen")}<p><b>Not financial advice.</b> This is a research project that reads public data. It is not a recommendation to buy or sell anything. Perpetual futures at 10x can wipe out your whole margin in minutes. The author may be wrong, and the backtest says how often.</p></div>`;

/* ---------- STRATEGY ---------- */
function renderStrategy(bt) {
  const P = bt ? bt.params : { leverage: 10, taker_fee: 0.00045, slippage: { HYPE: 0.0003, SOL: 0.0002 }, sl_atr: 1, sl_min: 0.004, sl_cap_of_liq: 0.6, max_hold_bars: 12, min_voters: 5, lookback_days: 7, top_frac: 0.25, p_long: 0.6, p_short: 0.4, liq_distance: {} };
  const LD = P.liq_distance || {};
  const rule = (n, k, v) => `<div class="n">${n}</div><div class="k">${k}</div><div>${v}</div>`;
  const rows = [
    rule("1", "Who is the herd", `The top ${bt ? bt.pool.avg_top_size.toFixed(0) : "…"} wallets of the tested pool (top ${P.top_frac * 100}% by realised PnL over the prior ${P.lookback_days} days) in the backtest. Live: the top 500 wallets by one-month perp PnL, equity of at least $10,000, turnover of at most 100×, and then a wallet check (below).`),
    rule("1b", "Wallet check", `Only wallets that pass vote: no market makers, hedgers, wash traders, one-hit wonders, unrealised-profit inflators or deposit games, and a record of steady realised profit over the prior 7 days, using only data from before the call. Live needs at least 8 passing voters in a coin; the backtest needs 3. The counts per reason are on the Edge maths tab.`),
    rule("2", "Weights", `Trader quality only: log(1 + the wallet's ROI % over the prior 7 days), where ROI is realised PnL over account value. Wallets are ranked on that ROI, accounts under $2,000 are dust and excluded, and neither account size nor position size changes a vote.`),
    rule("3", "Lean", `P(long) is the long weight divided by long plus short weight. Wallets that are flat in the coin do not vote. A 95% bootstrap interval resamples wallets.`),
    rule("4", "Signal", `LONG when P(long) is at least ${P.p_long}, SHORT at ${P.p_short} or less, otherwise nothing. Fewer than ${P.min_voters} voters in the backtest (8 live): nothing.`),
    rule("5", "Timeframes", `Decide on the close of a 30m, 1h, 4h or 1d bar. Enter at the next bar's open. One position per coin at a time, and at most one trade per UTC day per coin and timeframe: the first bar of the day that clears the signal bar, no lookahead.`),
    rule("6", "Leverage", `${P.leverage}× isolated. Liquidation distance is 1/${P.leverage} minus the maintenance margin${LD.HYPE ? ` (about ${pct0(LD.HYPE, 1)} for HYPE, ${pct0(LD.SOL, 1)} for SOL)` : ""}. A candle that touches it loses the whole margin.`),
    rule("7", "Stop", `${P.sl_atr} × ATR(14) of the timeframe (R), floored at ${pct0(P.sl_min, 1)} and capped at ${pct0(P.sl_cap_of_liq, 0)} of the liquidation distance. If a stop and a target are in the same candle, the stop wins.`),
    rule("8", "Time stop", `Close at the open after ${P.max_hold_bars} bars of the chosen timeframe.`),
    rule("9", "Herd flips", `If the herd signal turns to the opposite side while we hold, close at the next bar's open and take the new side.`),
    rule("10", "Costs", `Entries are post-only limit orders at the decision bar's close, filled only if price trades through, else no trade. Maker fee 0.015% on the entry and the targets; taker fee ${pct0(P.taker_fee, 3)} on stops and time exits, slippage ${pct0(P.slippage.HYPE, 2)} (HYPE) and ${pct0(P.slippage.SOL, 2)} (SOL) on those exits against us, and the real hourly funding rate for every hour held.`),
  ].join("");
  $("#strategy").innerHTML = `
    <div class="block">${heading(2, "h-rules", "The rules", "ink", 21)}<p class="lede">Follow the herd, but only when it leans hard (0.75 long or 0.25 short) and only once a day per asset: the first bar of the day that clears the bar is the one trade, copied at 10x with a stop, profit booked in steps, and out when the herd changes its mind. That is Herd v1, now with a one-trade-a-day cap. It is tested, not trusted, and the test says it still loses money. The Edge maths tab explains why, and the playbook there (do nothing unless a state is statistically proven) is the current recommendation.</p>
      <div class="ledger">${rows}</div></div>
    <div class="block rule-top">${heading(2, "h-flow", "The whole flow", "ink", 22)}<figure>${flow({ thresholds: [P.p_long.toFixed(2), P.p_short.toFixed(2)] })}<figcaption>Fig. S1. The strategy as seven steps. Nothing connects to an exchange.</figcaption></figure></div>
    <div class="block rule-top">${heading(2, "h-booking", "Profit booking", "ink", 23)}
      <div class="call-grid"><div><figure>${ladder({})}<figcaption>Fig. S2. Exit ladder drawn to scale for a long, in units of R. A short is the mirror image.</figcaption></figure></div>
      <div><p>Four exit models were tested against the same entries. Each changes only how the position is closed.</p>
      <div class="ledger two"><div class="k">Single TP</div><div>Stop at 1R. One target at 1.5R for the whole position.</div>
      <div class="k">Ladder + breakeven</div><div>Stop at 1R. Close 50% at 1R and move the stop to breakeven plus costs, close the rest at 2R.</div>
      <div class="k">Trailing stop</div><div>Stop at 1R. Once price is 1R in profit, trail the stop 1R behind the best price. No target.</div>
      <div class="k">Ladder + breakeven + trail</div><div>Close 40% at 1R and 30% at 2R, stop to breakeven after the first, and trail the last 30% 1R behind the best price.</div></div>
      <p class="cap">All four also use the time stop and the herd-flip exit. The winner is chosen on the first half of the data and then judged on the second half. See the Backtest tab.</p></div></div></div>
    <div class="block rule-top">${heading(2, "h-risk", "10x means you can get liquidated", "red", 24)}<p class="lede">At 10x, a 1% move against you is a 10% loss of margin. HYPE is a 10x-max coin, so 10x leaves only a few percent of room before liquidation. The stop is capped inside that room, but a gap or a fast wick can skip a stop. The backtest charges for that.</p></div>
    ${nfaBlock()}`;
}

/* ---------- BACKTEST ---------- */
const classOf = (bt, coin, tf) => bt.classes[coin][tf];
function mainTable(bt, coin) {
  let rows = "";
  for (const tf of TFS) {
    const c = bt.main[coin][tf], s = c.stats, o = c.out_of_sample, r = c.random;
    const k = classOf(bt, coin, tf), wd = WORD[k];
    rows += `<tr><td>${tf}</td><td>${s.n}</td><td>${nf(s.n / bt.window.days, 2)}</td><td>${s.win_rate == null ? "–" : pct0(s.win_rate, 0)}</td><td>${s.payoff == null ? "–" : s.payoff.toFixed(2)}</td><td>${s.profit_factor == null ? "–" : s.profit_factor.toFixed(2)}</td><td class="${cls(s.total_return)}">${pct(s.total_return, 1)}</td><td class="${cls(s.total_return)}"><b>${d100(s.total_return)}</b></td><td class="num-r">${pct(s.max_dd, 1)}</td><td>${s.sharpe == null ? "n/a" : s.sharpe.toFixed(2)}</td><td class="${cls(o.total_return)}">${o.n ? `${pct(o.total_return, 1)} · ${d100(o.total_return)}` : "–"} <span class="cap">(${o.n})</span></td><td class="${cls(c.buy_hold_unlevered)}">${pct(c.buy_hold_unlevered, 1)} · ${d100(c.buy_hold_unlevered)}</td><td>${d100(r.median)} <span class="cap">[${d100(r.p05)}, ${d100(r.p95)}]</span></td><td>${pct0(r.share_ge_herd, 0)}</td><td>${s.liquidations}</td><td>${H(...wd, "")}</td></tr>`;
  }
  return `<div class="t-wrap"><table><caption class="sr">Backtest, ${coin}</caption><thead><tr><th>Timeframe</th><th>Trades</th><th>Trades a day</th><th>Win rate</th><th>Payoff (avg win / avg loss)</th><th>Profit factor</th><th>Total return</th><th>$100 becomes</th><th>Max drawdown</th><th>Sharpe</th><th>Second half (trades)</th><th>Just holding, 1×</th><th>Coin-flip median ($100 becomes)</th><th>Flips beating it</th><th>Liqs</th><th>Verdict</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function curves(bt, coin) {
  const t0 = bt.window.from_ms, tm = bt.window.split_ms;
  let html = `<div class="minis">`;
  for (const tf of TFS) {
    const c = bt.curves[coin][tf];
    const herd = c.map(([t, v]) => [t, v]);
    const bh = bt.bh_curve[coin];
    const all = herd.map((p) => p[1]).concat(bh.map((p) => p[1]));
    const lo = Math.max(0.01, Math.min(20, ...all) * 0.8), hi = Math.max(200, ...all) * 1.1;
    html += `<div class="mini"><h4>${coin} ${tf}</h4>${lineChart({ series: [{ pts: bh, color: C.ink, label: "hold", dash: "6 5", w: 2 }, { pts: herd, color: C.blue, label: "herd", w: 3 }], w: 280, h: 190, title: `${coin} ${tf} equity`, desc: `Equity of the Herd of Top Traders strategy at ten times leverage on ${tf} bars against holding the coin, starting at 100 dollars.`, logy: true, ymin: lo, ymax: hi, yfmt: (v) => `$${v >= 1 ? Math.round(v) : v.toFixed(2)}`, xfmt: (t) => new Date(t).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" }), xticks: 3, hlines: [{ v: 100, label: "", color: C.hair }], shade: undefined })}</div>`;
  }
  return html + "</div>";
}

function variantTable(bt) {
  let rows = "";
  const agg = (v, part) => {
    let n = 0, lg = 0, rets = [];
    for (const tf of TFS.slice(0, 3)) for (const c of COINS) { const x = bt.variants[v].cells[tf][`${c}:${part}`]; n += x.n; lg += x.logg; }
    return { n, lg };
  };
  for (const v of Object.keys(bt.variants)) {
    const i = agg(v, "is"), o = agg(v, "oos"), win = v === bt.winner;
    rows += `<tr><td>${win ? '<span class="mark-y">' : ""}${bt.variants[v].label}${win ? "</span>" : ""}</td><td>${i.n}</td><td class="${cls(i.lg)}">${i.lg.toFixed(2)}</td><td>${o.n}</td><td class="${cls(o.lg)}">${o.lg.toFixed(2)}</td><td>${win ? "picked on the first half" : ""}</td></tr>`;
  }
  const oosBest = Object.keys(bt.variants).map((v) => ({ v, o: agg(v, "oos") })).sort((a, b) => b.o.lg - a.o.lg)[0];
  const grow = oosBest.o.lg > 0;
  const verdictLine = `On the second half, the best exit model was ${bt.variants[oosBest.v].label}${oosBest.v === bt.winner ? ", the same one picked on the first half" : `, not the first-half pick (${bt.variants[bt.winner].label})`}. ${grow ? "It grew the account." : "None of the four grew the account, so the profit-booking model is rearranging losses, not fixing the entry."}`;
  return `<div class="t-wrap"><table><caption class="sr">Profit-booking variants</caption><thead><tr><th>Exit model</th><th>First half trades</th><th>First half log growth</th><th>Second half trades</th><th>Second half log growth</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
  <p class="cap">Table V. Pooled over HYPE and SOL on the 30m, 1h and 4h timeframes (1d is too thin to select on). Log growth is the sum of ln(1 + trade return); above zero grows the account. The winner is the best first-half number. Its second-half number is the honest one. ${verdictLine}</p>`;
}

function baselineTable(bt) {
  let rows = "";
  for (const coin of COINS) for (const tf of TFS) {
    const c = bt.main[coin][tf], b = c.baselines;
    const f = (x) => `<td class="${cls(x.total_return)}">${x.n ? d100(x.total_return) : "–"}</td>`;
    rows += `<tr><td>${coin} ${tf}</td>${f(c.stats)}${f(b.fade)}${f(b.always_long)}${f(b.always_short)}<td class="${cls(c.random.median)}">${d100(c.random.median)}</td><td class="${cls(c.buy_hold_unlevered)}">${d100(c.buy_hold_unlevered)}</td></tr>`;
  }
  return `<div class="t-wrap"><table><caption class="sr">Baselines</caption><thead><tr><th>Cell</th><th>${H("c-follow", "green", "Follow the herd")}</th><th>${H("c-fade", "red", "Fade the herd")}</th><th>Always long</th><th>Always short</th><th>${H("c-coin", "ink", "Coin flip")} median</th><th>${H("c-hodl", "ink", "Just holding")} 1×</th></tr></thead><tbody>${rows}</tbody></table></div>
  <p class="cap">Table B. What $100 becomes over the test window with the same exits, fees, funding and 10× leverage (holding is 1×). "Fade" is a diagnostic only: picking it now would be choosing after seeing the result.</p>`;
}

function biasTable(bt) {
  let rows = "";
  for (const coin of COINS) for (const tf of TFS) {
    const g = (lab) => bt.extra[lab][coin][tf];
    const f = (x) => `<td class="${cls(x.total_return)}">${x.n ? d100(x.total_return) : "–"} <span class="cap">(${x.n})</span></td>`;
    rows += `<tr><td>${coin} ${tf}</td>${f(bt.main[coin][tf].stats)}${f(g("lookahead_rank"))}${f(g("top_10pct"))}${f(g("top_50pct"))}</tr>`;
  }
  return `<div class="t-wrap"><table><caption class="sr">Bias and sensitivity</caption><thead><tr><th>Cell</th><th>${H("c-honest", "green", "Honest version")}</th><th>${H("c-lookahead", "red", "Cheating version")}</th><th>Top 10%</th><th>Top 50%</th></tr></thead><tbody>${rows}</tbody></table></div>
  <p class="cap">Table X. What $100 becomes (trades). The honest version ranks wallets on the prior 7 days only. The cheating version ranks them on the PnL of the whole test window, which uses the future, and shows how much that flatters any copy-the-winners idea. Top 10% and Top 50% change how much of the pool counts as the herd.</p>`;
}


function examplesBlock(bt) {
  const ex = bt.examples || [];
  if (!ex.length) return `<p class="cap">No example trades in this run.</p>`;
  const t = (ms) => new Date(ms).toLocaleString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) + " UTC";
  const row = (label, f) => `<tr><td>${label}</td>${ex.map((e) => `<td>${f(e)}</td>`).join("")}</tr>`;
  const px = (v) => (v == null ? "–" : fmtPx(v));
  const body = [
    row("What it is", (e) => `<b>${e.label}</b>`),
    row("Coin, side, timeframe", (e) => `${e.coin} ${e.side}, ${e.tf} bars`),
    row("Exit model", (e) => e.variant),
    row("Opened", (e) => t(e.t_in)),
    row("Account", (e) => dol(e.account, 0)),
    row("Size at 10×", (e) => `${dol(e.notional, 0)} notional = ${e.size_coin.toFixed(e.coin === "SOL" ? 3 : 2)} ${e.coin}`),
    row("Entry (decision close → our limit fill)", (e) => `${px(e.entry_open)} → ${px(e.entry_fill)}`),
    row("Stop", (e) => `${px(e.sl_px)} <span class="cap">risk ${dol(e.risk_usd)} (${pct0(e.R_pct, 2)})</span>`),
    row("Targets", (e) => (e.tp_px.length ? e.tp_px.map((v) => px(v)).join(", ") : "none, trailing stop only")),
    row("Liquidation", (e) => `${px(e.liq_px)} <span class="cap">whole ${dol(e.account, 0)} gone</span>`),
    row("How it ended", (e) => e.legs.map((l) => `${l.why} at ${px(l.px)} (${Math.round(l.share * 100)}%)`).join("<br>") + `<br><span class="cap">held ${e.held_bars.toFixed(1)} bars</span>`),
    row("Price result, after slippage", (e) => `<span class="${cls(e.gross_usd)}">${sdol(e.gross_usd)}</span>`),
    row("Fees (maker entry and targets, taker stops)", (e) => `<span class="num-r">${sdol(-e.fees_usd)}</span>`),
    row("Funding", (e) => `<span class="${e.funding_usd > 0 ? "num-r" : "num-g"}">${sdol(-e.funding_usd, 3)}</span>`),
    row("<b>$100 became</b>", (e) => `<b class="${cls(e.pnl_usd)}">${dol(e.final_usd)}</b> <span class="cap">(${sdol(e.pnl_usd)})</span>`),
  ].join("");
  return `<div class="t-wrap"><table class="ex"><caption class="sr">Worked examples</caption><thead><tr><th></th>${ex.map((_, i) => `<th>Trade ${i + 1}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>
  <p class="cap">Table E. Real trades from the backtest, each replayed on a fresh $100 account at 10× (so $1,000 notional), not compounded. They are the middle trade of their group, not the best or worst. Slippage is already inside the price result. Funding is what the hourly rate cost while the trade was open (a minus sign in green means it paid us).</p>`;
}

function barTable(bt) {
  const cb = bt.extra.conviction_bar; let rows = "";
  for (const hb of Object.keys(cb)) {
    const cells = COINS.flatMap((c) => TFS.map((tf) => cb[hb][c][tf]));
    rows += `<tr${Math.abs(+hb - bt.params.p_long) < 1e-9 ? ' class="win"' : ""}><td>${hb} / ${nf(1 - +hb, 2)}</td>${COINS.flatMap((c) => TFS.map((tf) => { const x = cb[hb][c][tf]; return `<td>${d100(x.total_return)} <span class="cap">(${x.n})</span></td>`; })).join("")}<td>${cells.reduce((a, x) => a + x.n, 0)}</td></tr>`;
  }
  return `<div class="t-wrap"><table><caption class="sr">Conviction bar</caption><thead><tr><th>Long at or above / short at or below</th>${COINS.flatMap((c) => TFS.map((tf) => `<th>${c} ${tf}</th>`)).join("")}<th>All trades</th></tr></thead><tbody>${rows}</tbody></table></div><p class="cap">$100 becomes, with the number of trades in brackets. Same exit model, same costs, same one-a-day cap.</p>`;
}

function archiveBlock(old) {
  if (!old) return "";
  let rows = "";
  for (const c of COINS) for (const tf of TFS) { const s = old.main[c][tf].stats; rows += `<tr><td>${c} ${tf}</td><td>${s.n}</td><td>${nf(s.n / old.window.days, 2)}</td><td>${s.win_rate == null ? "–" : pct0(s.win_rate, 0)}</td><td>${d100(s.total_return)}</td></tr>`; }
  return `<div class="block rule-top"><details><summary class="lede"><b>Archive: the first version had no daily cap.</b> Kept for the record, not the strategy.</summary>
    <p class="cap">This was Herd v1 as first run: act on any bar where the herd leaned 0.60 long or 0.40 short, with no limit per day. It traded up to ${Math.max(...COINS.flatMap((c) => TFS.map((tf) => old.main[c][tf].stats.n)))} times in ${nf(old.window.days, 1)} days, which is far too much, and lost money in all 8 cells. It is archived so the history is honest. It is not the default anywhere on this site.</p>
    <div class="t-wrap"><table><caption class="sr">Archive, uncapped</caption><thead><tr><th>Cell</th><th>Trades</th><th>Trades a day</th><th>Win rate</th><th>$100 becomes</th></tr></thead><tbody>${rows}</tbody></table></div></details></div>`;
}


function finalBlock(F) {
  if (!F) return "";
  const names = { legacy_market: "Old rule: taker entry, size-weighted votes", quality_market: "Quality-only votes, taker entry", limit: "FINAL: quality votes + post-only limit", limit_ema: "Final + 4h EMA 200 gate", limit_pool: "Final + limit beyond the stop pool", limit_pool_ema: "Final + pool limit + EMA 200 gate" };
  const cells = Object.keys(F.cells.limit);
  const head = `<tr><th>Variant</th>${cells.map((k) => `<th>${k.replace("|", " ")}</th>`).join("")}<th>Fill rate</th></tr>`;
  const rows = Object.keys(names).map((v) => {
    const cs = F.cells[v]; let o = 0, f = 0; for (const k of cells) { o += cs[k].full.orders || 0; f += cs[k].full.fills || 0; }
    return `<tr class="${v === "limit" ? "hl" : ""}"><td>${names[v]}</td>${cells.map((k) => { const c = cs[k].full; return `<td class="${cls(c.usd - 100)}">${dol(c.usd, 0)}<br><span class="cap">${c.n} tr${c.unfilled ? `, ${c.unfilled} unfilled` : ""}</span></td>`; }).join("")}<td>${o ? `${nf(100 * f / o, 0)}% (${f} of ${o})` : "market"}</td></tr>`;
  }).join("");
  const wf = F.walk_forward, rc = F.reality;
  const ntr = (v) => cells.reduce((a, k) => a + F.cells[v][k].full.n, 0);
  const pf = (() => { let o = 0, f = 0; for (const k of cells) { o += F.cells.limit_pool[k].full.orders || 0; f += F.cells.limit_pool[k].full.fills || 0; } return o ? f / o : 0; })();
  const st = F.costs;
  const sumst = (k) => cells.map((c) => st[k][c].usd);
  const geo = (xs) => xs.reduce((a, x) => a + x, 0) / xs.length;
  return `<div class="block rule-top"><p class="lede"><b>Final rules, re-run on the latest data.</b> HYPE and SOL on 30m, 1h, 4h and 1d, $100 at 10×, one trade a day at most, a post-only limit entry (an unfilled order is no trade), votes weighted by trader quality only. The old table is row 1 for comparison. Data fetched ${new Date(F.data_fetched_ms).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} IST, window ${nf(F.window_days, 1)} days, ${F.wallets} wallets.</p>
    <div class="t-wrap"><table class="rec fin"><caption class="sr">Final rules re-run</caption><thead>${head}</thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table F1. $100 becomes (whole window), trades in small print. Exit model: ${esc(F.exit_variant)}. Votes rank wallets on prior 7-day ROI %. Total trades: ${ntr("limit")} for the final rule against ${ntr("legacy_market")} for the old rule; the EMA 200 gate takes it to ${ntr("limit_ema")}; the pool limit fills ${nf(100 * pf, 0)}% of its orders.</p>
    <p class="lede"><b>Walk-forward.</b> Picked on the first half: <b>${esc(names[wf.selected_on_first_half])}</b>. Second half, what $100 became (mean over the 8 cells, median in brackets): ${Object.keys(names).map((v) => `${esc(names[v].split(":")[0])} ${dol(wf.second_half_usd_mean_per_cell[v], 0)} (${dol(wf.second_half_usd_median_per_cell[v], 0)})`).join("; ")}.</p>
    <p class="lede"><b>Reality check.</b> ${rc.series} variant-by-cell series over ${rc.T_days} days: studentised p = <b>${nf(rc.p_studentised, 2)}</b>, raw p = ${nf(rc.p_raw, 2)}. Best series: ${esc(rc.best_series.replace(/\|/g, " "))}. After counting every variant ever tried, the evidence is nowhere near 0.05: no edge is proven.</p>
    <p class="cap"><b>Costs.</b> The final rule, mean $100 outcome per cell, with costs doubled: ${dol(geo(sumst("fees_x2")), 0)}; with fees doubled and slippage tripled: ${dol(geo(sumst("fees_x2_slip_x3")), 0)} (base ${dol(geo(sumst("base")), 0)}).</p></div>`;
}
/* fast replay of the live call (research/fastbt.py): the live rule per herd and segment, the controls, one reality-check p-value */
function fastbtBlock(fb) {
  if (!fb || !fb.results) return "";
  const seg = ["IS", "OOS", "FRESH"], rc = fb.reality_check || {};
  const names = { v1: "herd v1", v2: "herd v2", expanded: "expanded herd" };
  const rows = Object.entries(fb.results).filter(([k]) => k.endsWith("|live")).map(([k, v]) => {
    const [coin, herd] = k.split("|");
    return `<tr><td>${coin}</td><td>${names[herd] || herd}</td>${seg.map((s) => { const r = v[s]; return !r || !r.signals ? `<td class="num">none</td>` : `<td class="num">${r.filled}/${r.signals} <span class="cap">${r.mean_usd == null ? "" : sdol(r.mean_usd) + " each"}</span></td>`; }).join("")}</tr>`;
  }).join("");
  const rcl = seg.map((s) => rc[s] && rc[s].p != null ? `${s} p = ${nf(rc[s].p, 2)}` : null).filter(Boolean).join(", ");
  return `<div class="block rule-top"><h2 class="fh2">Fast replay of the live call</h2>
    <p class="lede">The exact live call (limit at the last close, stop 3 ATR, TP1 2R, TP2 4R, breakeven, 24 hour expiry, $2 risk on $100) replayed on every herd, with fees, slippage and funding. <b>${esc(fb.verdict || "")}</b></p>
    <div class="t-wrap"><table><caption class="sr">Fast replay of the live call</caption><thead><tr><th>Coin</th><th>Herd</th><th class="num">In sample</th><th class="num">Out of sample</th><th class="num">Fresh</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table R2. Filled calls out of signals, and the average result per filled call in dollars on a $100 account. Segments: ${seg.map((s) => `${s} ${esc((fb.segments[s] || []).join(" to "))}`).join("; ")} (UTC). Reality check across all ${(rc.OOS || {}).variants || ""} variants tried: ${rcl}. A small p means the best variant is unlikely to be luck; none counts as an edge unless it also holds on fresh data. ${esc(fb.lookahead_note || "")} Replay time ${fb.seconds}s.</p></div>`;
}
/* preregistered ideas on the clean window (research/fastbt_ideas.py, docs/fastbt-prereg.md) */
function ideasBlock(id) {
  if (!id || !id.variants) return "";
  const rc = id.reality_check || {}, pr = id.pass_rule || {};
  const rows = Object.entries(id.variants).map(([v, r]) => {
    const t = r.TEST, a = r.accuracy && r.accuracy["4h"];
    return `<tr><td>${esc(v)}${(id.decent || []).includes(v) ? ' <span class="cap">decent</span>' : ""}</td><td class="num">${t.filled}/${t.signals}</td><td class="num ${t.total_usd >= 0 ? "num-g" : "num-r"}">${sdol(t.total_usd)}</td><td class="num">${t.mean_usd == null ? "–" : sdol(t.mean_usd)}</td><td class="num">${dol(r.max_drawdown_usd)}</td><td class="num">${a && a.n ? nf(100 * a.hit_rate, 0) + "% of " + a.n : "–"}</td></tr>`;
  }).join("");
  return `<div class="block rule-top"><h2 class="fh2">Ideas tested on the clean window</h2>
    <p class="lede">Eighteen variants fixed in advance (copying fresh entries of verified traders, ranking on 18 to 23 Nov and testing from 24 Nov, funding and crowding filters, strong-conviction-only, constant long and short baselines). <b>${esc(id.verdict || "")}</b></p>
    <div class="t-wrap"><table><caption class="sr">Preregistered variants on the clean window</caption><thead><tr><th>Variant</th><th class="num">Filled / signals</th><th class="num">Total</th><th class="num">Per call</th><th class="num">Max drawdown</th><th class="num">Right side at 4h</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table R3. ${esc((id.windows || {}).test ? id.windows.test.join(" to ") : "")} UTC, HYPE and SOL pooled, $100 account, live call spec, after fees, slippage and funding. Reality check over all ${rc.variants} variants: p = ${nf(rc.p, 2)} (best: ${esc(rc.best_variant || "")}, ${rc.n_days} days). About six days gives at most a dozen calls per variant, so no result here is strong evidence either way. "Decent" only means no loss, a smaller drawdown than both baselines and at least 5 calls; it is not an edge. Final holdout: calls made from ${esc(id.holdout_from || "")} UTC.</p></div>`;
}
/* point-in-time walk-forward, 335 days (research/wf_run.py, docs/fastbt-walkforward-prereg.md) */
function wfBlock(w, hf2) {
  if (!w || !w.variants) return "";
  const rc = w.reality_check || {}, pr = w.pass_rule || {}, hh = w.herd || {};
  const rows = Object.entries(w.variants).map(([v, r]) => {
    const t = r.summary, a = r.accuracy && r.accuracy["4h"], th = r.thirds_usd || [0, 0, 0];
    return `<tr><td>${esc(v)}</td><td class="num">${t.filled}/${t.signals}</td><td class="num ${t.total_usd >= 0 ? "num-g" : "num-r"}">${sdol(t.total_usd)}</td><td class="num">${t.mean_usd == null ? "–" : sdol(t.mean_usd)}</td><td class="num">${dol(r.max_drawdown_usd)}</td><td class="num">${th.map((x) => sdol(x)).join(" / ")}</td><td class="num">${a && a.n ? nf(100 * a.hit_rate, 0) + "% of " + a.n : "–"}</td></tr>`;
  }).join("");
  return `<div class="block rule-top"><h2 class="fh2">${hf2 ? "Order flow, liquidations and a forecasting model" : "A year of public fills, rolled forward day by day"}</h2>
    <p class="lede">${hf2 ? "Taker order-flow imbalance, liquidation cascades and a zero-shot TimesFM forecast (eight variants fixed in advance, with constant long and short as baselines)" : "The herd is rebuilt every day from the 30 days before it (nothing later), and the same twelve variants fixed in advance"} are replayed on ${w.days} trading days (${esc((w.period || []).join(" to "))}). <b>${esc(w.verdict || "")}</b></p>
    <div class="t-wrap"><table><caption class="sr">Walk-forward on a point-in-time herd</caption><thead><tr><th>Variant</th><th class="num">Filled / signals</th><th class="num">Total</th><th class="num">Per call</th><th class="num">Max drawdown</th><th class="num">Thirds</th><th class="num">Right side at 4h</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table ${hf2 ? "R5" : "R4"}. HYPE and SOL pooled, $100 account, live call spec, after fees, slippage and funding. ${hf2 ? "Decisions at each full hour." : `The herd is a cruder screen than the live one (${nf(hh.avg_members, 0)} wallets a day chosen on past PnL only; no equity).`} White's reality check over all ${rc.variants} variants: p = ${nf(rc.p, 2)} (best: ${esc(rc.best_variant || "")}, ${rc.n_days} days). Pass rule: p below 0.05, positive per call, at least 30 calls, positive in the latest third: ${pr.passed ? "met" : "not met"}. Paper only, not advice.</p></div>`;
}
/* OFX forward test status (research/ofx_forward.py, docs/ofx-forward-prereg.md) */
function ofxBlock(o) {
  if (!o) return "";
  const g = o.gate || {}, a = o.test_a, cv = o.coverage || {}, ev = new Date(o.evaluate_at_unix * 1000).toISOString().slice(0, 10);
  const b = o.test_b || {}; const done = b.verdict;
  return `<div class="block rule-top"><h2 class="fh2">Fading taker flow: forward test</h2>
    <p class="lede">The one lead from the second pass (fading a burst of taker flow was called the right way after 4 hours more often than not, and still lost money after costs) is being tested on new data under a rule fixed in advance. <b>${done ? esc(b.verdict) : `Not shown yet: real taker flow is being collected and is evaluated once, on ${ev} UTC.`}</b></p>
    <div class="t-wrap"><table class="sigtbl"><caption class="sr">OFX forward test status</caption><thead><tr><th>Part</th><th>State</th></tr></thead><tbody>
      <tr><td>Test B, real taker flow</td><td class="why">${done ? `${b.summary.filled} filled calls, ${dol(b.summary.total_usd)} total, right side after 4h ${b.hit_4h && b.hit_4h.n ? nf(100 * b.hit_4h.hit_rate, 1) + "% of " + b.hit_4h.n : "–"}. Passed: ${b.passed ? "yes" : "no"}.` : `Collecting. Covered 15-minute buckets so far: HYPE ${(cv.HYPE || {}).covered_buckets ?? 0}, SOL ${(cv.SOL || {}).covered_buckets ?? 0} (about ${nf((cv.HYPE || {}).covered_days ?? 0, 1)} days). No result is read before ${ev}.`}</td></tr>
      <tr><td>Proxy gate</td><td class="why">${g.pooled ? `Spearman of a candle-based proxy against true taker flow, 15 Oct to 17 Nov: ${nf(g.pooled.spearman, 2)} (bar 0.50): ${g.passed ? "met" : "not met"}.` : "–"}</td></tr>
      <tr><td>Test A, candle proxy, 18 to 28 Nov</td><td class="why">${a ? `${a.summary.filled} filled calls, ${sdol(a.summary.total_usd)}, right side after 4h ${nf(100 * a.hit_4h.hit_rate, 0)}% of ${a.hit_4h.n}. ${esc(a.reading)}` : "–"}</td></tr></tbody></table></div>
    <p class="cap">Table R6. Paper and untested, not advice. Test A has about eleven days and a proxy that failed its gate, so it is not evidence either way. A rule is added only if Test B meets every preregistered condition.</p></div>`;
}
function featBlock(o) {
  if (!o) return "";
  const cv = o.coverage || {}, ev = new Date(o.evaluate_at_unix * 1000).toISOString().slice(0, 10), r = o.result || {};
  return `<div class="block rule-top"><h2 class="fh2">New signal sources: forward test</h2>
    <p class="lede">Order-book imbalance, open-interest build and the flow of verified wallets have no free history, so they are collected live and tested once under a rule fixed in advance. <b>${r.verdict ? esc(r.verdict) : `Not shown yet: collecting; evaluated once, on ${ev} UTC.`}</b></p>
    <div class="t-wrap"><table class="sigtbl"><caption class="sr">Forward collection status</caption><thead><tr><th>Coin</th><th class="num">Minute snapshots</th><th class="num">Covered 15-minute flow buckets</th></tr></thead><tbody>${["HYPE", "SOL"].map((c) => `<tr><td data-l="Coin">${c}</td><td class="num" data-l="Snapshots">${(cv[c] || {}).snapshots ?? 0}</td><td class="num" data-l="Flow buckets">${(cv[c] || {}).covered_flow_buckets ?? 0} (about ${nf((cv[c] || {}).covered_days ?? 0, 1)} days)</td></tr>`).join("")}</tbody></table></div>
    <p class="cap">Table R7. Eight variants, one evaluation, a rule is added only if every preregistered condition is met. Paper and untested, not advice. No result is read before ${ev}.</p></div>`;
}
function candBlock(c) {
  if (!c || !c.candidates) return "";
  const rows = Object.entries(c.candidates).map(([k, r]) => `<tr><td data-l="Candidate">${esc(k)}</td><td class="num" data-l="Trades">${r.trades}</td><td class="num" data-l="$100 becomes">${dol(r.final_usd)}</td><td class="num" data-l="Thirds">${r.thirds_return.map((x) => (x > 0 ? "+" : "") + nf(100 * x, 0) + "%").join(" / ")}</td><td class="num" data-l="Random-direction p">${nf(r.random_direction_p, 3)}</td><td data-l="Passes">${r.passed ? "yes" : "no"}</td></tr>`).join("");
  return `<div class="block rule-top"><h2 class="fh2">Two best cells, tested again on 335 days</h2>
    <p class="lede">The two cells above $100 (HYPE 1h, SOL 1d) were the only candidates, with the rule and the pass bar fixed in advance (p below 0.00625, which pays for picking the best two of eight). <b>${esc(c.verdict)}</b></p>
    <div class="t-wrap"><table class="sigtbl"><caption class="sr">Candidates on the walk-forward</caption><thead><tr><th>Candidate</th><th class="num">Trades</th><th class="num">$100 becomes</th><th class="num">Thirds</th><th class="num">Random-direction p</th><th>Passes</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table R8. ${c.days} days, ${esc(c.period.join(" to "))}, the Backtest engine unchanged on the point-in-time herd of the walk-forward (a cruder screen than the original herd). Compounding all-in at 10x for a year ruins almost any rule, so the comparison with random direction on the same bars is the test. Paper and untested, not advice.</p></div>`;
}
function renderBacktest(bt, err, old, fin, fb, ideas, wf, hf2, ofx, feat, cand) {
  const root = $("#backtest");
  if (err) { root.innerHTML = errorBlock(`Could not load <code>data/backtest.json</code>: ${err.message}`); return; }
  const v = bt.verdict, bv = BT_VERDICT[v.key], W = bt.window, pl = bt.pool;
  const winLab = bt.variants[bt.winner].label;
  root.innerHTML = `
    <div class="block"><p class="lede"><b>The rule behind every number on this tab: at most ONE trade per day per asset, or no trade.</b> The herd must lean at least ${nf(bt.params.p_long, 2)} long or ${nf(bt.params.p_short, 2)} short (a bar fixed before the run), and the first decision bar of the UTC day that clears it is the only trade that day. No lookahead: the bar is checked at each close, in order. ${bt.params.daily_cap === 1 ? "" : ""}Every cell starts from $100 at 10×. Trades a day, win rate, payoff and the final $ are in each row. The older uncapped table (up to 398 trades) is archived at the bottom, not shown as the strategy.</p></div>
    <div class="block rule-top">${heading(2, "h-verdict", "The verdict", "ink", 31)}
      <div class="verdict-big">${H(bv[0], bv[1], bv[2])}${H(bv[3], bv[4], bv[5], "sub")}</div>
      <p class="lede">${v.printed} of ${v.cells} asset and timeframe cells came out profitable and held up: positive over the whole window, positive on the second half, at least 15 trades, and better than 90% of coin-flip runs using the same exits. ${v.positive} cells made money on 8 or more trades and ${v.bad} lost money. Exit model used: <b>${winLab}</b>, picked on the first half of the data. ${W.days.toFixed(1)} days of data is a short window, and it is one market regime.</p>
      <p class="cap">Window: ${dayStamp(W.from_ms)} to ${dayStamp(W.to_ms)} UTC (${W.days.toFixed(1)} days). Pool: ${pl.wallets} wallets, of which about ${pl.avg_top_size.toFixed(0)} are in the herd at any time. Reading rule for the verdict is on the Method tab.</p></div>
    <div class="block rule-top">${heading(2, "h-results", "Does it print or get rekt?", "ink", 32)}
      ${COINS.map((c, i) => `<div style="margin-top:24px">${H(`coin-${c.toLowerCase()}`, "blue", c, "coinbt")}${mainTable(bt, c)}</div>`).join("")}
      <p class="lede" id="btNote"><b>Read this before trusting any cell.</b> "Final $" is the balance a $100 account ends with, not profit, and $0 means a wiped account. These are eight cells with 5 to 23 trades each, so the two or three above $100 are the best of eight picked afterwards. Small samples and best-of-eight selection mean none of this is proven. ${cand ? `HYPE 1h and SOL 1d were fixed in advance and re-tested on 335 days of point-in-time data: <b>${esc(cand.verdict)}</b> (random-direction p ${Object.values(cand.candidates).map((c) => nf(c.random_direction_p, 2)).join(" and ")}).` : ""}</p>
      <p class="cap">Table R. Every row starts from a $100 account. Exit model: ${winLab}. 10× leverage, maker fees on limit entries and targets, taker fees and slippage on stops, funding charged. Max drawdown is measured on closed-trade equity, so an intra-trade swing is not in it; the liquidation column counts the worst case. Sharpe is shown only with 30 or more trades, which the one-a-day cap rarely allows, so it reads n/a. "Second half" is the out-of-sample half. "Flips beating it" is the share of ${bt.params.random_runs} coin-flip runs that returned at least as much as the herd.</p></div>
    <div class="block rule-top">${heading(2, "h-curves", "Equity curves", "ink", 33)}
      ${COINS.map((c) => `<div style="margin-top:24px">${H(`coin-${c.toLowerCase()}`, "blue", c, "coinbt")}<figure>${curves(bt, c)}<figcaption>Fig. B${c === "HYPE" ? "1" : "2"}. ${c}: a $100 account following the strategy at 10× (blue) against $100 just holding the coin at 1× (dashed), on a log scale. Each panel is one timeframe.</figcaption></figure></div>`).join("")}</div>
    <div class="block rule-top">${heading(2, "h-examples", "Three real trades, 100 bucks each", "ink", 38)}${examplesBlock(bt)}</div>
    <div class="block rule-top">${heading(2, "h-variants", "Which exit won", "ink", 34)}${variantTable(bt)}</div>
    <div class="block rule-top">${heading(2, "h-baselines", "Versus coin flips", "ink", 35)}${baselineTable(bt)}</div>
    <div class="block rule-top">${heading(2, "h-bias", "The bias we know about", "ink", 36)}${biasTable(bt)}</div>
    ${bt.extra && bt.extra.conviction_bar ? `<div class="block rule-top"><p class="lede"><b>Does the conviction bar matter?</b> The same one-trade-a-day cap with other bars. Reported for information; the ${nf(bt.params.p_long, 2)} bar was fixed first and is the one used above.</p>${barTable(bt)}</div>` : ""}
    ${fastbtBlock(fb)}
    ${ideasBlock(ideas)}
    ${wfBlock(wf)}
    ${wfBlock(hf2, true)}
    ${ofxBlock(ofx)}
    ${featBlock(feat)}
    ${candBlock(cand)}
    ${finalBlock(fin)}
    ${archiveBlock(old)}
    ${nfaBlock()}`;
}

/* ---------- METHOD ---------- */
function renderMethod(bt) {
  const W = bt && bt.window, pl = bt && bt.pool;
  const list = (items) => `<ol class="notes">${items.map((x) => `<li>${x}</li>`).join("")}</ol>`;
  $("#method").innerHTML = `
    <div class="block">${heading(2, "h-window", "The data window", "ink", 41)}
      <p class="lede">${bt ? `Backtest window: <b>${dayStamp(W.from_ms)} to ${dayStamp(W.to_ms)} UTC, ${W.days.toFixed(1)} days</b> (the first 7 days of fetched data are the ranking look-back and are not traded). First half for choosing the exit model, second half for judging it, split on ${dayStamp(W.split_ms)}. The 1d timeframe has about ${Math.round(W.days)} bars and cannot say much.` : "Backtest data not loaded."}</p>
      ${bt ? `<div class="ledger two"><div class="k">Wallet pool</div><div>${pl.wallets} wallets drawn at random, with a fixed seed, from active Hyperliquid accounts (equity of at least $10k, monthly volume of at least $2M, turnover of at most 100×). PnL sign is ignored, so losing wallets are in the pool.</div>
        <div class="k">Wallets with gaps</div><div>${pl.truncated} wallets hit the API's 10,000-fill ceiling and are used only for the part of the window their data covers.</div>
        <div class="k">Fill-chain check</div><div>${pl.chain_checked.toLocaleString()} consecutive HYPE/SOL fills were checked: the end position of one fill equals the start position of the next in all but ${pl.chain_mismatch} (${pct0(pl.chain_mismatch / Math.max(1, pl.chain_checked), 2)}).</div>
        <div class="k">Candles</div><div>Hyperliquid 15-minute candles for HYPE and SOL. 30m, 1h, 4h and 1d bars are built from them, so stops and targets resolve at 15-minute detail.</div></div>` : ""}</div>
    <div class="block rule-top">${heading(2, "h-source", "Where the data comes from", "ink", 42)}
      ${list([
        "<b>Leaderboard</b> (stats-data.hyperliquid.xyz) for candidate wallets, then the public <code>portfolio</code> endpoint for each wallet's perp-only month PnL. Live ranking uses that.",
        "<b>Positions now</b> from <code>clearinghouseState</code>. <b>Positions then</b> from <code>userFillsByTime</code>: every fill carries <code>startPosition</code>, so the position at any past time is read, not estimated.",
        "<b>Prices and funding</b> from <code>candleSnapshot</code>, <code>metaAndAssetCtxs</code> and <code>fundingHistory</code>.",
        "Hyperliquid publishes no archive of what the top 500 held, so the history is rebuilt from fills. That is why the backtest pool is a sample.",
        "Everything is read-only and public. There are no keys, no signing, no orders and no wallet connect anywhere in this repo.",
      ])}</div>
    <div class="block rule-top">${heading(2, "h-wrong", "What can go wrong", "ink", 43)}
      ${list([
        `<b>Short window.</b> ${bt ? W.days.toFixed(0) : "A few"} days is one regime, and with at most one trade a day each cell has only 7 to 20 trades, so every cell is a small sample. A result here can flip in the next month.`,
        "<b>Survivorship.</b> The pool is drawn from wallets that are active and funded today. Wallets that blew up and stopped trading are mostly missing, which flatters following the herd. Direction of the bias: toward looking better than it is.",
        "<b>Equity scale.</b> Historic account equity is not public. The ROI % divides realised PnL by the account value at fetch time, so the dollar scale of the ranking uses the present; direction never does. Votes are not weighted by size.",
        "<b>Rolling rank, not the live rank.</b> The backtest ranks wallets by realised ROI % (PnL over account value) over the prior 7 days (closed PnL minus fees, no funding, no open PnL). Live uses one-month perp PnL from the portfolio endpoint. They are close cousins, not the same list.",
        "<b>The wallet check is weaker in the backtest.</b> It runs on fill-level PnL, HYPE and SOL hold times and the HYPE-versus-SOL hedge only. The stored pool has no maker share, deposits, other coins or unrealised PnL, so the live check is stricter than the one that was backtested. The clean herd is also thin: only about 7% of pool wallets pass at any time, so the backtest clean herd has a median of a few dozen voters and a floor of 3.",
        "<b>Smaller herd than live.</b> The pool is a roughly 16% random sample, so the backtest herd is smaller. The live floor of 8 voters becomes 5 in the backtest. The ranking selectivity (top 25% of a 16% sample) is about the same as the live top 500.",
        "<b>Execution.</b> Entries are post-only limits at the decision bar's close and only fill when price trades strictly through the limit within the fill window (1 to 8 hours); an unfilled order is no trade and leaves the day's one slot free. Targets are resting limits, checked only from the candle after the fill; stops fill at the stop price with slippage. Real books gap. A stop and a target in the same candle resolves to the stop. Funding on partially closed positions is charged on the full size, a small overstatement.",
        "<b>Drawdown is closed-trade.</b> Intra-trade swings are not in max drawdown. Liquidations are counted separately.",
        "<b>Selection.</b> The exit model was picked on the first half and judged on the second half; nothing else was tuned on this data. Fade-the-herd and the lookahead rank are shown as diagnostics, not as strategies.",
        "<b>Not financial advice.</b> The backtest shows what would have happened, not what will.",
      ])}</div>
    ${nfaBlock()}`;
}

/* ---------- TRACK RECORD ---------- */
const STATUS_WORD = { target: "Target hit (3R)", tp2: "TP2 hit", tp1_then_breakeven: "TP1 hit, stopped at breakeven", sl: "Stop hit", expired: "Expired, closed at market", expired_after_tp1: "TP1 hit, then expired", no_fill: "Not filled, void", liquidated: "Liquidated", open: "Open" };
function trackStats(s, title) {
  return `<div class="grid3"><div class="stat"><div class="k">${title}: win rate</div><div class="v">${s.win_rate == null ? "–" : pct0(s.win_rate, 0)}</div><div class="cap">${s.wins ?? 0} wins of ${s.traded ?? s.n ?? 0} filled trades</div></div>
    <div class="stat"><div class="k">Total ROI on $100</div><div class="v ${cls(s.roi_total_pct)}">${s.roi_total_pct == null ? "–" : `${s.roi_total_pct >= 0 ? "+" : ""}${nf(s.roi_total_pct, 1)}%`}</div><div class="cap">compounded, balance ${usd2(s.final_balance ?? 100)}</div></div>
    <div class="stat"><div class="k">Max drawdown</div><div class="v">${nf(s.max_drawdown_pct ?? 0, 1)}%</div><div class="cap">on closed-trade equity</div></div></div>`;
}
const FROZEN = {};
const TRACK_F = { coin: "ALL", rule: "ALL" };
let LAST_TRACK = null;
document.addEventListener("click", (e) => { const b = e.target.closest && e.target.closest("button.tf"); if (!b || !LAST_TRACK) return; TRACK_F[b.dataset.k] = b.dataset.v; renderTrack(...LAST_TRACK); });
function renderTrack(CL, tb) {
  const el = $("#track");
  if (!el) return;
  const gr = CL.grades, calls = CL.calls ? CL.calls.calls : [];
  const live = gr && gr.stats ? gr.stats : { calls: 0, traded: 0, wins: 0, win_rate: null, roi_total_pct: 0, final_balance: 100, max_drawdown_pct: 0, no_fill: 0, open: 0 };
  const grade = (c) => (gr && gr.final && gr.final[c.id]) || (gr && gr.open && gr.open[c.id]) || { status: "open" };
  const F = TRACK_F; LAST_TRACK = [CL, tb];
  const keep = calls.filter((c) => (F.coin === "ALL" || c.coin === F.coin) && (F.rule === "ALL" || (c.rule || "FHF") === F.rule));
  const withG = keep.map((c) => ({ c, g: grade(c) }));
  const closed = withG.filter((x) => x.g.final && x.g.status !== "no_fill" && x.g.ret != null).sort((a, b) => (a.g.t_out || a.g.graded_ms) - (b.g.t_out || b.g.graded_ms));
  let eq = 100, peak = 100, dd = 0; const curve = [[closed.length ? (closed[0].g.t_in || closed[0].c.created_ms) : Date.now(), 100]];
  for (const x of closed) { eq *= 1 + x.g.ret; peak = Math.max(peak, eq); dd = Math.max(dd, 1 - eq / peak); curve.push([x.g.t_out || x.g.graded_ms, eq]); }
  const wins = closed.filter((x) => x.g.ret > 0).length, Rs = closed.map((x) => x.g.roi_usd / x.c.risk_usd);
  const avgR = Rs.length ? Rs.reduce((a, b) => a + b, 0) / Rs.length : null;
  const voidN = withG.filter((x) => x.g.status === "no_fill").length, openN = withG.filter((x) => !x.g.final).length;
  const chipFor = (c, g) => { const st = g.final ? g.status : (g.phase === "waiting" ? "waiting" : g.phase === "tp1_be" ? "tp1_be" : "open"); const m = { tp2: ["TP2", "c-strong"], target: ["TP", "c-strong"], tp1_then_breakeven: ["TP1+BE", "c-open"], expired_after_tp1: ["TP1, expired", "c-open"], sl: ["SL", "c-trap"], expired: ["Time exit", "c-wait"], no_fill: ["Void", "c-closed"], liquidated: ["Liquidated", "c-trap"], waiting: ["Open: waiting for fill", "c-wait"], open: ["Open", "c-wait"], tp1_be: ["Open: TP1 hit", "c-open"] }; const v = m[st] || [st, "c-closed"]; return `<span class="chip ${v[1]}">${v[0]}</span>`; };
  const rows = withG.slice().reverse().map(({ c, g }) => { const pct = g.final && g.ret != null ? g.ret * 100 : null; const R = g.final && g.roi_usd != null && g.status !== "no_fill" ? g.roi_usd / c.risk_usd : null;
    return `<tr><td>${esc(c.created_ist)}</td><td><b>${c.coin}</b></td><td class="${c.side === "LONG" ? "num-g" : "num-r"}">${c.side}</td><td>${px4(c.entry)}</td><td>${px4(c.sl)}</td><td>${px4(c.tp1)}${c.tp2 ? ` / ${px4(c.tp2)}` : ""}</td><td>${chipFor(c, g)}${g.final && g.ret > 0 && g.status !== "no_fill" ? '<svg class="kiss kw" role="img" aria-label="winner"><title>winner, mwah</title><use href="#kiss"/></svg>' : ""}</td><td class="${cls(pct)}">${pct == null ? "–" : `${pct >= 0 ? "+" : ""}${nf(pct, 2)}%`}</td><td class="${cls(g.roi_usd)}">${pct == null ? "–" : usd2(g.roi_usd)}</td><td class="${cls(R)}">${R == null ? "–" : `${R >= 0 ? "+" : ""}${nf(R, 2)}R`}</td><td>${c.rule === "BBC" ? "B" : c.rule === "FZE" ? "C" : `A <span class="cap">herd v${c.herd_version || 1}</span>`}</td></tr>`; }).join("");
  const hv = CL.hv && CL.hv.versions ? CL.hv.versions.find((x) => x.v === 2) : null;
  const hvNote = `<p class="cap herdnote"><b>Herd version.</b> ${hv ? esc(hv.note) : "Herd widened from 44 to 123 traders (maker-neutral filter) on 29 Nov 2026; effective from the next sweep, time recorded here when it publishes."} Rule A calls show the version they were made under: v1 is the original 44-trader herd, v2 the widened herd. Calls made before the change are never edited, so the two periods can be told apart.</p>`;
  const btn = (k, v, t) => `<button class="tf ${F[k] === v ? "on" : ""}" data-k="${k}" data-v="${v}">${t}</button>`;
  const strip = `<div class="strip"><div><span class="k">Calls</span><b>${keep.length}</b><i>${closed.length} closed, ${voidN} void, ${openN} open</i></div>
    <div><span class="k">Win rate</span><b>${closed.length ? pct0(wins / closed.length, 0) : "–"}</b><i>${wins} of ${closed.length} closed</i></div>
    <div><span class="k">Total ROI on $100</span><b class="${cls(eq - 100)}">${closed.length ? `${eq >= 100 ? "+" : ""}${nf(eq - 100, 1)}%` : "–"}</b><i>compounded, after fees</i></div>
    <div><span class="k">Average R</span><b class="${cls(avgR)}">${avgR == null ? "–" : `${avgR >= 0 ? "+" : ""}${nf(avgR, 2)}R`}</b><i>1R = the $ risked</i></div>
    <div><span class="k">Max drawdown</span><b>${nf(100 * dd, 1)}%</b><i>closed-trade equity</i></div></div>`;
  const eqChart = closed.length >= 2 ? `<figure>${lineChart({ series: [{ pts: curve, color: C.blue, label: "live", w: 3 }], w: 560, h: 190, title: "Live equity", desc: "Equity of the live calls on a 100 dollar account, one point per closed call.", yfmt: (v) => `$${nf(v, 0)}`, xfmt: (t) => new Date(t).toLocaleDateString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }), xticks: 3, hlines: [{ v: 100, label: "", color: C.hair }] })}<figcaption class="cap">Fig. T0. Live equity from the closed calls only. Voids and open calls do not move it.</figcaption></figure>` : `<p class="cap emptyeq">The equity curve appears after two closed live calls. It is empty now on purpose: no backfilling, no backtest mixed in.</p>`;
  const liveBlock = `<div class="block">${heading(2, "h-track", "Track record", "ink", 60)}
    <p class="lede">Every live call, logged with its timestamp the moment it is made and graded automatically from public Hyperliquid 15 minute candles. Calls are never edited or deleted. A limit that never fills is <b>Void</b>: it counts as no trade. The backtest is further down and is kept apart.</p>
    <p class="cap">Three rules are frozen and forward-tested, each with its own record. Parameters fixed on ${esc(FROZEN.frozen_ist || "28 Nov 2026")} and never changed; a different variant would be a new rule starting from zero.</p>
    ${Object.values(gr && gr.by_rule ? gr.by_rule : {}).map((r) => `<div class="rulecard"><p class="lede"><b>Rule ${r.rule === "FZE" ? "C" : r.rule === "BBC" ? "B" : "A"}: ${esc(r.name)}.</b> ${r.calls} calls: ${r.traded} filled, ${r.no_fill} void, ${r.open} open.</p><p class="cap"><b>Frozen params:</b> ${esc(r.frozen)}</p></div>`).join("")}
    <div class="filters"><span class="k">Coin</span>${btn("coin", "ALL", "All")}${btn("coin", "HYPE", "HYPE")}${btn("coin", "SOL", "SOL")}<span class="k sp">Rule</span>${btn("rule", "ALL", "All")}${btn("rule", "FHF", "A: funding fade")}${btn("rule", "BBC", "B: big bar")}${btn("rule", "FZE", "C: funding + EMA")}</div>
    ${hvNote}${strip}${eqChart}
    ${calls.length ? `<div class="t-wrap"><table class="rec"><caption class="sr">Live calls</caption><thead><tr><th>Called (IST)</th><th>Coin</th><th>Side</th><th>Entry</th><th>SL</th><th>TP1 / TP2</th><th>Result</th><th>ROI %</th><th>ROI on $100</th><th>R</th><th>Rule</th></tr></thead><tbody>${rows || '<tr><td colspan="11">No calls match this filter.</td></tr>'}</tbody></table></div>` : `<p class="lede"><b>No live calls yet.</b> At most one call a day per coin, and only when a rule fires; most days there is none.</p>`}</div>`;
  let bt = "";
  if (tb) {
    const pts = tb.curve.map(([t, v]) => [t, v]);
    const chart = pts.length > 1 ? lineChart({ series: [{ pts, color: C.blue, label: "backtest", w: 3 }], w: 520, h: 200, title: "Backtest equity", desc: "Equity of the call format replayed on 39 days of candles, starting at 100 dollars.", ymin: 90, yfmt: (v) => `$${Math.round(v)}`, xfmt: (t) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" }) }) : "";
    bt = `<div class="block rule-top"><p class="lede"><b>Backtest, NOT live.</b> ${esc(tb.label)}. The format (limit entry, stop 3 ATR, TP1 2R and TP2 4R, half each, breakeven after TP1, 24 hour expiry, 2% risk) was picked on the first half. The second half is the only part it did not see: ${tb.second_half.n} trades, ${pct0(tb.second_half.win_rate, 0)} winners, ${tb.second_half.roi_total_pct >= 0 ? "+" : ""}${nf(tb.second_half.roi_total_pct, 1)}%.</p>
      ${trackStats({ win_rate: tb.win_rate, wins: tb.wins, traded: tb.n, roi_total_pct: tb.roi_total_pct, final_balance: tb.final_balance, max_drawdown_pct: tb.max_drawdown_pct }, "Backtest, all 39 days")}
      <figure>${chart}<figcaption class="cap">Fig. T1. Backtest equity, 1h decisions, HYPE and SOL pooled, one trade a day at most. This is the past replayed with hindsight about the format, not a track record.</figcaption></figure>
      <details><summary class="cap">The ${tb.n} backtest trades</summary><div class="t-wrap"><table><thead><tr><th>When</th><th>Coin</th><th>Side</th><th>Result</th><th>ROI on $100</th></tr></thead><tbody>${tb.trades.map((t) => `<tr><td>${esc(t.when)}</td><td>${t.coin}</td><td>${t.side}</td><td>${esc(t.status)}</td><td class="${cls(t.roi_usd)}">${usd2(t.roi_usd)}</td></tr>`).join("")}</tbody></table></div></details>
      <p class="cap">Costs charged: maker 0.015% on the entry and targets, taker 0.045% plus slippage on stops and expiry, real funding, 10× isolated. 39 days is one regime and the format was chosen after looking, so read the live record, not this, to judge the caller. Not financial advice.</p></div>`;
  }
  el.innerHTML = liveBlock + bt + nfaBlock();
}

/* ---------- JOURNAL ---------- */
const esc = (x) => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function renderJournal(j) {
  const el = $("#journal");
  if (!j) { el.innerHTML = errorBlock("Could not load <code>data/journal.json</code>."); return; }
  const list = (a) => `<ul class="jnums">${a.filter(Boolean).map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`;
  const toc = j.chapters.map((c, i) => `<a href="#j${i + 1}">${esc(c.batch)}</a>`).join(" · ");
  const rows = j.chapters.map((c, i) => `<article class="jentry" id="j${i + 1}">
      <div class="jmeta"><span class="cap">${esc(c.batch)}</span> <time>${esc(c.ts)}</time></div>
      <h3 class="jtitle">${H(c.hand, "ink", c.title, "jhand")}</h3>
      <p><b>The question.</b> ${esc(c.question)}</p>
      <p class="jlab">What we did</p><ul class="jnums">${c.did.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
      <p class="jlab">The real numbers</p>${list(c.numbers)}
      ${c.images.map((m) => `<figure class="jfig"><img src="${esc(m.src)}" alt="${esc(m.alt)}" loading="lazy"><figcaption class="cap">${esc(m.caption)}</figcaption></figure>`).join("")}
      <p class="jtaught"><b>What it taught us.</b> ${esc(c.taught)}</p>
      ${c.dead ? `<p class="jdead"><b>Dead end.</b> ${esc(c.dead)}</p>` : ""}
    </article>`).join("");
  const last = j.chapters[j.chapters.length - 1];
  el.innerHTML = `<div class="block">${heading(2, "h-journal", "The journal", "ink", 61)}
    <p class="lede">${esc(j.intro)}</p>
    <p class="cap">${j.chapters.length} chapters so far. Variants tried so far: <b>${esc(j.cumulative.total.toLocaleString("en-US"))}</b>. No proven edge. Latest: ${esc(last.batch)}, ${esc(last.ts)}.</p>
    <p class="cap">${toc}</p></div>
    <div class="block rule-top jlist">${rows}</div>${nfaBlock()}`;
}

/* ---------- boot ---------- */
async function setupJournal() {
  // One flag, flags.json (JOURNAL_UNLOCKED). Locked: the journal data is not shipped at all, the button only shows a note.
  let on = false;
  try { on = (await getJSON("data/flags.json")).JOURNAL_UNLOCKED === true; } catch (e) { on = false; }
  const lock = $("#jlock");
  if (!on) {
    const note = $("#jlocknote");
    if (lock) lock.addEventListener("click", () => { note.hidden = !note.hidden; lock.setAttribute("aria-expanded", String(!note.hidden)); });
    return false;
  }
  if (lock) lock.parentElement.remove();
  const tabs = document.querySelector('[role="tablist"]');
  tabs.insertAdjacentHTML("beforeend", '<button role="tab" id="t-journal" aria-controls="journal" data-tab="journal" aria-selected="false"><img class="hand off" src="hand/tab-journal-ink.svg" alt="Journal"><img class="hand on" src="hand/tab-journal-blue.svg" alt="" aria-hidden="true"><span class="ul"></span></button>');
  document.querySelector("main.wrap").insertAdjacentHTML("beforeend", '<section class="panel" id="journal" role="tabpanel" aria-labelledby="t-journal" hidden></section>');
  return true;
}
async function boot() {
  const JOURNAL_ON = await setupJournal();
  initTabs();
  initMemes();
  for (const t of document.querySelectorAll("nav.tabs .ul")) t.innerHTML = underline(90, 14, C.blue, 7 + t.parentElement.dataset.tab.length);
  let bt = null, btErr = null, edge = null, edgeErr = null;
  try { bt = await getJSON("data/backtest.json"); } catch (e) { btErr = e; }
  try { edge = await getJSON("data/edge.json"); } catch (e) { edgeErr = e; }
  const kit = makeKit({ H, nf, pct, pct0, dol, sdol, cls, heading, nfaBlock });
  renderStrategy(bt);
  renderMethod(bt);
  renderBacktest(bt, btErr, await getJSON("data/backtest_uncapped.json").catch(() => null), await getJSON("data/final_backtest.json").catch(() => null), await getJSON("data/fastbt.json").catch(() => null), await getJSON("data/fastbt_ideas.json").catch(() => null), await getJSON("data/wf_results.json").catch(() => null), await getJSON("data/wf_hf2.json").catch(() => null), await getJSON("data/ofx_forward.json").catch(() => null), await getJSON("data/feat_forward.json").catch(() => null), await getJSON("data/cand_wf.json").catch(() => null));
  if (JOURNAL_ON) { try { renderJournal(await getJSON("data/journal.json")); } catch (e) { renderJournal(null); } }
  try { CALLS.liq = await getJSON("data/liquidity.json").catch(() => null); CALLS.hv = await getJSON("data/herd_versions.json").catch(() => null); CALLS.status = await getJSON("data/call_status.json"); CALLS.calls = await getJSON("data/calls.json"); CALLS.grades = await getJSON("data/grades.json"); } catch (e) { /* no calls logged yet */ }
  try { Object.assign(FROZEN, await getJSON("data/frozen_rules.json")); } catch (e) { /* optional */ }
  let tb = null; try { tb = await getJSON("data/track_backtest.json"); } catch (e) { /* optional */ }
  renderTrack(CALLS, tb);
  let live = null;
  try { live = await getJSON("data/herd.json"); } catch (e) { /* renderLive shows the error */ }
  const el = $("#edge");
  if (edge) el.innerHTML = kit.renderEdge(edge, live, bt);
  else el.innerHTML = errorBlock(`Could not load <code>data/edge.json</code>: ${edgeErr ? edgeErr.message : "unknown"}`);
  try { await renderLive(bt, edge, kit); } finally { const lv = $("#live"); lv.classList.remove("loading"); lv.removeAttribute("aria-busy"); }
}
boot();
