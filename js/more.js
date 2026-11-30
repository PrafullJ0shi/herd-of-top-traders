/* "More detail" folds added for the full research picture: the 30-day active-trader census, scan progress,
   calls and grades, and the research-source catalog. Every number is read from site/data at load time. */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const get = (f) => fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${f}.json: HTTP ${r.status}`))));
const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
const pc = (x, d = 1) => (x == null || isNaN(x) ? "–" : `${Number(x).toFixed(d)}%`);
const px = (x) => (x == null ? "–" : `$${x >= 100 ? x.toFixed(2) : x.toFixed(3)}`);
const R = (v) => `<td class="r">${v}</td>`;
const table = (cap, head, rows) => `<div class="t-scroll"><table class="tbl"><caption>${cap}</caption><thead><tr>${head.map((h) => (h.startsWith(">") ? `<th class="r">${h.slice(1)}</th>` : `<th>${h}</th>`)).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const fail = (el, e) => { el.innerHTML = `<p class="cap">This part could not be loaded (${esc(e?.message || e)}).</p>`; el.removeAttribute("aria-busy"); };
const done = (el) => { el.removeAttribute("aria-busy"); window.FX?.watch(el); };

async function census() {
  const el = $("census-body"); if (!el) return;
  try {
    const a = await get("hl_active_30d"), hp = a.hyperliquid_perps || {}, ap = a.all_perp_venues || {}, w = a.window || {};
    const row = (label, d, note = "") => `<tr><td>${label}${note ? `<span class="sub">${note}</span>` : ""}</td>${R(int(d.wallets_ge1))}${R(int(d.wallets_ge5))}${R(d.pct_profitable_after_fees_ge5 != null ? pc(d.pct_profitable_after_fees_ge5) : "–")}${R(int(d.wallets_ge50))}${R(d.pct_profitable_after_fees_ge50 != null ? pc(d.pct_profitable_after_fees_ge50) : "–")}</tr>`;
    el.innerHTML = `<div class="sheet reveal">
      <p class="verdict">In the last 30 days, <em>${int(hp.wallets_ge5)}</em> wallets made 5 or more trades on Hyperliquid's own futures. Only <em>${pc(hp.pct_profitable_after_fees_ge5)}</em> of them made money after fees.</p>
      <p>So about three in four active traders did not make money. That is the background for everything else here: the traders we follow are the rare ones in the profitable quarter who also look like steady, real people.</p>
      ${table(`<b>Active wallets, ${esc(w.start_utc)} to ${esc(w.end_utc)} (${w.days} days).</b> "Made money" means realised profit minus fees was above zero. Source: <a href="${esc(a.source_url)}">${esc(a.source)}</a>. Updated ${esc(a.updated_ist)}.`,
        ["Where", ">1+ trades", ">5+ trades", ">Made money (5+)", ">50+ trades", ">Made money (50+)"],
        [row("Hyperliquid futures", hp, `${int(hp.fills)} fills, ${int(hp.coins)} coins`), row("All futures venues", ap, "Hyperliquid plus the HIP-3 venues")])}
      <p class="cap">${esc(a.definition || "")} Over the whole year ${esc(a.year_window)}, ${int(a.year_unique_wallets_hyperliquid_perps)} different wallets traded Hyperliquid futures. Write-up: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/docs/hl-active-30d.md">hl-active-30d.md</a>.</p></div>`;
    done(el);
  } catch (e) { fail(el, e); }
}

async function scan() {
  const el = $("scan-body"); if (!el) return;
  try {
    const u = await get("universe"), r = u.rates_per_min || {};
    const screened = u.total - (u.unscreened ?? 0), share = screened / u.total;
    const src = Object.entries(u.by_source || {}).sort((a, b) => b[1] - a[1]);
    const name = (k) => k.replace(/^hf:/, "Hugging Face: ").replace(/^lb:/, "leaderboard, ").replace(/^social:/, "public posts: ").replace(/^web:/, "website: ").replace(/_/g, " ");
    el.innerHTML = `<div class="sheet reveal">
      <p class="verdict">${int(u.total)} addresses collected. <em>${int(screened)}</em> screened so far (${(share * 100).toFixed(1)}%), ${int(u.unscreened)} still waiting.</p>
      <div class="scanbar" role="img" aria-label="${(share * 100).toFixed(1)}% screened"><span style="width:${(share * 100).toFixed(2)}%"></span></div>
      ${table("<b>Screen stages.</b> Cheap checks first, then a trade-by-trade check on the survivors.", ["Stage", ">Wallets"], [
        ["Passed the first size check", u.stage_a_pass], ["Account under $2,000 (dropped)", u.stage_a_tiny], ["Passed the month-profit check", u.stage_b_pass], ["Failed the month-profit check", u.stage_b_fail],
        ["On the leaderboard, failed the basic check", u.leaderboard_basic_fail], ["Real traders, strict checks", u.real_humans_fastscan], ["Real traders, probable", u.probable_fastscan], ["Real traders in total", u.real_humans_total],
      ].filter((x) => x[1] != null).map(([l, v]) => `<tr><td>${l}</td>${R(int(v))}</tr>`))}
      <p class="cap">Speed right now: about ${int(+r.rate_A_per_min)} wallets a minute at the first check, ${int(+r.rate_B_per_min)} at the second, ${int(+r.rate_C_per_min)} at the trade-by-trade check. Updated ${esc(u.updated_ist)}.</p>
      ${table("<b>Where the addresses came from.</b> One address can come from several places, so these add up to more than the total.", ["Source", ">Addresses"], src.map(([k, v]) => `<tr><td>${esc(name(k))}</td>${R(int(v))}</tr>`))}</div>`;
    done(el);
  } catch (e) { fail(el, e); }
}

async function calls() {
  const el = $("callsx-body"); if (!el) return;
  try {
    const [c, g, st] = await Promise.all([get("calls"), get("grades"), get("call_status")]);
    const sp = c.spec || st.spec || {}, fin = g.final || {}, open = g.open || {};
    const now = [["FHF", "HYPE", st.coins?.HYPE], ["FHF", "SOL", st.coins?.SOL]];
    for (const [rule, by] of Object.entries(st.coins?.rules || {})) for (const coin of ["HYPE", "SOL"]) now.push([rule, coin, by[coin]]);
    const rname = (k) => g.by_rule?.[k]?.name || k;
    const nowRows = now.map(([rule, coin, s]) => `<tr><td>${esc(rname(rule))}</td><td>${coin}</td><td>${s?.call ? `<b>${esc(s.call.side || "call")}</b>` : "no call"}</td><td>${esc(s?.reason || "")}</td></tr>`);
    const list = (c.calls || []).slice().sort((a, b) => b.created_ms - a.created_ms).map((k) => {
      const gr = fin[k.id] || open[k.id], status = gr ? (gr.status || gr.phase || "").replace(/_/g, " ") : "open";
      return `<tr><td>${esc(k.created_ist)}</td><td>${k.coin}</td><td>${esc(k.side)}</td>${R(px(k.entry))}${R(px(k.sl))}${R(px(k.tp1))}${R(px(k.tp2))}<td>${esc(status)}${gr?.note ? `<span class="sub">${esc(gr.note)}</span>` : ""}</td>${R(gr?.roi_usd != null ? `$${gr.roi_usd.toFixed(2)}` : "–")}</tr>`;
    });
    const rules = Object.entries(g.by_rule || {}).map(([k, v]) => `<tr><td>${esc(v.name || k)}<span class="sub">${esc(v.frozen || "")}</span></td>${R(int(v.calls))}${R(int(v.traded))}${R(int(v.wins))}${R(int(v.losses))}${R(`$${(v.final_balance ?? 100).toFixed(2)}`)}</tr>`);
    const s = g.stats || {};
    el.innerHTML = `<div class="sheet reveal">
      <p class="verdict">${int(s.calls)} paper calls so far: ${int(s.traded)} filled, ${int(s.no_fill)} never filled, ${int(s.wins)} won, ${int(s.losses)} lost. The $${int(sp.account)} paper account is at <em>$${(s.final_balance ?? 100).toFixed(2)}</em>.</p>
      <p>A call is a paper trade logged before the result is known: one limit order valid for 1 hour, stop ${sp.stop_atr} × the hourly range, half off at TP1 and stop moved to entry, the rest to TP2. Each is graded automatically. These are separate from the meter cards at the top.</p>
      ${table(`<b>Right now.</b> Why each rule is or is not calling. Updated ${esc(st.updated_ist)}.`, ["Rule", "Coin", "Call", "Why"], nowRows)}
      ${table("<b>Every call and its grade.</b>", ["Logged", "Coin", "Side", ">Entry", ">Stop", ">TP1", ">TP2", "Result", ">Profit"], list.length ? list : [`<tr><td colspan="9">No calls yet.</td></tr>`])}
      ${table("<b>By rule.</b> Each rule was frozen before it made its first call.", ["Rule", ">Calls", ">Filled", ">Won", ">Lost", ">Paper balance"], rules)}</div>`;
    done(el);
  } catch (e) { fail(el, e); }
}

async function sources() {
  const el = $("sources-body"); if (!el) return;
  try {
    const d = await get("research_sources");
    const rows = (d.rows || []).map((r) => `<tr><td>${r.n}</td><td><b>${esc(r.name)}</b>${r.links.map((l) => ` <a class="nw" href="${esc(l.url)}">${esc(l.label)}</a>`).join(" ·")}<span class="sub">${esc(r.what)}</span></td><td>${esc(r.use)}</td><td>${esc(r.licence)}</td><td><span class="tag">${esc(r.priority)}</span></td></tr>`);
    el.innerHTML = `<div class="sheet reveal">
      <p>${int(d.rows?.length)} datasets, papers and tools we checked on Hugging Face, GitHub, arXiv and public docs, with how each is (or could be) used. Read each licence before reusing anything. Catalog written ${esc(d.written)}; three new tests came out of it, and all three are in "Does copying them work?" above (none passed).</p>
      ${table(`<b>Research sources.</b> Full notes and formulas: <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/${esc(d.doc)}">research-sources.md</a>.`, [">#", "Source", "How we use it", "Licence", "Priority"], rows)}</div>`;
    done(el);
  } catch (e) { fail(el, e); }
}

census(); scan(); calls(); sources();
