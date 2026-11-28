import { C, underline, circle, highlighter, hand } from "./scribble.js";
import { pointer, comb, lineChart, ladder, flow } from "./charts.js";
import { makeKit } from "./edge.js";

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

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path} ${r.status}`);
  return r.json();
}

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
    if (push) history.replaceState(null, "", `#${name}`);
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
function selectiveBlock(d, edge, kit) {
  const v2 = edge && edge.v2; if (!v2 || !v2.cap_pick) return "";
  const nm = v2.cap_pick.captier || v2.cap_pick.cap1, det = v2.detail[nm]; if (!det) return "";
  const cells = Object.entries(det.cells);
  const up = cells.filter(([, c]) => c.oos_usd > 100).length;
  const tpd = cells.map(([, c]) => c.trades_per_day), lo = Math.min(...tpd), hi = Math.max(...tpd);
  const rows = COINS.map((coin) => {
    const m = d.assets[coin].market, w = ((d._view || d.assets)[coin].windows || {}).now || {};
    const fe = m.fund_ext, p = w.p_long;
    const herdSide = p == null ? 0 : p > 0.5 ? 1 : p < 0.5 ? -1 : 0;
    const armed = fe != null && fe !== 0 && herdSide === fe && (w.n_voters || 0) >= 3;
    const dir = armed ? (-fe > 0 ? "LONG" : "SHORT") : null;
    const why = fe == null ? "no funding history read yet" : fe === 0 ? "funding is not at an extreme (not in the top or bottom 10% of its own last 7 days)" : (w.n_voters || 0) < 3 ? `funding is extreme (${fe > 0 ? "longs pay" : "shorts pay"}) but the herd has only ${w.n_voters || 0} voters` : herdSide !== fe ? "funding is extreme but the herd is on the other side, so the crowd is not stacked" : `funding extreme and the herd is stacked on the paying side (${nf(100 * p, 0)}% long)`;
    return `<div class="col"><div class="coinhead">${H(`coin-${coin.toLowerCase()}`, "blue", coin)}</div><p class="lede"><b>${armed ? `ARMED: fade it, go ${dir}` : "No shot right now"}</b></p><p class="cap">${why}.${m.fund_pct != null ? ` Funding sits at the ${nf(100 * m.fund_pct, 0)}th percentile of its last 7 days.` : ""}</p></div>`;
  }).join("");
  return `<div class="block rule-top">${heading(2, "h-select", "One or two shots a day", "ink", 70)}
    <p class="lede">Selective mode, the default plan: normally 1 or 2 trades a day, a hard maximum of 4, nothing at all on a day with no setup. Trades 1 and 2 need one confirmation; trades 3 and 4 need three. Only one trade open at a time, with a 30 minute cooldown after an exit. The setup: funding at an extreme and the herd stacked on the side that pays, so fade both. Enter in three limit orders, stop 3 ATR away, trail, 24 hour hold, risk $2 of a $100 account per trade.</p>
    <div class="cols">${rows}</div>
    <p class="cap">Backtest, second half (${nf(v2.oos_days, 0)} days), <code>${nm}</code>, the tiered rule, picked on the first half only: ${up} of ${cells.length} coin and timeframe cells ended above $100, between ${nf(lo, 2)} and ${nf(hi, 2)} trades per day per cell. Trades per day are per coin and timeframe cell; most days a cell takes zero. Reality check p ${nf(v2.reality_check_p, 2)} over the ${(edge.stress ? edge.stress.n_variants : 0) + v2.n_variants_total + 30 + (edge.long ? edge.long.long.reality.n_variants + edge.long.ml.reality.n_variants + edge.long.pairs.reality.n_variants : 0)} variants tried: <b>promising, not proven</b>. It is the default plan here only because it is the one honest rule that stayed positive in both halves; the playbook below still says what each herd state did. Not financial advice.</p></div>`;
}

