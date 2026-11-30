/* First screen: one plain card per coin saying BUY, SELL or WAIT, read from data/meter.json, with a one-line why from
   data/signals_now.json and the trade plan (entry, stop, TP1, TP2). Plain words only; terms carry a small tooltip. */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const get = (f) => fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(f))));
const price = (x) => (x == null ? "–" : `$${x >= 1000 ? Math.round(x).toLocaleString("en-US") : x.toFixed(2)}`);

export const GLOSS = {
  buy: "Buy (go long): you make money if the price goes up.",
  sell: "Sell (go short): you make money if the price goes down.",
  wait: "Wait: no clear signal, so no trade. Check again later.",
  long: "Long: a bet that the price goes up.",
  short: "Short: a bet that the price goes down.",
  entry: "Entry: the price you get in at.",
  stop: "Stop (stop-loss): the price where you get out if you are wrong, so the loss stays small.",
  tp: "TP (take profit): a price where you cash in. Sell half at TP1, the rest at TP2.",
  funding: "Funding: a small fee paid every hour between longs and shorts on Hyperliquid.",
  herd: "The herd: the real traders we track on Hyperliquid. The most reliable are the ones that kept making money after we picked them; the cards count those.",
};
export const term = (k, text) => `<span class="gl" tabindex="0" role="note" data-tip="${esc(GLOSS[k])}" aria-label="${esc(text)}. ${esc(GLOSS[k])}">${esc(text)}</span>`;

const WORD = { BUY: "BUY", SELL: "SELL", NEUTRAL: "WAIT" };
const SUB = { BUY: "bet the price goes up", SELL: "bet the price goes down", NEUTRAL: "no clear move right now" };

function why(coin, label, p) {
  const n = p?.voters || 0, L = p?.long || 0, S = p?.short || 0;
  const count = n ? `${L} betting up, ${S} betting down` : "none of them hold it right now";
  if (label === "BUY") return L > S ? `${L} of the ${n} most reliable traders holding ${coin} are betting it goes up.` : `Most of the signals we track point up. Most reliable traders holding ${coin}: ${count}.`;
  if (label === "SELL") return S > L ? `${S} of the ${n} most reliable traders holding ${coin} are betting it goes down.` : `Most of the signals we track point down. Most reliable traders holding ${coin}: ${count}.`;
  return `The signals are mixed, so there is no clear trade. Most reliable traders holding ${coin}: ${count}.`;
}

function recordLine(rec) {
  const t = rec?.totals;
  if (!t) return "";
  const wins = t.wins_after_costs ?? t.wins ?? 0;
  const closed = t.closed ?? 0;
  const losses = Math.max(0, closed - wins);
  const net = t.net_pct_after_costs ?? t.net_pct;
  const bits = [];
  if (closed) {
    bits.push(`${wins} win${wins === 1 ? "" : "s"}, ${losses} loss${losses === 1 ? "" : "es"}`);
    if (net != null) bits.push(`${net > 0 ? "+" : net < 0 ? "−" : ""}${Math.abs(net).toFixed(2)}% after costs`);
  } else {
    bits.push("no closed signals yet");
  }
  if (t.open) bits.push(`${t.open} open`);
  if (t.void) bits.push(`${t.void} order${t.void === 1 ? "" : "s"} never filled`);
  return `<p class="call-rec">Our record so far: ${bits.join("; ")}. <a href="#x-signals">See Our signals</a>.</p>`;
}

function card(coin, m, s, rec) {
  const c = m.coins?.[coin], p = s.coins?.[coin]?.persistent;
  if (!c) return `<article class="call sheet"><h2 class="call-coin">${coin}</h2><p>No reading yet.</p></article>`;
  const lab = c.label in WORD ? c.label : "NEUTRAL", word = WORD[lab], pl = c.plan;
  const key = lab === "BUY" ? "buy" : lab === "SELL" ? "sell" : "wait";
  let body = `<p class="call-why">${esc(why(coin, lab, p))}</p>`;
  if (lab !== "NEUTRAL" && pl) {
    body += `<dl class="call-plan">
      <div><dt>${term("entry", "Entry")}</dt><dd>${price(pl.entry)}</dd></div>
      <div class="stop"><dt>${term("stop", "Stop")}</dt><dd>${price(pl.stop)}</dd></div>
      <div><dt>${term("tp", "TP1")}</dt><dd>${price(pl.tp1)}</dd></div>
      <div><dt>${term("tp", "TP2")}</dt><dd>${price(pl.tp2)}</dd></div></dl>
      <p class="call-rule">Take half at TP1, then move your stop to your entry price. The stop is ${pl.stop_pct?.toFixed(1) ?? "–"}% away.</p>`;
    body += recordLine(rec);
  } else if (lab !== "NEUTRAL") {
    body += `<p class="call-rule">No trade plan for this reading yet.</p>`;
    body += recordLine(rec);
  } else {
    body += `<p class="call-rule">Nothing to do. This card updates every 10 to 15 minutes.</p>`;
  }
  const L = p?.long || 0, S = p?.short || 0, n = L + S;
  const bar = n ? `<div class="call-bar" role="img" aria-label="Most reliable traders holding ${coin}: ${S} betting down, ${L} betting up">
      <span class="b-s" style="flex:${S}"></span><span class="b-l" style="flex:${L}"></span></div>
      <p class="call-barkey"><span>${S} betting down</span><span>${L} betting up</span></p>` : "";
  return `<article id="call-${coin}" class="call sheet tilt call-${key}" aria-label="${coin}: ${word}">
    <header class="call-top"><h2 class="call-coin">${coin}</h2><span class="call-px">now ${price(c.mark)}</span></header>
    <p class="call-word">${term(key, word)}<span class="call-sub">${SUB[lab]}</span></p>
    ${body}
    <div class="call-chart" data-coin="${coin}" aria-label="${coin} price, last 3 days, hourly${pl && lab !== "NEUTRAL" ? ", with the entry, stop and targets marked" : ""}" role="img"></div>
    ${bar}
  </article>`;
}

