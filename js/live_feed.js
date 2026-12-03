/** Live feed of verified, profitable and (lagging) universe wallet moves. Paper / untested, not advice. */
const REFRESH_MS = 60_000;
const LABEL = "paper / untested, not advice";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function usd(x) {
  if (x == null || x === "" || Number.isNaN(Number(x))) return "—";
  const a = Math.abs(Number(x));
  if (a >= 1e6) return `$${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `$${(a / 1e3).toFixed(1)}k`;
  return `$${a.toFixed(0)}`;
}

function num(x) {
  const n = Number(x);
  return Number.isFinite(n) ? n.toLocaleString("en-GB") : "—";
}

function px(x) {
  if (x == null || Number.isNaN(Number(x))) return "—";
  const n = Number(x);
  if (Math.abs(n) >= 1000) return n.toLocaleString("en-GB", { maximumFractionDigits: 1 });
  if (Math.abs(n) >= 1) return n.toLocaleString("en-GB", { maximumFractionDigits: 4 });
  return String(n);
}

function sizeFmt(x) {
  if (x == null || Number.isNaN(Number(x))) return "—";
  const n = Number(x);
  const a = Math.abs(n);
  const body = a >= 100 ? a.toLocaleString("en-GB", { maximumFractionDigits: 2 }) : a.toLocaleString("en-GB", { maximumFractionDigits: 6 });
  return body;
}

function coinBox(coin, windows) {
  const h = windows?.["1h"] || {};
  const d = windows?.["24h"] || {};
  const cell = (w) => `
    <p class="lf-k">Opens ${num(w.open)} · closes ${num(w.close)}</p>
    <p class="lf-k">Adds ${num(w.add)} · cuts ${num(w.cut)} · flips ${num(w.flip)}</p>
    <p class="lf-k">Long ${num(w.long)} · short ${num(w.short)}</p>`;
  return `<article class="lf-coin">
    <h3>${esc(coin)}</h3>
    <div class="lf-win"><b>Last 1 hour</b>${cell(h)}</div>
    <div class="lf-win"><b>Last 24 hours</b>${cell(d)}</div>
  </article>`;
}

function row(e, explorer) {
  const href = `${explorer || "https://app.hyperliquid.xyz/explorer/address/"}${e.wallet}`;
  const side = e.side && e.side !== "flat" ? e.side : "";
  return `<tr>
    <td data-l="When" class="nw">${esc(e.ts_ist || "")}</td>
    <td data-l="Wallet"><a href="${esc(href)}" rel="noopener noreferrer">${esc(e.short || e.wallet)}</a>
      <span class="st lf-tier lf-tier-${esc(e.tier || "universe")}">${esc(e.tier || "universe")}</span></td>
    <td data-l="Coin" class="nw">${esc(e.coin)}</td>
    <td data-l="Action" class="nw"><span class="lf-act">${esc(e.action)}</span>${side ? ` <span class="side ${side === "short" ? "dn" : "up"}">${esc(side)}</span>` : ""}</td>
    <td data-l="Size" class="r nw">${esc(sizeFmt(e.size))}</td>
    <td data-l="Notional" class="r nw">${esc(usd(e.notional))}</td>
    <td data-l="Entry" class="r nw">${esc(px(e.entry))}</td>
    <td data-l="Price" class="r nw">${esc(px(e.price))}</td>
  </tr>`;
}

function coverageLine(c) {
  if (!c) return "";
  const t = c.tiers || {};
  const v = t.verified || {};
  const g = t.good || {};
  const u = t.universe || {};
  const parts = [
    `${num(v.watched)} of ${num(v.wallets)} verified watched (${num(v.fresh)} fresh, target ${esc(v.target_refresh || "15 min")})`,
    `${num(g.watched)} of ${num(g.wallets)} good traders watched (${num(g.fresh)} fresh, target ${esc(g.target_refresh || "45 min")})`,
    `${num(u.watched)} of ${num(u.wallets)} universe wallets watched (${esc(u.target_refresh || "leftover only")}; not live)`,
  ];
  const pass = v.last_full_pass_ist
    ? `Last full verified pass ${esc(v.last_full_pass_ist)}.`
    : "No full verified pass yet.";
  const budget = c.budget
    ? ` This run used weight ${esc(c.budget.weight_this_run)} of a ${esc(c.budget.weight_per_min)}/min cap, ${esc(c.budget.fetched_this_run)} live reads, in ${esc(c.budget.duration_sec)}s.`
    : "";
  return `<p class="lf-cov">${parts.join(". ")}. ${pass}${budget}</p>`;
}

async function render() {
  const el = document.getElementById("live-feed");
  if (!el) return;
  try {
    const r = await fetch("data/live_feed.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(`live_feed: HTTP ${r.status}`);
    const d = await r.json();
    const ev = Array.isArray(d.events) ? d.events : [];
    const counts = d.counts || {};
    const coins = d.coins || ["BTC", "HYPE", "SOL", "ETH"];
    const cov = coverageLine(d.coverage);
    const stale = d.coverage?.cannot_cover
      ? `<p class="cap lf-cannot">${esc(d.coverage.cannot_cover)}</p>`
      : "";
    const table = ev.length
      ? `<div class="tblwrap"><table class="tbl sigtbl lf-tbl">
        <caption><b>Latest size changes</b>, newest first. Wallet links open the public Hyperliquid explorer. ${esc(d.label || LABEL)}.</caption>
        <thead><tr><th>When</th><th>Wallet</th><th>Coin</th><th>Action</th><th class="r">Size</th><th class="r">Notional</th><th class="r">Entry</th><th class="r">Price</th></tr></thead>
        <tbody>${ev.map((e) => row(e, d.explorer)).join("")}</tbody>
      </table></div>`
      : `<p class="note">No size changes have been recorded yet. The first run stores a baseline, and the next run starts the feed.</p>`;
    el.innerHTML = `<div class="sheet">
      <p class="lf-paper">${esc(d.label || LABEL)}</p>
      <p class="lf-lead">Position changes among wallets in our database, detected by a change in size, not by a move in mark-to-market value. Built ${esc(d.updated_ist || "")}. This is not a trade call.</p>
      <div class="lf-coins">${coins.map((c) => coinBox(c, counts[c])).join("")}</div>
      ${cov}
      ${table}
      ${stale}
      <p class="cap">The page re-reads <a href="data/live_feed.json">live_feed.json</a> every minute. The file itself updates when the watcher and the site publish run. ${esc(d.note || "")}</p>
    </div>`;
    el.removeAttribute("aria-busy");
  } catch (e) {
    el.removeAttribute("aria-busy");
    el.innerHTML = `<p class="note">Could not load the live feed (${esc(e.message || e)}). The raw file is linked in the footer.</p>`;
  }
}

render();
setInterval(render, REFRESH_MS);
