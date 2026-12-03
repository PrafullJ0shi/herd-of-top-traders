/* Verified traders meter: long / short / doing nothing across every verified wallet.
   Separate from the live meter in js/meter.js (data/meter.json, v1-30). Paper / untested, not advice. */
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
const pct = (x, d = 1) => (x == null || isNaN(x) ? "–" : `${(100 * x).toFixed(d)}%`);
function usd(n, signed = false) {
  if (n == null || isNaN(n)) return "–";
  const a = Math.abs(n), s = signed ? (n > 0 ? "+" : n < 0 ? "−" : "") : n < 0 ? "−" : "";
  if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `${s}$${(a / 1e3).toFixed(a >= 1e4 ? 0 : 1)}K`;
  return `${s}$${a.toFixed(0)}`;
}

const CSS = `
#verified-meter .vm-paper{font:500 13px/1.4 "IBM Plex Sans",sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--muted,#5D5A53);margin:0 0 16px}
#verified-meter .vm-lead{font:400 16px/1.5 "IBM Plex Sans",sans-serif;margin:0 0 20px;max-width:62ch}
#verified-meter .vm-grid{display:grid;grid-template-columns:1fr 1fr;gap:32px;margin:0 0 16px}
#verified-meter .vm-coin{border-top:1px solid currentColor;padding-top:12px}
#verified-meter .vm-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:0 0 12px}
#verified-meter .vm-head h3{font:600 22px/1.2 "Source Serif 4",Georgia,serif;margin:0}
#verified-meter .vm-net{font:500 14px/1.3 "IBM Plex Sans",sans-serif;font-variant-numeric:tabular-nums}
#verified-meter .vm-net.short{color:var(--accent,#A3123A)}
#verified-meter .vm-counts{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:0 0 14px}
#verified-meter .vm-counts div{min-width:0}
#verified-meter .vm-k{font:500 12px/1.2 "IBM Plex Sans",sans-serif;color:var(--muted,#5D5A53);margin:0 0 4px}
#verified-meter .vm-n{font:600 28px/1 "Source Serif 4",Georgia,serif;font-variant-numeric:tabular-nums;margin:0}
#verified-meter .vm-p{font:400 13px/1.3 "IBM Plex Sans",sans-serif;color:var(--muted,#5D5A53);margin:4px 0 0;font-variant-numeric:tabular-nums}
#verified-meter .vm-bar{display:flex;height:10px;background:var(--paper-2,#F1EEE6);margin:0 0 6px;width:100%}
#verified-meter .vm-bar > i{display:block;height:100%}
#verified-meter .vm-bar .s{background:var(--accent,#A3123A)}
#verified-meter .vm-bar .l{background:var(--ink,#1B1A18)}
#verified-meter .vm-bar .f{background:var(--mid,#B9B3A7)}
#verified-meter .vm-key{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0 0 12px;font:400 12px/1.3 "IBM Plex Sans",sans-serif;color:var(--muted,#5D5A53)}
#verified-meter .vm-key i{display:inline-block;width:8px;height:8px;margin-right:6px;vertical-align:middle}
#verified-meter .vm-key .s{background:var(--accent,#A3123A)}
#verified-meter .vm-key .l{background:var(--ink,#1B1A18)}
#verified-meter .vm-key .f{background:var(--mid,#B9B3A7)}
#verified-meter .vm-usd{display:grid;grid-template-columns:1fr 1fr;gap:8px 16px;margin:0;font:400 14px/1.4 "IBM Plex Sans",sans-serif;font-variant-numeric:tabular-nums}
#verified-meter .vm-usd dt{color:var(--muted,#5D5A53);font-weight:500}
#verified-meter .vm-usd dd{margin:0}
#verified-meter .vm-cap{font:400 13px/1.45 "IBM Plex Sans",sans-serif;color:var(--muted,#5D5A53);margin:8px 0 0}
@media (max-width:720px){#verified-meter .vm-grid{grid-template-columns:1fr;gap:24px}}`;

function bar(c) {
  const tot = (c.long || 0) + (c.short || 0) + (c.flat || 0) + (c.pending || 0);
  if (!tot) return "";
  const w = (n) => `${((n || 0) / tot) * 100}%`;
  return `<div class="vm-bar" role="img" aria-label="${int(c.short)} short, ${int(c.long)} long, ${int(c.flat)} doing nothing">`
    + `<i class="s" style="width:${w(c.short)}"></i><i class="l" style="width:${w(c.long)}"></i><i class="f" style="width:${w(c.flat)}"></i></div>`
    + `<p class="vm-key"><span><i class="s"></i>short</span><span><i class="l"></i>long</span><span><i class="f"></i>doing nothing</span></p>`;
}

function coin(name, c) {
  const net = c.net_usd || 0;
  const pending = c.pending ? `<p class="vm-p">${int(c.pending)} not yet read, not counted as doing nothing.</p>` : "";
  return `<article class="vm-coin">
    <div class="vm-head"><h3>${esc(name)}</h3><span class="vm-net${net < 0 ? " short" : ""}">${net < 0 ? "net short" : net > 0 ? "net long" : "net flat"} ${usd(Math.abs(net))}</span></div>
    ${bar(c)}
    <div class="vm-counts">
      <div><p class="vm-k">Long</p><p class="vm-n">${int(c.long)}</p><p class="vm-p">${pct(c.long_share)} of verified · ${usd(c.long_usd)}</p></div>
      <div><p class="vm-k">Short</p><p class="vm-n">${int(c.short)}</p><p class="vm-p">${pct(c.short_share)} of verified · ${usd(c.short_usd)}</p></div>
      <div><p class="vm-k">Doing nothing</p><p class="vm-n">${int(c.flat)}</p><p class="vm-p">${pct(c.flat_share)} of verified</p></div>
    </div>
    ${pending}
  </article>`;
}

async function render() {
  const el = document.getElementById("verified-meter");
  if (!el) return;
  if (!document.getElementById("vm-css")) {
    const st = document.createElement("style"); st.id = "vm-css"; st.textContent = CSS; document.head.appendChild(st);
  }
  try {
    const r = await fetch("data/verified_meter.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(`verified_meter: HTTP ${r.status}`);
    const d = await r.json();
    const n = int(d.wallets);
    el.innerHTML = `<div class="sheet">
      <p class="vm-paper">${esc(d.label || "paper / untested, not advice")}</p>
      <p class="vm-lead">Of ${n} verified wallets (${int(d.strict)} strict, ${int(d.probable)} probable): how many are long, short, or doing nothing in each coin. Built ${esc(d.built_at_ist)}. This is not the live BUY, SELL or WAIT meter and is not a trade call.</p>
      <div class="vm-grid">${["HYPE", "SOL"].map((c) => d.coins?.[c] ? coin(c, d.coins[c]) : "").join("")}</div>
      <p class="vm-cap">${esc(d.note || "")} Raw counts: <a href="data/verified_meter.json">verified_meter.json</a>.</p>
    </div>`;
    el.removeAttribute("aria-busy");
  } catch (e) {
    el.removeAttribute("aria-busy");
    el.innerHTML = `<p class="note">Could not load the Verified traders meter (${esc(e.message || e)}). The raw file is linked in the footer.</p>`;
  }
}
render();