/* price chart: 3 days of hourly candles from Hyperliquid's public API, with the plan drawn as price lines (TradingView lightweight-charts, Apache-2.0) */
async function chart(coin, c) {
  const el = document.querySelector(`.call-chart[data-coin="${coin}"]`), LC = window.LightweightCharts;
  if (!el || !LC) { el?.remove(); return; }
  let rows;
  try {
    const r = await fetch("https://api.hyperliquid.xyz/info", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ type: "candleSnapshot", req: { coin, interval: "1h", startTime: Date.now() - 3 * 864e5 } }) });
    rows = await r.json();
  } catch { el.remove(); return; }
  if (!Array.isArray(rows) || !rows.length) { el.remove(); return; }
  const plot = document.createElement("div");
  plot.className = "chart-plot";
  el.appendChild(plot);
  const ink = "#1B1A18", acc = "#A3123A", mut = "#5D5A53";
  const ch = LC.createChart(plot, {
    autoSize: true, height: el.clientHeight || 150,
    layout: { background: { type: "solid", color: "transparent" }, textColor: mut, fontFamily: "IBM Plex Sans, sans-serif", fontSize: 11, attributionLogo: false },
    grid: { vertLines: { visible: false }, horzLines: { color: "rgba(27,26,24,.07)" } },
    rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false, timeVisible: true, secondsVisible: false },
    handleScroll: false, handleScale: false, crosshair: { mode: 1 },
  });
  const pl0 = c?.label !== "NEUTRAL" ? c?.plan : null, lv = pl0 ? [pl0.stop, pl0.tp1, pl0.tp2].filter((x) => x != null) : [];
  const s = ch.addSeries(LC.CandlestickSeries, { autoscaleInfoProvider: (orig) => { const r = orig(); if (!r || !lv.length) return r; return { priceRange: { minValue: Math.min(r.priceRange.minValue, ...lv), maxValue: Math.max(r.priceRange.maxValue, ...lv) } }; }, upColor: "rgba(0,0,0,0)", borderUpColor: ink, wickUpColor: ink, downColor: mut, borderDownColor: mut, wickDownColor: mut, priceLineVisible: false });
  const off = 5.5 * 3600; // show times in IST
  s.setData(rows.map((k) => ({ time: Math.floor(k.t / 1000) + off, open: +k.o, high: +k.h, low: +k.l, close: +k.c })));
  const pl = c?.plan;
  const labs = [];
  if (pl && c.label !== "NEUTRAL") {
    const line = (px, title, color, style) => {
      s.createPriceLine({ price: px, title: "", color, lineWidth: 1, lineStyle: style, axisLabelVisible: false });
      labs.push({ price: px, title, color });
    };
    line(pl.entry, "Entry", ink, 0); line(pl.stop, "Stop", acc, 2); line(pl.tp1, "TP1", ink, 1); line(pl.tp2, "TP2", ink, 1);
  }
  ch.timeScale().fitContent();
  if (labs.length) spreadLabels(el, s, labs);
}

/* Place title labels on the chart and nudge them apart so Stop and Entry never sit on top of each other. */
function spreadLabels(el, series, items) {
  el.style.position = "relative";
  el.classList.add("has-labs");
  let box = el.querySelector(".chart-labs");
  if (!box) {
    box = document.createElement("div");
    box.className = "chart-labs";
    box.setAttribute("aria-hidden", "true");
    el.prepend(box);
  }
  const place = () => {
    const plot = el.querySelector(".chart-plot") || el;
    const h = plot.clientHeight || el.clientHeight || 0;
    if (!h) return;
    const labs = items.map((it) => {
      const y = series.priceToCoordinate(it.price);
      return y == null ? null : { ...it, y };
    }).filter(Boolean).sort((a, b) => a.y - b.y);
    const gap = 14, pad = 8;
    for (let i = 1; i < labs.length; i++) {
      if (labs[i].y < labs[i - 1].y + gap) labs[i].y = labs[i - 1].y + gap;
    }
    if (labs.length && labs[labs.length - 1].y > h - pad) {
      const over = labs[labs.length - 1].y - (h - pad);
      for (const L of labs) L.y -= over;
    }
    for (let i = labs.length - 2; i >= 0; i--) {
      if (labs[i].y > labs[i + 1].y - gap) labs[i].y = labs[i + 1].y - gap;
    }
    if (labs.length && labs[0].y < pad) {
      const under = pad - labs[0].y;
      for (const L of labs) L.y += under;
      if (labs[labs.length - 1].y > h - pad) {
        const span = Math.max(1, labs[labs.length - 1].y - labs[0].y);
        const room = Math.max(gap, h - 2 * pad);
        const scale = room / span;
        const y0 = labs[0].y;
        for (const L of labs) L.y = pad + (L.y - y0) * scale;
      }
    }
    box.innerHTML = labs.map((L) => `<span class="clab" style="top:${L.y}px;color:${L.color}">${L.title}</span>`).join("");
  };
  place();
  requestAnimationFrame(place);
  if (typeof ResizeObserver !== "undefined") new ResizeObserver(place).observe(el);
}