async function renderLive(bt, edge, kit) {
  const root = $("#live");
  let d, hist = [];
  try { d = await getJSON("data/herd.json"); } catch (e) { root.innerHTML = errorBlock(`Could not load <code>data/herd.json</code>: ${e.message}`); return; }
  try { hist = await getJSON("data/history.json"); } catch (e) { hist = []; }
  const age = (Date.now() / 1000 - d.built_at_unix) / 3600;
  $("#built").textContent = istStamp(d.built_at_unix);
  let html = "";
  if (age > 3) html += `<div class="err">${H("stale", "red", "This reading is old as hell")}<p class="cap">Built ${istStamp(d.built_at_unix)}. The sweep is meant to run every 30 minutes; if it keeps missing, check the Actions tab of the repo.</p></div>`;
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
    html += selectiveBlock(d, edge, kit);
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
    <p class="cap">Table C. The call is the backtested rule: LONG at P(long) of 0.60 or more, SHORT at 0.40 or less, otherwise no trade, and no trade at all with fewer than 8 voters. "Shift" is context only; it is not part of the rule.</p></div>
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
    rule("2", "Weights", `skill × equity × conviction. Skill is log(1 + PnL), equity shrinks linearly below $100k, conviction is position notional over equity capped at 3. Same as the BTC plate.`),
    rule("3", "Lean", `P(long) is the long weight divided by long plus short weight. Wallets that are flat in the coin do not vote. A 95% bootstrap interval resamples wallets.`),
    rule("4", "Signal", `LONG when P(long) is at least ${P.p_long}, SHORT at ${P.p_short} or less, otherwise nothing. Fewer than ${P.min_voters} voters in the backtest (8 live): nothing.`),
    rule("5", "Timeframes", `Decide on the close of a 30m, 1h, 4h or 1d bar. Enter at the next bar's open. One position per coin at a time.`),
    rule("6", "Leverage", `${P.leverage}× isolated. Liquidation distance is 1/${P.leverage} minus the maintenance margin${LD.HYPE ? ` (about ${pct0(LD.HYPE, 1)} for HYPE, ${pct0(LD.SOL, 1)} for SOL)` : ""}. A candle that touches it loses the whole margin.`),
    rule("7", "Stop", `${P.sl_atr} × ATR(14) of the timeframe (R), floored at ${pct0(P.sl_min, 1)} and capped at ${pct0(P.sl_cap_of_liq, 0)} of the liquidation distance. If a stop and a target are in the same candle, the stop wins.`),
    rule("8", "Time stop", `Close at the open after ${P.max_hold_bars} bars of the chosen timeframe.`),
    rule("9", "Herd flips", `If the herd signal turns to the opposite side while we hold, close at the next bar's open and take the new side.`),
    rule("10", "Costs", `Taker fee ${pct0(P.taker_fee, 3)} per fill, slippage ${pct0(P.slippage.HYPE, 2)} (HYPE) and ${pct0(P.slippage.SOL, 2)} (SOL) per fill against us, and the real hourly funding rate for every hour held.`),
  ].join("");
  $("#strategy").innerHTML = `
    <div class="block">${heading(2, "h-rules", "The rules", "ink", 21)}<p class="lede">Follow the herd. When the top wallets lean hard one way in HYPE or SOL, copy them at 10x, set a stop, book profit in steps, and get out when the herd changes its mind. That is the entire idea, called Herd v1. It is tested, not trusted, and the test says it loses money. The Edge maths tab explains why, and the playbook there (do nothing unless a state is statistically proven) is the current recommendation.</p>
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
    rows += `<tr><td>${tf}</td><td>${s.n}</td><td>${s.win_rate == null ? "–" : pct0(s.win_rate, 0)}</td><td>${s.profit_factor == null ? "–" : s.profit_factor.toFixed(2)}</td><td class="${cls(s.total_return)}">${pct(s.total_return, 1)}</td><td class="${cls(s.total_return)}"><b>${d100(s.total_return)}</b></td><td class="num-r">${pct(s.max_dd, 1)}</td><td>${s.sharpe == null ? "n/a" : s.sharpe.toFixed(2)}</td><td class="${cls(o.total_return)}">${o.n ? `${pct(o.total_return, 1)} · ${d100(o.total_return)}` : "–"} <span class="cap">(${o.n})</span></td><td class="${cls(c.buy_hold_unlevered)}">${pct(c.buy_hold_unlevered, 1)} · ${d100(c.buy_hold_unlevered)}</td><td>${d100(r.median)} <span class="cap">[${d100(r.p05)}, ${d100(r.p95)}]</span></td><td>${pct0(r.share_ge_herd, 0)}</td><td>${s.liquidations}</td><td>${H(...wd, "")}</td></tr>`;
  }
  return `<div class="t-wrap"><table><caption class="sr">Backtest, ${coin}</caption><thead><tr><th>Timeframe</th><th>Trades</th><th>Win rate</th><th>Profit factor</th><th>Total return</th><th>$100 becomes</th><th>Max drawdown</th><th>Sharpe</th><th>Second half (trades)</th><th>Just holding, 1×</th><th>Coin-flip median ($100 becomes)</th><th>Flips beating it</th><th>Liqs</th><th>Verdict</th></tr></thead><tbody>${rows}</tbody></table></div>`;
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
    row("Entry (bar open → our fill)", (e) => `${px(e.entry_open)} → ${px(e.entry_fill)}`),
    row("Stop", (e) => `${px(e.sl_px)} <span class="cap">risk ${dol(e.risk_usd)} (${pct0(e.R_pct, 2)})</span>`),
    row("Targets", (e) => (e.tp_px.length ? e.tp_px.map((v) => px(v)).join(", ") : "none, trailing stop only")),
    row("Liquidation", (e) => `${px(e.liq_px)} <span class="cap">whole ${dol(e.account, 0)} gone</span>`),
    row("How it ended", (e) => e.legs.map((l) => `${l.why} at ${px(l.px)} (${Math.round(l.share * 100)}%)`).join("<br>") + `<br><span class="cap">held ${e.held_bars.toFixed(1)} bars</span>`),
    row("Price result, after slippage", (e) => `<span class="${cls(e.gross_usd)}">${sdol(e.gross_usd)}</span>`),
    row("Taker fees", (e) => `<span class="num-r">${sdol(-e.fees_usd)}</span>`),
    row("Funding", (e) => `<span class="${e.funding_usd > 0 ? "num-r" : "num-g"}">${sdol(-e.funding_usd, 3)}</span>`),
    row("<b>$100 became</b>", (e) => `<b class="${cls(e.pnl_usd)}">${dol(e.final_usd)}</b> <span class="cap">(${sdol(e.pnl_usd)})</span>`),
  ].join("");
  return `<div class="t-wrap"><table class="ex"><caption class="sr">Worked examples</caption><thead><tr><th></th>${ex.map((_, i) => `<th>Trade ${i + 1}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>
  <p class="cap">Table E. Real trades from the backtest, each replayed on a fresh $100 account at 10× (so $1,000 notional), not compounded. They are the middle trade of their group, not the best or worst. Slippage is already inside the price result. Funding is what the hourly rate cost while the trade was open (a minus sign in green means it paid us).</p>`;
}

function renderBacktest(bt, err) {
  const root = $("#backtest");
  if (err) { root.innerHTML = errorBlock(`Could not load <code>data/backtest.json</code>: ${err.message}`); return; }
  const v = bt.verdict, bv = BT_VERDICT[v.key], W = bt.window, pl = bt.pool;
  const winLab = bt.variants[bt.winner].label;
  root.innerHTML = `
    <div class="block">${heading(2, "h-verdict", "The verdict", "ink", 31)}
      <div class="verdict-big">${H(bv[0], bv[1], bv[2])}${H(bv[3], bv[4], bv[5], "sub")}</div>
      <p class="lede">${v.printed} of ${v.cells} asset and timeframe cells came out profitable and held up: positive over the whole window, positive on the second half, at least 30 trades, and better than 90% of coin-flip runs using the same exits. ${v.positive} cells made money on 10 or more trades and ${v.bad} lost money. Exit model used: <b>${winLab}</b>, picked on the first half of the data. ${W.days.toFixed(1)} days of data is a short window, and it is one market regime.</p>
      <p class="cap">Window: ${dayStamp(W.from_ms)} to ${dayStamp(W.to_ms)} UTC (${W.days.toFixed(1)} days). Pool: ${pl.wallets} wallets, of which about ${pl.avg_top_size.toFixed(0)} are in the herd at any time. Reading rule for the verdict is on the Method tab.</p></div>
    <div class="block rule-top">${heading(2, "h-results", "Does it print or get rekt?", "ink", 32)}
      ${COINS.map((c, i) => `<div style="margin-top:24px">${H(`coin-${c.toLowerCase()}`, "blue", c, "coinbt")}${mainTable(bt, c)}</div>`).join("")}
      <p class="cap">Table R. Every row starts from a $100 account. Exit model: ${winLab}. 10× leverage, taker fees, slippage and funding charged. Max drawdown is measured on closed-trade equity, so an intra-trade swing is not in it; the liquidation column counts the worst case. Sharpe is shown only with 30 or more trades, otherwise n/a. "Second half" is the out-of-sample half. "Flips beating it" is the share of ${bt.params.random_runs} coin-flip runs that returned at least as much as the herd.</p></div>
    <div class="block rule-top">${heading(2, "h-curves", "Equity curves", "ink", 33)}
      ${COINS.map((c) => `<div style="margin-top:24px">${H(`coin-${c.toLowerCase()}`, "blue", c, "coinbt")}<figure>${curves(bt, c)}<figcaption>Fig. B${c === "HYPE" ? "1" : "2"}. ${c}: a $100 account following the strategy at 10× (blue) against $100 just holding the coin at 1× (dashed), on a log scale. Each panel is one timeframe.</figcaption></figure></div>`).join("")}</div>
    <div class="block rule-top">${heading(2, "h-examples", "Three real trades, 100 bucks each", "ink", 38)}${examplesBlock(bt)}</div>
    <div class="block rule-top">${heading(2, "h-variants", "Which exit won", "ink", 34)}${variantTable(bt)}</div>
    <div class="block rule-top">${heading(2, "h-baselines", "Versus coin flips", "ink", 35)}${baselineTable(bt)}</div>
    <div class="block rule-top">${heading(2, "h-bias", "The bias we know about", "ink", 36)}${biasTable(bt)}</div>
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
        `<b>Short window.</b> ${bt ? W.days.toFixed(0) : "A few"} days is one regime. A result here can flip in the next month.`,
        "<b>Survivorship.</b> The pool is drawn from wallets that are active and funded today. Wallets that blew up and stopped trading are mostly missing, which flatters following the herd. Direction of the bias: toward looking better than it is.",
        "<b>Equity scale.</b> Historic account equity is not public. Conviction weights use the equity at fetch time. Direction and rank never use the future; only the size scale does.",
        "<b>Rolling rank, not the live rank.</b> The backtest ranks wallets by realised PnL over the prior 7 days (closed PnL minus fees, no funding, no open PnL). Live uses one-month perp PnL from the portfolio endpoint. They are close cousins, not the same list.",
        "<b>The wallet check is weaker in the backtest.</b> It runs on fill-level PnL, HYPE and SOL hold times and the HYPE-versus-SOL hedge only. The stored pool has no maker share, deposits, other coins or unrealised PnL, so the live check is stricter than the one that was backtested. The clean herd is also thin: only about 7% of pool wallets pass at any time, so the backtest clean herd has a median of a few dozen voters and a floor of 3.",
        "<b>Smaller herd than live.</b> The pool is a roughly 16% random sample, so the backtest herd is smaller. The live floor of 8 voters becomes 5 in the backtest. The ranking selectivity (top 25% of a 16% sample) is about the same as the live top 500.",
        "<b>Execution.</b> Fills are assumed at the next 15-minute open, stops at the stop price with slippage, targets at the target price. Real books gap. A stop and a target in the same candle resolves to the stop. Funding on partially closed positions is charged on the full size, a small overstatement.",
        "<b>Drawdown is closed-trade.</b> Intra-trade swings are not in max drawdown. Liquidations are counted separately.",
        "<b>Selection.</b> The exit model was picked on the first half and judged on the second half; nothing else was tuned on this data. Fade-the-herd and the lookahead rank are shown as diagnostics, not as strategies.",
        "<b>Not financial advice.</b> The backtest shows what would have happened, not what will.",
      ])}</div>
    ${nfaBlock()}`;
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
async function boot() {
  initTabs();
  for (const t of document.querySelectorAll("nav.tabs .ul")) t.innerHTML = underline(90, 14, C.blue, 7 + t.parentElement.dataset.tab.length);
  let bt = null, btErr = null, edge = null, edgeErr = null;
  try { bt = await getJSON("data/backtest.json"); } catch (e) { btErr = e; }
  try { edge = await getJSON("data/edge.json"); } catch (e) { edgeErr = e; }
  const kit = makeKit({ H, nf, pct, pct0, dol, sdol, cls, heading, nfaBlock });
  renderStrategy(bt);
  renderMethod(bt);
  renderBacktest(bt, btErr);
  try { renderJournal(await getJSON("data/journal.json")); } catch (e) { renderJournal(null); }
  let live = null;
  try { live = await getJSON("data/herd.json"); } catch (e) { /* renderLive shows the error */ }
  const el = $("#edge");
  if (edge) el.innerHTML = kit.renderEdge(edge, live, bt);
  else el.innerHTML = errorBlock(`Could not load <code>data/edge.json</code>: ${edgeErr ? edgeErr.message : "unknown"}`);
  await renderLive(bt, edge, kit);
}
boot();
