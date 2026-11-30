/* "Our signals": the public track record from data/signal_record.json (built by scripts/signal_record.py on each publish).
   Prices, times, R and percent only. Paper / untested, not advice. */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const px = (x) => (x == null ? `<span class="unk" title="not recorded">not recorded</span>` : (+x).toFixed(x >= 100 ? 2 : 3));
const sgn = (x, d = 2, u = "") => (x == null ? "–" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}${u}`);
const cls = (x) => (x == null ? "" : x > 0 ? "up" : x < 0 ? "dn" : "");
const GROUP = { chat: "Sent in chat", meter: "Meter", call: "Live call", scalp: "Scalp setup" };
const STAT = (s) => (s === "void" ? "st-void" : s.startsWith("open") ? "st-open" : s === "stopped" ? "st-loss" : "st-done");
const STATUS_LABEL = (s) => (s === "void" ? "order never filled" : s);

function rows(list) {
  return list.slice().reverse().map((r) => {
    const side = r.side === "LONG" ? "BUY" : "SELL";
    const np = r.net_pct ?? r.result_pct, nr = r.net_r ?? r.result_r, net = r.net_pct != null;
    const main = nr != null ? `${sgn(nr, 2, " R")} · ${sgn(np, 2, "%")}` : sgn(np, 2, "%");
    const res = r.status === "void" ? "–" : `<b class="${cls(np)}">${main}</b><span class="sub">${net ? `after costs; before: ${r.result_r != null ? sgn(r.result_r, 2, " R") + " · " : ""}${sgn(r.result_pct, 2, "%")}` : "before costs"}</span>`;
    const note = r.note ? `<span class="sub">${esc(String(r.note).replace(/\bvoid\b/gi, "order never filled"))}</span>` : "";
    return `<tr><td><span class="nw">${esc(r.time_ist.replace(" 2026", ""))}</span><span class="sub">${esc(GROUP[r.group] || r.group)}</span></td>
      <td><b>${esc(r.coin)}</b> <span class="side ${side === "BUY" ? "up" : "dn"}">${side}</span><span class="sub">${esc(String(r.source || "").replace(/^chat:\s*/, ""))}</span>${note}</td>
      <td class="r" data-l="Entry">${px(r.entry)}${r.exit != null ? `<span class="sub">exit ${px(r.exit)}</span>` : ""}</td><td class="r" data-l="Stop">${px(r.stop)}</td><td class="r" data-l="TP1">${px(r.tp1)}</td><td class="r" data-l="TP2">${px(r.tp2)}</td>
      <td data-l="Status"><span class="st ${STAT(r.status)}">${esc(STATUS_LABEL(r.status))}</span></td><td class="r" data-l="Result">${res}</td></tr>`;
  }).join("");
}

function table(list, label) {
  return `<div class="t-scroll"><table class="tbl sigtbl" aria-label="${esc(label)}"><thead><tr><th>Time (IST)</th><th>Signal</th><th class="r">Entry</th><th class="r">Stop</th><th class="r">TP1</th><th class="r">TP2</th><th>Status</th><th class="r">Result (after costs)</th></tr></thead><tbody>${rows(list)}</tbody></table></div>`;
}

const stat = (n, l, c = "") => `<div class="sigstat"><b class="${c}">${n}</b><span>${l}</span></div>`;

(async () => {
  const el = $("sig-body");
  if (!el) return;
  try {
    const d = await fetch("data/signal_record.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject()));
    const t = d.totals, ts = d.totals_scalp;
    const sent = d.rows.filter((r) => r.group !== "scalp"), scalp = d.rows.filter((r) => r.group === "scalp");
    el.innerHTML = `<div class="sheet">
      <div class="sigstats">${stat(t.signals, "signals")}${stat(t.wins_after_costs ?? t.wins, "wins", "up")}${stat(t.closed - (t.wins_after_costs ?? t.wins), "losses", t.closed - (t.wins_after_costs ?? t.wins) ? "dn" : "")}${stat(sgn(t.net_pct_after_costs ?? t.net_pct, 2, "%"), "net, after costs", cls(t.net_pct_after_costs ?? t.net_pct))}${stat(t.r_counted ? sgn(t.net_r_after_costs, 2, " R") : "–", t.r_counted ? "net R, after costs" : "net R: no stop was recorded")}${stat(t.open, "open")}${stat(t.void, "order never filled")}</div>
      <p class="sigstats-head">Automatic scalp setups, logged, not sent</p>
      <div class="sigstats sigstats-scalp">${stat(ts.signals, "scalp setups")}${stat(ts.wins_after_costs ?? ts.wins, "scalp wins", (ts.wins_after_costs ?? ts.wins) ? "up" : "")}${stat(ts.closed - (ts.wins_after_costs ?? ts.wins), "scalp losses", ts.closed - (ts.wins_after_costs ?? ts.wins) ? "dn" : "")}${stat(sgn(ts.net_pct_after_costs ?? ts.net_pct, 2, "%"), "scalp net, after costs", cls(ts.net_pct_after_costs ?? ts.net_pct))}${stat(ts.r_counted ? sgn(ts.net_r_after_costs ?? ts.net_r, 2, " R") : "–", "scalp net R, after costs")}</div>
      ${table(sent, "Signals sent and meter calls")}
      <details class="sigmore"><summary>Automatic scalp setups in full: ${ts.signals} setups, ${ts.wins} wins, ${ts.losses} losses, ${sgn(ts.net_r_after_costs ?? ts.net_r, 2, " R")} after costs</summary>${table(scalp, "Automatic scalp setups")}</details>
      <p class="cap"><b>How it is graded.</b> ${esc(d.method)} Updated ${esc(d.built_at_ist)}. Download: <a href="data/signal_record.json" download>JSON</a> · <a href="data/signal_record.csv" download>CSV</a>. ${esc(d.label)}.</p>
    </div>`;
  } catch {
    el.innerHTML = `<p class="cap">The signal record could not be loaded. Try again in a minute.</p>`;
  }
  el.setAttribute("aria-busy", "false");
})();