/* leaderboard: the followed traders with the most 30-day profit after fees */
async function board() {
  const el = $("board-body"); if (!el) return;
  try {
    const tp = await get("trader_pnl");
    const ws = (tp.wallets || []).filter((w) => w.pnl_30d_after_fees != null).sort((a, b) => b.pnl_30d_after_fees - a.pnl_30d_after_fees).slice(0, 10);
    const usd = (x) => (x == null ? "–" : `${x < 0 ? "−" : ""}$${Math.abs(x) >= 1e6 ? (Math.abs(x) / 1e6).toFixed(2) + "M" : Math.abs(x) >= 1e3 ? Math.round(Math.abs(x) / 1e3) + "K" : Math.round(Math.abs(x))}`);
    const pc = (x) => (x == null ? "–" : `${Math.round(x * 100)}%`);
    const rows = ws.map((w, i) => `<tr><td class="r">${i + 1}</td><td><code>${esc(w.a)}</code></td><td class="r"><b>${usd(w.pnl_30d_after_fees)}</b></td><td class="r">${usd(w.equity)}</td><td class="r">${pc(w.win_rate)}</td><td class="r">${pc(w.green_day_share)}</td></tr>`).join("");
    el.innerHTML = `<div class="sheet reveal"><div class="t-scroll"><table class="tbl board" aria-label="Leaderboard">
      <thead><tr><th class="r">#</th><th>Wallet</th><th class="r">Profit, 30 days</th><th class="r">Account size</th><th class="r">Winning trades</th><th class="r">Days in profit</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="cap">Profit is after trading fees. A big profit on a small account usually means money was taken out. Past profit does not predict future profit. ${fmtN(tp.n || (tp.wallets || []).length)} traders tracked; updated ${esc(tp.updated_ist || "")}. Full list: <a href="data/trader_pnl.json">trader_pnl.json</a>.</p></div>`;
    el.removeAttribute("aria-busy"); window.FX?.watch(el);
  } catch { el.innerHTML = `<p class="cap">The leaderboard could not be loaded.</p>`; }
}
const fmtN = (n) => Number(n).toLocaleString("en-US");

function glossary() {
  const dl = $("gloss-list"); if (!dl) return;
  const show = [["buy", "BUY"], ["sell", "SELL"], ["wait", "WAIT"], ["long", "Long"], ["short", "Short"], ["entry", "Entry"], ["stop", "Stop"], ["tp", "TP1, TP2"], ["funding", "Funding"], ["herd", "Herd"]];
  dl.innerHTML = show.map(([k, t]) => `<div><dt>${t}</dt><dd>${esc(GLOSS[k].replace(/^[^:]+:\s*/, ""))}</dd></div>`).join("");
}

async function main() {
  glossary(); board();
  const box = $("calls"); if (!box) return;
  try {
    const [m, s, rec] = await Promise.all([get("meter"), get("signals_now"), get("signal_record").catch(() => null)]);
    box.innerHTML = card("HYPE", m, s, rec) + card("SOL", m, s, rec);
    const vs = $("verdicts");
    if (vs) vs.innerHTML = ["HYPE", "SOL"].map((c) => { const l = m.coins?.[c]?.label in WORD ? m.coins[c].label : "NEUTRAL"; return `<a href="#call-${c}" class="v-${WORD[l].toLowerCase()}">${c} <b>${WORD[l]}</b></a>`; }).join("");
    box.removeAttribute("aria-busy");
    window.FX?.watch(box);
    for (const coin of ["HYPE", "SOL"]) chart(coin, m.coins?.[coin]);
    const u = $("calls-when"); if (u) u.textContent = `Updated ${m.built_at_ist}`;
  } catch {
    box.innerHTML = `<p class="call-err">The latest reading could not be loaded. Reload the page in a minute.</p>`;
  }
  // tooltips: tap toggles on touch screens, Escape closes
  document.addEventListener("click", (e) => { const g = e.target.closest(".gl"); document.querySelectorAll(".gl.open").forEach((x) => x !== g && x.classList.remove("open")); if (g) g.classList.toggle("open"); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".gl.open").forEach((x) => x.classList.remove("open")); });
}
main();
