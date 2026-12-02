/* Funnel fold: how the wallet database is sorted into real traders and the groups left out, by reason, hold time and coin mix.
   Reads data/funnel.json (built by research/funnel_aggregate.py). Aggregates only: no address, no short address, no per-wallet row.
   Drawing rules: DESIGN.md (one accent, paper and ink, no gradient or shadow, orthogonal bars, IBM Plex Sans). */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
const pc = (x, d = 0) => (x == null ? "–" : `${(100 * x).toFixed(d)}%`);
const hrs = (h) => (h == null ? "–" : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${h.toFixed(1)} h` : `${(h / 24).toFixed(1)} days`);
const T = (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-family="IBM Plex Sans, sans-serif" font-size="${o.size || 13}" font-weight="${o.w || 400}" text-anchor="${o.a || "start"}" style="fill:${o.fill || "var(--ink)"}">${esc(s)}</text>`;

function stageDiagram(stages) {
  const W = 760, L = 268, R = 150, bw = W - L - R, rh = 32, top = 8, H = top + stages.length * rh + 8, max = Math.max(...stages.map((s) => s.wallets));
  let g = "";
  stages.forEach((s, i) => {
    const y = top + i * rh, w = Math.max(3, Math.round((bw * s.wallets) / max)), real = /^Real|^Probable/.test(s.label);
    g += T(L - 12, y + 19, s.label, { a: "end" }) + `<rect x="${L}" y="${y + 6}" width="${w}" height="20" rx="2" style="fill:${real ? "var(--accent)" : "var(--muted)"};fill-opacity:${real ? 1 : 0.55}"/>` + T(L + w + 10, y + 21, int(s.wallets), { w: 600 });
  });
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="fn-t1 fn-d1" style="min-width:${W}px;width:100%;height:auto"><title id="fn-t1">Where every wallet in the database ended up</title><desc id="fn-d1">Bars for each outcome of the screens, from the wallets still waiting in the queue to the real traders; the real-trader bars are drawn in the accent colour.</desc>`
    + `<line x1="${L}" y1="${top}" x2="${L}" y2="${H - 8}" style="stroke:var(--rule)"/>${g}</svg>`;
}

function mixDiagram(groups) {
  const W = 760, L = 268, bw = W - L - 24, rh = 36, top = 8, H = top + groups.length * rh + 30, tone = ["var(--ink)", "var(--muted)", "#8F8A7E", "var(--rule)"];
  let g = "";
  groups.forEach((gr, i) => {
    const y = top + i * rh; let x = L; const m = gr.coin_mix_by_notional;
    g += T(L - 12, y + 21, gr.label.replace("Real traders that vote in meter v3", "Real traders (vote in v3)"), { a: "end", size: 12 });
    m.slice(0, 3).concat([["all other coins", 1 - m.slice(0, 3).reduce((a, b) => a + b[1], 0)]]).forEach(([c, v], k) => {
      const w = Math.round(bw * v), hype = c === "HYPE";
      if (w < 1) return;
      g += `<rect x="${x}" y="${y + 6}" width="${w}" height="22" style="fill:${hype ? "var(--accent)" : tone[k]};fill-opacity:${k === 3 && !hype ? 0.6 : 1}"/>` + (w > 54 ? T(x + 6, y + 21, `${c === "all other coins" ? "other" : c} ${Math.round(v * 100)}%`, { size: 11, fill: k === 3 && !hype ? "var(--ink)" : "var(--paper)" }) : "");
      x += w;
    });
  });
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="fn-t2 fn-d2" style="min-width:${W}px;width:100%;height:auto"><title id="fn-t2">Coin mix by group, share of traded value</title><desc id="fn-d2">One bar per group showing the three biggest coins by traded value and the rest; HYPE, where it is one of the three, is drawn in the accent colour.</desc>${g}`
    + `<text x="${L}" y="${H - 8}" font-family="IBM Plex Sans, sans-serif" font-size="11" style="fill:var(--muted)">Share of traded value, 19 Oct to 17 Nov 2026 fills, sample of up to 250 wallets per group</text></svg>`;
}

async function render() {
  const el = $("funnel-body"); if (!el) return;
  try {
    const d = await fetch("data/funnel.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`funnel.json: HTTP ${r.status}`))));
    const v = d.v3 || {}, groups = d.groups || [];
    const reasons = (d.reasons || []).filter((r) => r.wallets >= 20).map((r) => `<tr><td>${esc(r.reason)}</td><td>${esc(r.kind)}</td><td>${esc(r.outcome)}</td><td class="r">${int(r.wallets)}</td></tr>`).join("");
    const rows = groups.map((g) => `<tr><td>${esc(g.label)}</td><td class="r">${int(g.wallets_in_group_with_fills)}</td><td class="r">${g.hold_hours ? hrs(g.hold_hours.median) : "–"}</td><td class="r">${g.hold_hours ? `${hrs(g.hold_hours.p25)} to ${hrs(g.hold_hours.p75)}` : "–"}</td><td class="r">${g.median_fills_per_day}</td><td class="r">${pc(g.median_resting_order_share)}</td></tr>`).join("");
    el.innerHTML = `<div class="sheet reveal">
      <p class="verdict">Of <em>${int(d.universe)}</em> wallets, <em>${int(v.voters)}</em> are real traders that vote in meter v3. Of the ${int(v.passed_funnel)} that passed every screen, ${int(v.passed_but_mm)} were left out of v3 as market-maker or hedging accounts and ${int(v.passed_but_fake)} as fake or automated accounts.</p>
      <p>Every wallet goes through the same screens. Resting (limit) orders are counted, never held against a wallet. These are counts of what was recorded, not a claim that any group will win or lose.</p>
      <div class="t-scroll">${stageDiagram(d.stages)}</div>
      <div class="t-scroll"><table class="tbl"><caption><b>Why wallets were left out.</b> The first stored reason for each wallet. Reasons under 20 wallets are not listed.</caption><thead><tr><th>Reason</th><th>Kind</th><th>Outcome</th><th class="r">Wallets</th></tr></thead><tbody>${reasons}</tbody></table></div>
      <div class="t-scroll">${mixDiagram(groups)}</div>
      <div class="t-scroll"><table class="tbl"><caption><b>How each group trades.</b> Hold time is from opening a position to closing it back to flat, for positions opened and closed inside the ${esc(d.window)}. Medians over a sample of up to 250 wallets per group.</caption><thead><tr><th>Group</th><th class="r">Wallets with fills</th><th class="r">Median hold</th><th class="r">Middle half of holds</th><th class="r">Fills a day</th><th class="r">Resting orders</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="cap">${esc(d.note)} Updated ${esc(d.updated_ist)}. Rules: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/meter-v3-prereg.md">meter v3</a>.</p></div>`;
    el.removeAttribute("aria-busy"); window.FX?.watch(el);
  } catch (e) { el.innerHTML = `<p class="cap">This part could not be loaded (${esc(e?.message || e)}).</p>`; el.removeAttribute("aria-busy"); }
}
render();
