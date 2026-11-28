/* Edge tab, playbook table and edge meter. Every number comes from data/edge.json or data/herd.json. */
import { C, underline, highlighter, hand } from "./scribble.js";
import { lineChart } from "./charts.js";

const COINS = ["HYPE", "SOL"];
const TFS = ["30m", "1h", "4h"];
const STATES = ["FLIP_LONG", "LONG_RISING", "LONG_STEADY", "LONG_FADING", "SPLIT", "SHORT_FADING", "SHORT_STEADY", "SHORT_RISING", "FLIP_SHORT"];
const LABEL = {
  FLIP_LONG: "Fresh flip to long", LONG_RISING: "Strong long and rising", LONG_STEADY: "Strong long, steady", LONG_FADING: "Strong long but fading",
  SPLIT: "Split or neutral", SHORT_FADING: "Strong short but fading", SHORT_STEADY: "Strong short, steady", SHORT_RISING: "Strong short and piling in", FLIP_SHORT: "Fresh flip to short",
};
const DEF = {
  FLIP_LONG: "lean is 0.60 or more now, and was 0.50 or less one bar ago", LONG_RISING: "0.60 or more, up 0.02 or more over the last bar",
  LONG_STEADY: "0.60 or more, within 0.02 of one bar ago", LONG_FADING: "0.60 or more, down 0.02 or more over the last bar",
  SPLIT: "between 0.40 and 0.60", SHORT_FADING: "0.40 or less, up 0.02 or more over the last bar (shorts leaving)",
  SHORT_STEADY: "0.40 or less, within 0.02 of one bar ago", SHORT_RISING: "0.40 or less, down 0.02 or more over the last bar (shorts piling in)",
  FLIP_SHORT: "lean is 0.40 or less now, and was 0.50 or more one bar ago",
};

export function makeKit(U) {
  const { H, nf, pct, pct0, dol, sdol, cls, heading, nfaBlock } = U;
  const ACT = { "DO NOTHING": ["a-nothing", "blue", "do nothing"], FOLLOW: ["a-follow", "green", "follow"], FADE: ["a-fade", "red", "fade"] };
  const actImg = (a) => H(...(ACT[a] || ACT["DO NOTHING"]), "");
  const fmtP = (p) => (p == null ? "–" : p < 0.001 ? "<0.001" : p.toFixed(3));
  let COH = "clean";
  const LIVEKEYS = { clean: { w: "windows", s: "state" }, raw: { w: "windows_raw", s: "state_raw" }, roi_clean: { w: "windows_roi", s: "state_roi" }, roi_raw: { w: "windows_roi_raw", s: "state_roi_raw" }, real: { w: "windows_real", s: "state_real" }, broad: { w: "windows_broad", s: "state_broad" }, human: { w: "windows_human", s: "state_human" } };
  const bt = (edge, c) => edge.states[c] || edge.states.real;   // live-only cohorts (human, broad) have no backtest of their own: read the real-trader backtest
  const cellOf = (edge, tf, coin, state, cohort = COH) => (((bt(edge, cohort).tfs[tf] || {}).states || {}).base || {})[coin]?.[state];
  const ev100 = (x) => (x ? sdol(x.ev_usd100) : "–");

  /* the direction with the better out-of-sample number, for display */
  function bestSide(c) {
    if (!c) return null;
    const f = c.follow_oos, x = c.fade_oos;
    if (!f && !x) return null;
    const side = x && (!f || x.net > f.net) ? "fade" : "follow";
    return { side, oos: side === "fade" ? x : f, bayes: c["bayes_" + side], size: c["size_" + side] };
  }

  /* ---------------- playbook table: states x horizons ---------------- */
  function playbook(edge, live) {
    const cur = {};  // (tf,state) -> coins currently there
    for (const coin of COINS) {
      const st = live && live.assets[coin][LIVEKEYS[COH].s];
      for (const tf of TFS) {
        const s = st && st[tf] && st[tf].state;
        if (s) (cur[`${tf}|${s}`] ||= []).push(coin);
      }
    }
    let rows = "";
    for (const s of STATES) {
      let tds = "";
      for (const tf of TFS) {
        const c = cellOf(edge, tf, "BOTH", s);
        const here = cur[`${tf}|${s}`] || [];
        const mark = here.map((k) => `<span class="chip chip-${k.toLowerCase()}">${k} now</span>`).join("");
        let inner;
        if (!c) inner = `${actImg("DO NOTHING")}<div class="cap">no cases</div>`;
        else {
          const b = bestSide(c);
          const ev = b ? `${b.side} ${ev100(b.oos)} on $100` : "";
          inner = `${actImg(c.action)}<div class="cap">${c.n_is + c.n_oos} cases${b ? `, ${ev} after costs` : ""}</div>`;
        }
        tds += `<td class="${here.length ? "livecell" : ""}">${mark}${inner}</td>`;
      }
      rows += `<tr><th scope="row"><b>${LABEL[s]}</b><div class="cap">${DEF[s]}</div></th>${tds}</tr>`;
    }
    const m = bt(edge, COH).multiple_testing;
    return `<div class="t-wrap"><table class="pb"><caption class="sr">Playbook: herd state to action</caption><thead><tr><th>The top wallets are doing this</th><th>30 minutes</th><th>1 hour</th><th>4 hours</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table P. Each cell is the action that survived: it must be the better of follow or fade on the first half of the data, positive after 10× costs on the second half, and significant after a Benjamini-Hochberg correction across all ${m.m_tests} candidate actions tried (q = 0.10). ${m.n_significant === 0 ? "Not one cell survived, so every cell says do nothing." : `${m.n_significant} cell(s) survived.`} The small text is the better direction's second-half average on a $100 account at 10×, after fees and slippage, pooled over HYPE and SOL. "now" marks where each coin sits this minute.</p>`;
  }

  /* ---------------- edge meter, live ---------------- */
  function meterRow(edge, coin, tf, st) {
    if (!st || !st.state) return `<tr><td>${tf}</td><td colspan="8" class="cap">${st && st.why ? st.why : "no reading"}</td></tr>`;
    const c = cellOf(edge, tf, coin, st.state);
    const b = bestSide(c);
    const dir = b ? b.side : "–";
    const ev = b ? b.oos : null;
    const by = b && b.bayes, sz = b && b.size;
    const act = c ? c.action : "DO NOTHING";
    const kelly = sz && sz.kelly_full != null ? sz.kelly_full : null;
    const bet = act !== "DO NOTHING" && sz && sz.decision === "BET";
    return `<tr><td>${tf}</td><td>${LABEL[st.state]}<div class="cap">${st.regime || "?"} · ${st.fsign === "FUND+" ? "funding positive" : "funding negative"}</div></td>
      <td>${c ? `${c.n_oos}` : "–"}</td>
      <td class="${ev ? cls(ev.ev_usd100) : ""}">${ev ? `${dir} ${sdol(ev.ev_usd100)}` : "–"}</td>
      <td>${ev ? pct0(ev.hit, 0) : "–"} <span class="cap">${ev && ev.hit_ci ? `(${pct0(ev.hit_ci[0], 0)} to ${pct0(ev.hit_ci[1], 0)})` : ""}</span></td>
      <td>${by ? pct0(by.p_ev_gt0, 0) : "–"}</td>
      <td>${kelly == null ? "–" : kelly <= 0 ? `${kelly.toFixed(2)}` : kelly.toFixed(2)}</td>
      <td>${bet ? dol(sz.risk_usd100) : "$0"}</td>
      <td>${actImg(bet ? act : "DO NOTHING")}</td></tr>`;
  }

  function meter(edge, live) {
    let html = "";
    for (const coin of COINS) {
      const st = live.assets[coin][LIVEKEYS[COH].s] || {};
      let rows = "";
      for (const tf of TFS) rows += meterRow(edge, coin, tf, st[tf]);
      html += `<div class="meter"><h4>${coin}</h4><div class="t-wrap"><table><caption class="sr">Edge meter, ${coin}</caption><thead><tr><th>Horizon</th><th>Herd state now</th><th>Cases (2nd half)</th><th>Better side, EV per $100 at 10×</th><th>Hit rate (95% interval)</th><th>P(edge above 0)</th><th>Kelly f*</th><th>Risk on $100</th><th>Decision</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
    }
    return html + `<p class="cap">Table M. The edge meter reads the live state of each coin, looks up what that state did on the second half of the backtest, and does the maths. EV is the average result of one trade after fees and slippage. P(edge above 0) is the share of a Bayesian bootstrap of those trades whose average is positive. Kelly f* = p − (1 − p) / b, with p the hit rate and b the average win over the average loss; a negative Kelly means the bet loses money on average, so the stake is zero. A bet needs a surviving cell and P(edge above 0) of at least 90%.</p>`;
  }

  /* ---------------- cohorts, ROI, Herd v2, machine learning, credits ---------------- */
  const CNAME = { raw: "PnL top 500, unscreened", clean: "PnL top 500 + wallet check", roi_raw: "ROI top 500, unscreened", roi_clean: "ROI top 500 + wallet check", real: "Real traders, strict (wide search)", broad: "Real traders, broad (live only)", human: "Real human traders (bots dropped)" };
  const CELLS = ["HYPE|30m", "HYPE|1h", "HYPE|4h", "SOL|30m", "SOL|1h", "SOL|4h"];
  const cellH = (k) => k.replace("|", " ");
  const usdc = (v) => (v == null ? "–" : `<span class="${cls(v - 100)}">${dol(v, 0)}</span>`);

  function cohortsBlock(edge) {
    const cc = edge.cohort_compare;
    let rows = "";
    for (const c of ["real", "raw", "clean", "roi_raw", "roi_clean"]) {
      const v = cc.cohorts[c];
      const mt = v.multiple_testing;
      rows += `<tr${c === cc.default ? ' class="win"' : ""}><td>${CNAME[c]}${c === cc.default ? " <b>(default)</b>" : ""}</td><td>${v.min_voters}</td>${CELLS.map((k) => `<td>${usdc(v.oos_usd[k])}</td>`).join("")}<td>${nf(v.oos_log_growth, 3)}</td><td>${mt.n_significant} of ${mt.m_tests}</td></tr>`;
    }
    return `<p class="lede">The same four wallet sets, put through the same rule, the same state table and the same tests. Two rankings (by dollar PnL and by return on account value), each raw and after the wallet check. The default on the Live tab is the set whose second-half result for the original rule lost least. Every set loses.</p>
      <div class="t-wrap"><table><caption class="sr">Cohort comparison</caption><thead><tr><th>Herd</th><th>Min voters</th>${CELLS.map((k) => `<th>${cellH(k)}</th>`).join("")}<th>Mean log growth</th><th>State rules that survived</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="cap">Table K. What $100 became on the second half (${nf(edge.window.days / 2, 0)} days) by following the herd, no gate, 1% risk per trade, exit ladder. "State rules that survived" counts follow-or-fade rules that were significant after the Benjamini-Hochberg correction (0 means all of them are do nothing). The two ROI sets are thinner herds, so their numbers rest on fewer voters.</p>`;
  }

  function roiBlock(edge, live) {
    const r = edge.roi, p = r.pnl_cohort, a = r.all_eligible, t = r.roi_cohort_top500, w = r.pool_trades;
    const P = (x) => (x == null ? "–" : `${nf(100 * x, 0)}%`);
    const lr = live && live.cohort && live.cohort.roi_stats;
    return `<p class="lede">The claim was that none of the top wallets made 20 to 40% from their trades. On the leaderboard's own numbers that is not true for the month: ${p.n_month_roi_ge["0.2"]} of the ${p.n} wallets in the PnL top 500 made 20% or more on account value over the month, ${p.n_month_roi_ge["0.4"]} made 40% or more, and the middle wallet made ${P(p.month_roi_pctl[2])}. But look at the week: the middle wallet of that same group made ${P(p.week_roi_pctl[2])} in the last seven days, and a quarter of them lost money. Most of that month was banked weeks ago.</p>
      <div class="t-wrap"><table><caption class="sr">Return on account value</caption><thead><tr><th>Group</th><th>Wallets</th><th>Month ROI, 25th / middle / 75th</th><th>Week ROI, 25th / middle / 75th</th><th>Made 20% or more in the month</th><th>40% or more</th></tr></thead><tbody>
      <tr><td>PnL top 500 (what the herd used)</td><td>${p.n}</td><td>${P(p.month_roi_pctl[1])} / ${P(p.month_roi_pctl[2])} / ${P(p.month_roi_pctl[3])}</td><td>${P(p.week_roi_pctl[1])} / ${P(p.week_roi_pctl[2])} / ${P(p.week_roi_pctl[3])}</td><td>${p.n_month_roi_ge["0.2"]}</td><td>${p.n_month_roi_ge["0.4"]}</td></tr>
      <tr><td>Every profitable wallet with $10k or more</td><td>${r.eligible_turnover_ok.toLocaleString()}</td><td>${P(a.month_roi_pctl[1])} / ${P(a.month_roi_pctl[2])} / ${P(a.month_roi_pctl[3])}</td><td>–</td><td>${a.n_month_roi_ge["0.2"].toLocaleString()}</td><td>${a.n_month_roi_ge["0.4"].toLocaleString()}</td></tr>
      <tr><td>ROI top 500 (best month ROI, positive week)</td><td>500</td><td>${P(t.month_roi_pctl[1])} / ${P(t.month_roi_pctl[2])} / ${P(t.month_roi_pctl[3])}</td><td>${P(t.week_roi_pctl[1])} / ${P(t.week_roi_pctl[2])} / ${P(t.week_roi_pctl[3])}</td><td>500</td><td>${t.n_month_roi_ge ? t.n_month_roi_ge["0.4"] : "500"}</td></tr></tbody></table></div>
      <p class="cap">Table R1. Leaderboard windows, read live ${new Date(edge.window.to_ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" })}. Wallets need $10,000 or more of equity. The ROI top 500 shares only ${t.overlap_with_pnl_cohort} wallets with the PnL top 500, and has a median account of ${dol(t.equity_pctl[2], 0)}.${lr ? ` The live sweep rebuilt both groups just now: ${lr.roi_cohort.overlap_with_pnl_cohort} wallets in common.` : ""}</p>
      <p>Per trade, from fills (${w.wallets_with_5plus_trips} backtest-pool wallets with five or more round trips; fills carry no leverage, so margin returns assume 10×): the middle wallet's median trade returned ${nf(100 * w.median_trip_return_on_notional_pctl[2], 2)}% on the opening notional, or ${nf(100 * w.median_trip_return_on_10x_margin_pctl[2], 1)}% on a 10× margin. ${w.wallets_median_margin10_ge["0.2"]} of ${w.wallets_with_5plus_trips} wallets had a median trade of 20% or more on margin, ${w.wallets_median_margin10_ge["0.4"]} had 40% or more. As a share of the whole account, the middle wallet's median trade returned ${nf(100 * w.median_trip_return_on_account_pctl[2], 3)}%, and only ${w.wallets_median_account_ge_1pct} wallets managed 1% of the account on a typical trade. Over the whole window ${w.wallets_period_return_on_account_ge["0.2"]} wallets made 20% or more on their account from realised PnL and ${w.wallets_period_return_on_account_ge["0.4"]} made 40% or more.</p>`;
  }

  function v2Block(edge) {
    const v = edge.v2, vd = v.verdict, mg = v.mgt;
    const pk = v.detail[v.chosen.picked], cl = v.detail[v.chosen.closest_oos];
    const tpl = v.detail[v.chosen.aplus_pnl_clean], tplr = v.detail[v.chosen.aplus_roi_clean];
    const w = edge.why.trip_pnl.winners;
    const cellTab = (d) => `<tr>${CELLS.map((k) => `<td>${usdc(d.cells[k].oos_usd)}<div class="cap">${d.cells[k].stats.n || 0} trades</div></td>`).join("")}</tr>`;
    const head = `<thead><tr>${CELLS.map((k) => `<th>${cellH(k)}</th>`).join("")}</tr></thead>`;
    const lab = (nm) => { const [s, m] = nm.split("|"); return `${SIGLAB[s] || s} with ${MGTLAB[m]}`; };
    const best = (d) => d.example_best, worst = (d) => d.example_worst;
    const ex = (e, win) => e ? `<li><b>${win ? "Best" : "Worst"} second-half trade (${cellH(e.cell)}):</b> ${e.d > 0 ? "long" : "short"} built in ${e.fills} fill${e.fills > 1 ? "s" : ""}, average entry ${nf(e.avg, e.avg > 100 ? 1 : 3)}, exit ${nf(e.exit, e.exit > 100 ? 1 : 3)} (${e.reason}), held ${nf(e.hold_min / 60, 1)} hours, planned risk ${pct0(e.risk_plan, 0)} of the account. On $100 that is <b class="${cls(e.ret)}">${sdol(100 * e.ret)}</b> after fees and funding.</li>` : "";
    return `<p class="lede">The whales' edge is not only direction, it is how they manage a trade. The winners in the sample (the ${edge.why.winners.n} wallets that made money) show: win rate ${pct0(w.win_rate, 0)}, average win ${nf(w.payoff, 1)} times the average loss, a median of ${edge.why.fills_per_trip.winners.median} fills to build one position, ${pct0(edge.why.fills_per_trip.winners.share_3plus, 0)} of trips in three or more fills, and a median hold of about four hours with the middle half between 27 minutes and a day. I copied that: build the position in 3 or 5 resting orders, a wide stop (3 ATR), no fixed target, a trailing stop, a 24-hour cap, 1 or 2% of the account at risk and never more than 10× leverage, with limit-order fees.</p>
      <p><b>Honest caveat.</b> "Winners" were picked afterwards, by who made money. A 67% win rate and a 5.6 payoff is partly what you get by selecting the lucky half; it is not proof that the management creates the edge.</p>
      <div class="grid3"><div class="stat"><div class="k">Variants tried in total</div><div class="v">${(edge.stress ? edge.stress.n_variants : 0) + v.n_variants_total + 30 + (edge.long ? edge.long.long.reality.n_variants + edge.long.ml.reality.n_variants + edge.long.pairs.reality.n_variants : 0)}</div><div class="cap">${v.n_variants_old} herd-rule variants, ${v.n_variants_new} signal and management variants here, 30 machine-learning variants below</div></div>
      <div class="stat"><div class="k">White's reality check p</div><div class="v">${nf(v.reality_check_p, 2)}</div><div class="cap">chance that the best of all of them looks this good with no edge; under 0.05 is needed</div></div>
      <div class="stat"><div class="k">Does a good first half predict a good second half?</div><div class="v">${nf(v.persistence.spearman_is_oos[0], 2)}</div><div class="cap">rank correlation across ${v.persistence.n} variants; ${v.persistence.n_is_pos_oos_pos} of the ${v.persistence.n_is_pos} that won in the first half also won in the second</div></div></div>
      <h3 class="tfh">The winners' template on the A+ herd setups</h3>
      <p>"${lab(v.chosen.aplus_pnl_clean)}": strong clean-herd agreement (lean 75% or more one way), the trend regime and the EMA trend pointing the same way. Second half, $100:</p>
      <div class="t-wrap"><table class="vt">${head}<tbody>${cellTab(tpl)}</tbody></table></div>
      <p class="cap">Table V1. It took ${tpl.pooled.n} trades across six cells in the second half, won ${pct0(tpl.pooled.win, 0)} of them, with an average win of ${nf(tpl.pooled.payoff, 1)} times the average loss. The ROI-ranked version took ${tplr.pooled.n} trades and won ${pct0(tplr.pooled.win, 0)}. Their management did not turn this herd signal into a winner: the herd's direction on these setups is not the whales' direction.</p>
      <h3 class="tfh">Closest to profitable: ${lab(v.chosen.closest_oos)}</h3>
      <div class="t-wrap"><table class="vt">${head}<tbody>${cellTab(cl)}</tbody></table></div>
      <p class="cap">Table V2. The variant with the best second-half growth of all ${v.n_variants_new}. Pooled over the second half: ${cl.pooled.n} trades, ${pct0(cl.pooled.win, 0)} winners, average trade ${nf(100 * cl.pooled.mean, 2)}% of the account (95% interval ${nf(100 * cl.pooled_ci[0], 2)}% to ${nf(100 * cl.pooled_ci[1], 2)}%). On its own that gives p = ${nf(cl.pooled_p, 3)}. After picking the best of ${v.n_variants_total} tried, its deflated Sharpe ratio is ${nf(vd.dsr_closest, 3)} and the reality check says p = ${nf(v.reality_check_p, 2)}. In the same window, always shorting with this management made ${CELLS.map((k) => `${cellH(k)} ${dol(cl.cells[k].always_short, 0)}`).join(", ")}: the coins fell ${pct0(-cl.cells["HYPE|1h"].coin_move, 0)} (HYPE) and ${pct0(-cl.cells["SOL|1h"].coin_move, 0)} (SOL), and ${pct0(cl.short_share, 0)} of this variant's second-half trades were shorts. In no cell did it beat the 95th percentile of random-direction runs at the same entry bars.</p>
      <ul class="facts">${ex(best(cl), true)}${ex(worst(cl), false)}</ul>
      <p><b>Verdict: not proven.</b> No variant passed the bar I set before looking (positive in the second half, bootstrap p under 0.05, reality check p under 0.10, deflated Sharpe above 0.95, and beating random and drift in at least four of six cells). The variant picked on the first half alone, ${lab(v.pick)}, lost ${nf(-100 * pk.oos_lg, 1)}% in log terms on the second half. A 37-day window that fell about 18% cannot separate a real edge from a short bias.</p>
      <details><summary>Every signal against every management style (second-half mean trade, % of account)</summary><div class="t-wrap"><table class="vt"><thead><tr><th>Signal</th>${Object.keys(mg).map((m) => `<th>${MGTLAB[m]}</th>`).join("")}</tr></thead><tbody>${v.sigs.concat(["const:short", "const:long"]).map((s) => `<tr><td>${SIGLAB[s] || s}</td>${Object.keys(mg).map((m) => { const g = v.grid[s][m]; return `<td class="${g.mean == null ? "" : cls(g.mean)}">${g.mean == null ? "–" : nf(100 * g.mean, 2)}<div class="cap">${g.n}</div></td>`; }).join("")}</tr>`).join("")}</tbody></table></div><p class="cap">Table V3. Cell = mean second-half trade in % of the account, with the number of trades under it. Always-short and always-long ignore the herd and are benchmarks only, not counted as variants.</p></details>`;
  }
  const MGTLAB = { narrow: "narrow stop, taker", wide: "wide stop, taker", wide_mk: "wide stop, limit entry", scale3: "3-step scale-in, 1% risk", scale5: "5-step scale-in, 1% risk", scale3_2: "3-step scale-in, 2% risk" };
  const SIGLAB = { "follow:pc": "follow clean herd", "strong:pc": "strong clean herd", "aplus:pc": "A+ clean herd", "follow:rc": "follow ROI herd", "strong:rc": "strong ROI herd", "aplus:rc": "A+ ROI herd", "aplus:rr": "A+ ROI herd, unscreened", "aplus:raw": "A+ PnL herd, unscreened", "fade_strong:pc": "fade strong clean herd", "fade_strong:rc": "fade strong ROI herd", "ema:": "EMA trend", "ema:pc": "EMA trend + clean herd agrees", "ema:rc": "EMA trend + ROI herd agrees", "donch:": "20-bar breakout", "donch:pc": "breakout + clean herd agrees", "donch:rc": "breakout + ROI herd agrees", "fund:": "fade crowded funding", "fund:pc": "fade funding + herd agrees", "casc:": "liquidation-flush reversal", "casc:pc": "flush reversal + herd agrees", "const:short": "always short", "const:long": "always long" };

  function mlBlock(edge) {
    const m = edge.ml, rb = m.robust, sh = m.shap, ts = m.two_stage;
    const tb = Object.fromEntries(m.table.map((r) => [r.name, r]));
    const top = [...m.table].sort((a, b) => (b.all.mean_ret ?? -9) - (a.all.mean_ret ?? -9)).slice(0, 6);
    const auc = m.auc["dir:logit"].all, aucg = m.auc["dir:gbm"].all;
    const nPos = m.table.filter((r) => (r.all.mean_ret || 0) > 0).length;
    const f = (x) => `${nf(100 * x, 2)}%`;
    const rowsTop = top.map((r) => { const b = (m.baselines[r.name] || {}); const beats = Object.keys(b).filter((k) => b[k].model > b[k].always_short).length; return `<tr><td>${r.type === "meta" ? "Meta-label on " + r.primary.replaceAll("_", " ") : "Direction, both sides"}, ${r.model === "gbm" ? "boosted trees" : "logistic"}, margin ${r.margin.toFixed(2)}</td><td>${r.all.n}</td><td>${r.all.win == null ? "–" : pct0(r.all.win, 0)}</td><td class="${cls(r.all.mean_ret)}">${f(r.all.mean_ret)}</td>${CELLS.map((k) => `<td>${usdc(r.all.cells[k].usd)}</td>`).join("")}<td>${beats} of ${Object.keys(b).length}</td></tr>`; }).join("");
    const impRows = (key) => ((m.importance[key] || []).slice(0, 6).map((x) => `${x.feature.replaceAll("_", " ")} (${pct0(x.share, 0)})`).join(", "));
    const shapRow = (tag) => sh[tag].shap.slice(0, 6).map((x) => `${x.feature.replaceAll("_", " ")} ${x.direction_corr == null ? "" : x.direction_corr > 0.2 ? "(high value pushes up)" : x.direction_corr < -0.2 ? "(high value pushes down)" : "(mixed)"}`).join(", ");
    const lf = sh.herd_lean_facts;
    return `<p class="lede">I let two small models hunt for patterns instead of guessing them: a regularised logistic regression and a small boosted-tree model (LightGBM, depth 3, 80 trees). They saw ${m.features.length} features at every 30-minute, 1-hour and 4-hour bar close: the herd's lean from four wallet sets, its change over 1 and 4 bars, flips, entry and exit bursts (how many voters opened or closed longs and shorts in the last bar), candle shape, rate of change at 1, 2, 3, 6, 12 and 24 bars, moving-average ratios, rolling volatility, rolling highs and lows, volume, funding, time of day and what BTC did in the last bars. Open interest history and liquidation data are not published by Hyperliquid, so they could not be used.</p>
      <p>The label is a triple barrier at 10×: stop 2 ATR (capped at 3%), target twice that, a 24-hour limit, entry at the next open, fees, slippage and funding charged. Training is walk-forward and purged: each fold trains only on trades that had finished at least an hour before the test block, and the last ${nf(m.blocks.length - 2, 0)} blocks (about ${nf(edge.window.days * 4 / 6, 0)} days) are the exam. A trade needs P(win) above the break-even win rate by a margin, and is sized by a quarter of the Kelly fraction, never above 2% risk of the account.</p>
      <div class="grid3"><div class="stat"><div class="k">How well does it rank winners? (AUC)</div><div class="v">${nf(auc.long, 2)} / ${nf(auc.short, 2)}</div><div class="cap">logistic, long wins and short wins. 0.50 is a coin; boosted trees: ${nf(aucg.long, 2)} / ${nf(aucg.short, 2)}</div></div>
      <div class="stat"><div class="k">Variants that made money</div><div class="v">${nPos} of ${m.table.length}</div><div class="cap">out of sample, after costs; but see the baselines</div></div>
      <div class="stat"><div class="k">Reality check p, ${rb.n_variants_total_all_passes} variants</div><div class="v">${nf(rb.reality_check_p, 2)}</div><div class="cap">deflated Sharpe of the best ML variant: ${nf(rb.dsr_best_ml, 3)}; 0.95 is needed</div></div></div>
      <div class="t-wrap"><table class="vt"><caption class="sr">Best machine-learning variants</caption><thead><tr><th>Model</th><th>Trades</th><th>Win rate</th><th>Mean trade</th>${CELLS.map((k) => `<th>${cellH(k)}</th>`).join("")}<th>Beats always-short</th></tr></thead><tbody>${rowsTop}</tbody></table></div>
      <p class="cap">Table M1. Out-of-sample $100 results, blocks 3 to 6, for the six best of ${m.table.length} variants (that is a pick on the exam itself, so treat it as the optimistic end). "Beats always-short" counts the cells where the model made more than a coin-flip-free baseline that shorts at the same entry bars with the same risk. A model that mostly learned "this window fell" would not beat it.</p>
      <p><b>Honest read.</b> The models rank trades a little better than chance (AUC ${nf(auc.long, 2)} to ${nf(aucg.short, 2)}), and several variants made money on the exam. But always shorting at the same entry bars made as much or more in most cells, so most of the gain is the falling market. The two-stage test, pick on blocks 3 and 4 and judge on blocks 5 and 6, chose "${ts.picked}", which averaged ${f(ts.b34.mean_ret)} per trade in the pick blocks and ${f(ts.b56.mean_ret)} per trade in the exam blocks. Reality check p = ${nf(rb.reality_check_p, 2)}, deflated Sharpe ${nf(rb.dsr_best_ml, 3)}. <b>Not proven.</b></p>
      <h3 class="tfh">Patterns the model found, in plain words</h3>
      <ul class="facts">
      <li><b>A long-leaning herd is a bad sign for longs, not a good one, in this window.</b> When the clean herd leaned long (60% or more), a long trade at 10× won ${pct0(lf["herd long-leaning (>=0.60)"].long_wins, 0)} of the time and averaged ${nf(lf["herd long-leaning (>=0.60)"].long_net_R, 2)} R; when it leaned short, longs won ${pct0(lf["herd short-leaning (<0.40)"].long_wins, 0)} and averaged ${nf(lf["herd short-leaning (<0.40)"].long_net_R, 2)} R. Shorts won ${pct0(lf["herd long-leaning (>=0.60)"].short_wins, 0)} after a long-leaning herd. But shorts won ${pct0(sh.base.short_wins, 0)} overall: the whole window was a downtrend.</li>
      <li><b>Which features mattered most.</b> For long wins (boosted trees, SHAP): ${shapRow("long_wins")}. For short wins: ${shapRow("short_wins")}. The herd's own lean and the head-count lean sit at the top of both lists, with the 30-bar average, funding and BTC's recent move behind them.</li>
      <li><b>The textbook trend signals went the wrong way.</b> In the last fold an EMA trend pointing up made a long less likely to win, and a high 24-bar rate of change also lowered long wins: bounces in a falling market failed, so mean reversion beat momentum. Higher 24-hour funding went with fewer short wins, the opposite of the "fade the crowded longs" story. BTC's recent move and the time of day were not among the top drivers.</li>
      <li><b>The herds disagree with each other.</b> The head-count lean of the clean herd raised the odds of a long win, while the ROI-ranked herd's long lean lowered them. These directions are conditional on the other features and come from one fold, so read them as a description of this window and not as a rule.</li>
      <li><b>Meta-labelling the herd did not rescue it.</b> A second model deciding when to trust the herd's direction ranked those trades slightly better than chance (AUC ${nf(m.auc["meta:herd_follow_clean:logit"].all.auc, 2)}), but the herd-follow meta variants still lost money out of sample (${f(tb["meta:herd_follow_clean:logit:m0.03"].all.mean_ret)} and ${f(tb["meta:herd_follow_pnl_raw:logit:m0.03"].all.mean_ret)} per trade for the logistic versions). Meta-labelling the simple non-herd signals (funding fade, EMA trend) made money in the window, but beat always-short in at most 3 of 6 cells.</li></ul>
      <details><summary>Feature importance in full</summary><p class="cap">Boosted trees, share of total gain, averaged over folds. Long wins: ${impRows("dir:both:gbm:long")}. Short wins: ${impRows("dir:both:gbm:short")}. Meta on the clean herd: ${impRows("meta:herd_follow_clean:gbm:win")}. Logistic, largest standardised weights, last fold, long wins: ${sh.long_wins.logit.slice(0, 6).map((x) => `${x.feature.replaceAll("_", " ")} ${nf(x.coef_std, 2)}`).join(", ")}.</p></details>
      <p class="cap">Engine cross-check: the same always-in-the-market EMA-cross rule on 1-hour candles ends at ${nf(100 * m.crosscheck.HYPE.my_multiple, 1)}% (HYPE) and ${nf(100 * m.crosscheck.SOL.my_multiple, 1)}% (SOL) of the start in my code and ${nf(100 * m.crosscheck.HYPE.backtesting_py_multiple, 1)}% and ${nf(100 * m.crosscheck.SOL.backtesting_py_multiple, 1)}% in backtesting.py, within about 3 points of each other; the gap is order sizing at 99% of equity.</p>`;
  }

  function stressBlock(edge) {
    const S = edge.stress; if (!S) return "";
    const g = S.groups, b = S.boot, r = S.reality, pm = b.pooled_mean_balance, t = b.trade_mean, d = b.day_block_second_half, pl = S.placebo, lg = S.long;
    const rows = Object.entries(g).map(([k, v]) => `<tr><td>${k}</td><td>${v.n}</td><td class="${cls(v.min.oos_lg)}">${nf(100 * v.min.oos_lg, 1)}% (${v.min.label})</td><td class="${cls(v.max.oos_lg)}">${nf(100 * v.max.oos_lg, 1)}% (${v.max.label})</td></tr>`).join("");
    return `<p class="lede">The one lead, poked. The rule is pinned first (funding plus herd fade, wide real-trader herd, funding at the 10/90 percentile, scale-in exits, tiered cap), then one setting is changed at a time. ${S.n_variants} settings and long-history runs, every one counted as a variant. Second half, ${nf(S.days_oos, 0)} days, pinned result ${nf(100 * S.base.oos_lg, 1)}% log growth per cell.</p>
      <div class="t-wrap"><table><caption class="sr">Sensitivity of the lead</caption><thead><tr><th>Setting changed</th><th>Values</th><th>Worst second half</th><th>Best second half</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="grid3"><div class="stat"><div class="k">Bootstrap, average balance</div><div class="v">${dol(pm.actual, 0)}</div><div class="cap">90% range ${dol(pm.p05, 0)} to ${dol(pm.p95, 0)}</div></div>
      <div class="stat"><div class="k">Mean trade, 95% range</div><div class="v">${nf(100 * t.mean, 2)}%</div><div class="cap">${nf(100 * t.ci95[0], 2)}% to ${nf(100 * t.ci95[1], 2)}%, ${t.n} trades</div></div>
      <div class="stat"><div class="k">Placebos that matched it</div><div class="v">${nf(100 * pl.random_time.p_ge_actual, 0)}%</div><div class="cap">random times; random sides ${nf(100 * pl.random_side.p_ge_actual, 0)}%, ${pl.random_time.draws} draws each</div></div></div>
      <p class="lede"><b>The long history says be careful.</b> The funding half alone, with no herd (wallet fills only reach back five weeks), over about two years of 4 hour bars: HYPE $100 became ${dol(lg.HYPE.growth, 0)} over ${lg.HYPE.trades} trades and SOL ${dol(lg.SOL.growth, 0)} over ${lg.SOL.trades}. In the last 39 days the same rule made ${dol(lg.HYPE.last39d.growth, 0)} and ${dol(lg.SOL.last39d.growth, 0)}; before that ${dol(lg.HYPE.before_last39d.growth, 0)} and ${dol(lg.SOL.before_last39d.growth, 0)}. The herd window was its best stretch.</p>
      <p class="cap">Reality check over all ${r.n_after.toLocaleString()} series: studentised p ${nf(r.studentised_p_after, 2)} (a real edge needs 0.05 or less). The older unscaled check gives ${nf(r.p_after_raw, 2)}, but that version rewards the risk-size settings, which only rescale the same bets. The bootstrap measures luck inside the window; it cannot tell whether the window is typical. Verdict: promising, unproven, a regime bet.</p>`;
  }

  function longBlock(edge) {
    const L = edge.long; if (!L) return "";
    const lj = L.long, mj = L.ml, pj = L.pairs, wf = lj.walk_forward, rl = lj.reality;
    const d0 = (ms) => new Date(ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
    const top = lj.top.slice(0, 8).map((n) => { const v = lj.variants[n]; return `<tr><td>${n}</td><td>${lj.families[n]}</td><td>${usdc(v.pooled.growth)}</td><td>${usdc(v.HYPE.growth)}</td><td>${usdc(v.SOL.growth)}</td><td>${nf(v.cross_BTC_ETH_sharpe, 2)}</td><td>${nf(v.train_sharpe, 2)}</td><td>${v.pos_blocks[0]} of ${v.pos_blocks[1]}</td></tr>`; }).join("");
    const mrank = mj.top.slice(0, 5).map((n) => { const v = mj.variants[n]; return `<tr><td>${n}</td><td>${v.n_hype_sol}</td><td>${pct0(v.win, 0)}</td><td>${nf(v.mean_trade_pct, 2)}%</td><td>${usdc(v.growth_hype_sol)}</td><td>${usdc(v.growth_btc_eth)}</td><td>${v.auc_long_or_meta == null ? "–" : nf(v.auc_long_or_meta, 3)}</td></tr>`; }).join("");
    const aucs = Object.values(mj.variants).map((v) => v.auc_long_or_meta).filter((x) => x != null);
    const pbest = Object.entries(pj.variants).map(([k, v]) => `${k.replace("pair_", "")}: train ${nf(v.train_sharpe, 1)}, test ${nf(v.sharpe, 1)}`).slice(0, 4).join("; ");
    return `<p class="lede">The herd only has about five weeks of wallet history, because Hyperliquid keeps the last 10,000 fills per wallet. Candles and funding go back much further, so the strategies that do not need the herd were tested on <b>${nf(lj.window.bars_4h.SOL / 6 / 365, 1)} years of 4-hour bars</b> (HYPE since ${d0(lj.window.first_bar_ms.HYPE)}, SOL, BTC and ETH since ${d0(lj.window.first_bar_ms.SOL)}), with the real funding paid, fees and slippage, at ${lj.window.leverage}× leverage. Everything before ${d0(lj.window.oos_from_ms)} is training; everything after is the exam, in 60-day walk-forward blocks.</p>
      <div class="grid3"><div class="stat"><div class="k">Variants here</div><div class="v">${rl.n_variants + mj.reality.n_variants + pj.reality.n_variants}</div><div class="cap">${rl.n_variants} rule families (trend, momentum, mean reversion, funding fade, BTC lead, time of week), ${mj.reality.n_variants} machine-learning variants, ${pj.reality.n_variants} HYPE-against-SOL spread variants.</div></div>
      <div class="stat"><div class="k">Reality check p</div><div class="v">${nf(rl.reality_check_p, 2)} / ${nf(mj.reality.reality_check_p, 2)} / ${nf(pj.reality.reality_check_p, 2)}</div><div class="cap">rules / machine learning / spread. A real edge needs 0.05 or less.</div></div>
      <div class="stat"><div class="k">Walk-forward pick, $100 became</div><div class="v ${wf.stats.growth >= 100 ? "num-g" : "num-r"}">${dol(wf.stats.growth, 0)}</div><div class="cap">Each block, pick the rule with the best training Sharpe. Random picks give a middle of ${dol(wf.random_pick_growth_pctl[1], 0)} (5th to 95th: ${dol(wf.random_pick_growth_pctl[0], 0)} to ${dol(wf.random_pick_growth_pctl[2], 0)}).</div></div></div>
      <div class="t-wrap"><table class="vt"><caption class="sr">Long-history rules</caption><thead><tr><th>Rule</th><th>Family</th><th>HYPE+SOL</th><th>HYPE</th><th>SOL</th><th>BTC/ETH Sharpe</th><th>Training Sharpe</th><th>Green 60-day blocks</th></tr></thead><tbody>${top}</tbody></table></div>
      <p class="cap">Table LH1. The eight best of ${rl.n_variants} rules on the exam after ${d0(lj.window.oos_from_ms)}, $100 start, equal weight HYPE and SOL. That is a pick on the exam, the optimistic end. A rule that was bad in training and good on the exam (negative training Sharpe next to a positive exam) is a regime accident, not a pattern. Buying and holding at the same leverage: HYPE ${dol(lj.bench["buyhold|HYPE"].growth, 0)}, SOL ${dol(lj.bench["buyhold|SOL"].growth, 0)}; shorting and holding: HYPE ${dol(lj.bench["shorthold|HYPE"].growth, 0)}, SOL ${dol(lj.bench["shorthold|SOL"].growth, 0)}.</p>
      <p><b>Better machine learning on the bigger sample.</b> ${nf(mj.params.rows, 0)} rows (four coins), ${mj.params.features} features (momentum at seven horizons, moving-average ratios, volatility, candle shape, RSI, Bollinger and Donchian position, volume, funding level and its change, BTC, ETH and HYPE moves, time of week), triple-barrier labels (${mj.params.tp_atr} ATR target, ${mj.params.sl_atr} ATR stop, ${mj.params.horizon_bars} bars), logistic, gradient boosting and their average, direct and meta-labelled on the funding-fade and momentum signals, trained on an expanding window with the label overlap purged. Out-of-sample AUC ran from <b>${nf(Math.min(...aucs), 3)} to ${nf(Math.max(...aucs), 3)}</b>: a coin flip is 0.5. The 0.55 to 0.61 from the small herd dataset was mostly the market drifting down, not a pattern.</p>
      <div class="t-wrap"><table class="vt"><caption class="sr">Long-history ML</caption><thead><tr><th>Model</th><th>Trades</th><th>Win rate</th><th>Mean trade</th><th>HYPE+SOL</th><th>BTC+ETH</th><th>AUC</th></tr></thead><tbody>${mrank}</tbody></table></div>
      <p class="cap">Table LH2. The five best of ${mj.reality.n_variants} ML variants, 1% of the account risked per trade, one trade open per coin. Reality check p ${nf(mj.reality.reality_check_p, 2)}, deflated Sharpe of the best ${nf(mj.reality.dsr_best, 2)}. Top gradient-boosting features: ${mj.top_features.gbm.slice(0, 5).map((f) => f.feature).join(", ")}.</p>
      <p><b>HYPE against SOL.</b> A market-neutral spread trade. ${pbest}. The sign flips between training and the exam, which is what a regime change looks like.</p>`;
  }

  function creditsBlock() {
    const li = (a, b) => `<li><b>${a}</b> ${b}</li>`;
    return `<ul class="facts">
      ${li("López de Prado, Advances in Financial Machine Learning (2018).", "Triple-barrier labels, meta-labelling, purged cross-validation with an embargo, and the deflated Sharpe ratio are his ideas. I wrote my own implementations (numpy and scikit-learn) and checked the design against two MIT-licensed open implementations, landtml/quantowl and younis-y/financial-ml-toolkit, plus barrierscan (MIT) for the OHLC tie rules. No code was copied.")}
      ${li("Microsoft qlib Alpha158 (MIT).", "The idea of K-line shape, rate-of-change, moving-average ratio, rolling standard deviation and rolling max/min features comes from it. The code here is my own.")}
      ${li("backtesting.py (AGPL-3.0).", "Used only as a dev-time cross-check of the candle and fee maths (see research/crosscheck); it is not a dependency and no code from it is in this repo.")}
      ${li("vectorbt (Apache-2.0 with the Commons Clause), freqtrade (GPL-3.0), hummingbot (Apache-2.0).", "Read for method only: freqtrade-style EMA, breakout and funding signals, and vectorbt's vectorised-fees idea. Nothing was copied or installed, because the GPL and the Commons Clause would restrict how this repo can be shared.")}
      ${li("Hyperliquid public API.", "All market and wallet data. Read-only, no keys.")}
      ${li("scikit-learn (BSD-3), LightGBM (MIT), SHAP (MIT).", "Used in the research scripts only; the site is plain JavaScript.")}</ul>`;
  }

  /* ---------------- Edge tab ---------------- */
  const sig = (p, bh) => (p == null ? "–" : `${fmtP(p)}${bh != null ? ` <span class="cap">(BH ${fmtP(bh)})</span>` : ""}`);

  function hurdle(edge) {
    const be = edge.states.clean.breakeven;
    let rows = "";
    for (const tf of TFS) for (const coin of COINS) {
      const x = be[tf][coin]; if (!x) continue;
      const hc = edge.states.clean.features[tf].find((f) => f.coin === coin && f.feature === "lean");
      rows += `<tr><td>${tf}</td><td>${coin}</td><td>${pct0(x.avg_move, 2)}</td><td>${pct0(x.cost_rt, 2)}</td><td>${pct0(x.cost_equity10x, 1)}</td><td>${x.move_over_cost.toFixed(1)}×</td><td><b>${pct0(x.breakeven_hit, 1)}</b></td><td>${hc && hc.hit != null ? pct0(hc.hit, 1) : "–"}</td><td>${pct0(x.up_rate, 1)}</td></tr>`;
    }
    return `<div class="t-wrap"><table><caption class="sr">Break-even hit rate</caption><thead><tr><th>Horizon</th><th>Coin</th><th>Typical move over the horizon</th><th>Round-trip cost (price)</th><th>Cost as share of margin at 10×</th><th>Move over cost</th><th>Break-even hit rate</th><th>Herd lean hit rate</th><th>Price up rate</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table H. EV = p·W − (1 − p)·L − c. With a coin-flip size for wins and losses, W = L = the typical absolute move, so EV is zero when the hit rate p = ½ + c / (2W). The cost c is two taker fees plus slippage on both sides. The right-hand columns are what the herd lean actually achieved over the whole window.</p>`;
  }

  function predict(edge) {
    const c = edge.states.clean;
    let rows = "";
    for (const tf of TFS) {
      for (const e of c.features[tf]) {
        if (!["lean", "count_lean", "size_lean", "lean_change", "funding", "trend_ema"].includes(e.feature)) continue;
        rows += `<tr><td>${tf}</td><td>${e.coin}</td><td>${{ lean: "weighted lean", count_lean: "head-count lean", size_lean: "size-weighted lean", lean_change: "lean change over the last bar", funding: "funding rate", trend_ema: "EMA trend (no herd)" }[e.feature]}</td><td>${e.n}</td><td class="${e.ic > 0 ? "num-g" : "num-r"}">${nf(e.ic, 3)}</td><td>${sig(e.p, e.p_bh)}</td><td>${e.hit == null ? "–" : `${pct0(e.hit, 1)} <span class="cap">${sig(e.p_hit, e.p_hit_bh)}</span>`}</td></tr>`;
      }
    }
    let lr = "";
    for (const tf of TFS) for (const l of c.logit[tf]) lr += `<tr><td>${tf}</td><td>${l.coin}</td><td>${l.n_is} / ${l.n_oos}</td><td>${pct0(l.acc, 1)}</td><td>${pct0(l.base_acc, 1)}</td><td>${nf(l.auc, 3)}</td><td>${nf(l.logloss, 4)}</td><td>${nf(l.logloss_base, 4)}</td></tr>`;
    const nsig = [].concat(...TFS.map((tf) => c.features[tf])).filter((e) => e.bh_sig).length;
    const nhit = [].concat(...TFS.map((tf) => c.features[tf])).filter((e) => e.hit_bh_sig).length;
    return `<div class="t-wrap"><table><caption class="sr">Feature tests</caption><thead><tr><th>Horizon</th><th>Coin</th><th>Feature (known at the bar close)</th><th>Bars</th><th>IC (Spearman) vs next bar</th><th>p (shifted-series test)</th><th>Hit rate of its sign <span class="cap">(binomial p)</span></th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table I. The information coefficient is the rank correlation between a feature and the next bar's return; zero is nothing, and 0.05 would already be a good signal. The p-value shifts the feature around the calendar so its own autocorrelation is kept. Brackets give the Benjamini-Hochberg adjusted p-value across every test on the page. ${nsig} of the IC tests and ${nhit} of the hit-rate tests survive that correction. Open interest history is not published by Hyperliquid, so open interest is not tested.</p>
    <div class="t-wrap"><table><caption class="sr">Logistic regression</caption><thead><tr><th>Horizon</th><th>Coin</th><th>Bars (first half / second half)</th><th>Accuracy, second half</th><th>Accuracy of always guessing the common side</th><th>AUC</th><th>Log-loss</th><th>Log-loss of a coin with the base rate</th></tr></thead><tbody>${lr}</tbody></table></div>
    <p class="cap">Table J. P(up | lean, head-count lean, size lean, lean change, funding, efficiency ratio, EMA trend), fitted by ridge logistic regression on the first half and scored on the second. An AUC of 0.5 is a coin. A log-loss above the base-rate coin's means the model is worse than knowing nothing.</p>`;
  }

  function stateTables(edge) {
    let html = "";
    for (const tf of TFS) {
      const t = edge.states.clean.tfs[tf].states.base;
      const mk = (coin) => {
        let rows = "";
        for (const s of STATES) {
          const c = (t[coin] || {})[s];
          if (!c) { rows += `<tr><td>${LABEL[s]}</td><td colspan="10" class="cap">no cases</td></tr>`; continue; }
          const f = c.follow_oos, x = c.fade_oos;
          rows += `<tr><td>${LABEL[s]}</td><td>${c.n_is}</td><td>${c.n_oos}</td><td>${c.all_up_rate == null ? "–" : pct0(c.all_up_rate, 0)}</td>
            <td class="${f ? cls(f.net) : ""}">${f ? sdol(f.ev_usd100) : "–"}</td><td class="${x ? cls(x.net) : ""}">${x ? sdol(x.ev_usd100) : "–"}</td>
            <td>${c.chosen === "NONE" ? "none" : c.chosen}</td><td>${c.p == null ? "–" : fmtP(c.p)}</td><td>${c.p_bh == null ? "–" : fmtP(c.p_bh)}</td><td>${actImg(c.action)}</td></tr>`;
        }
        return `<div class="t-wrap"><table><caption class="sr">States, ${coin}, ${tf}</caption><thead><tr><th>State</th><th>First-half bars</th><th>Second-half bars</th><th>Price up after</th><th>Follow, $100 at 10× (2nd half)</th><th>Fade, $100 at 10× (2nd half)</th><th>Chosen on 1st half</th><th>p</th><th>BH p</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div>`;
      };
      html += `<h4 class="tfh">${tf}</h4>${mk("BOTH")}<details><summary>HYPE and SOL separately, ${tf}</summary>${COINS.map((c) => `<p class="cap"><b>${c}</b></p>${mk(c)}`).join("")}</details>`;
    }
    return html + `<p class="cap">Table S. All nine herd states at each horizon, pooled over HYPE and SOL (open the fold for each coin on its own). A "case" is one bar close with that state. The forward return is the next bar, entered at its open and exited at its close, with 2 × (0.045% fee + slippage) charged. Direction is picked on the first half only, and the second half is the exam.</p>`;
  }

  function crossed(edge) {
    const c = edge.states.clean;
    const rows = [];
    for (const tf of TFS) for (const kind of ["regime", "funding"]) {
      const tab = (c.tfs[tf].states[kind] || {}).BOTH || {};
      const cells = Object.values(tab);
      const withAct = cells.filter((x) => x.chosen && x.chosen !== "NONE" && x.n_oos >= 15);
      const best = withAct.sort((a, b) => (b.oos?.net ?? -9) - (a.oos?.net ?? -9))[0];
      const name = Object.keys(tab).find((k) => tab[k] === best);
      rows.push(`<tr><td>${tf}</td><td>${kind === "regime" ? "state × trend or chop" : "state × funding sign"}</td><td>${cells.length}</td><td>${withAct.length}</td><td>${cells.filter((x) => x.action && x.action !== "DO NOTHING").length}</td><td>${best ? `${name.replace("|", " in ")}: ${best.chosen} ${sdol(best.oos.ev_usd100)}, BH p ${fmtP(best.p_bh)}` : "–"}</td></tr>`);
    }
    let rg = "";
    for (const tf of TFS) for (const coin of COINS) for (const regime of ["TREND", "CHOP"]) {
      const r = (c.regime[tf] || {})[`${coin}|${regime}`]; if (!r) continue;
      const q = (z) => (z ? `${pct(z.net, 2)} <span class="cap">${pct0(z.hit, 0)} hit</span>` : "–");
      rg += `<tr><td>${tf}</td><td>${coin}</td><td>${regime === "TREND" ? "trend" : "chop"}</td><td>${r.n}</td><td>${q(r.follow_herd)}</td><td>${q(r.fade_herd)}</td><td>${q(r.ema_trend)}</td></tr>`;
    }
    return `<div class="t-wrap"><table><caption class="sr">Crossed states</caption><thead><tr><th>Horizon</th><th>Crossing</th><th>Cells</th><th>Cells with a chosen action and 15+ cases</th><th>Surviving the correction</th><th>Best cell (second half)</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>
    <p class="cap">Table X1. The nine states crossed with trend or chop (Kaufman efficiency ratio of 0.30 or more over 20 bars is trend), and with the sign of funding. More cells means more chances to get lucky, so all of them go into the same multiple-testing correction.</p>
    <div class="t-wrap"><table><caption class="sr">Regimes</caption><thead><tr><th>Horizon</th><th>Coin</th><th>Regime</th><th>Bars (2nd half)</th><th>Follow herd, per trade, after costs</th><th>Fade herd</th><th>Just ride the EMA trend</th></tr></thead><tbody>${rg}</tbody></table></div>
    <p class="cap">Table X2. Second-half average trade by regime. Percentages are of price per trade after costs; at 10× multiply by ten.</p>`;
  }

  function quality(edge, live) {
    const qb = edge.quality_backtest, lq = live && live.cohort && live.cohort.quality;
    const NAME = { not_profitable: "no net realised gain in the last 7 days", too_few_trades: "fewer than 5 trading hours with a result", one_hit: "best single hour is over half the gross profit", market_maker: "market-maker pace (fills per day, maker share or hold time)", inconsistent: "most active days lost money, or drawdown above the profit", short_record: "fewer than 3 active days", hedger: "hedged or delta-neutral", wash: "volume without profit (wash-like)", inflated: "gain is mostly unrealised open profit", cash_flow: "deposits or withdrawals distort PnL", unscreened: "not screened yet", tiny: "account under $10,000" };
    const order = ["tiny", "wash", "market_maker", "hedger", "not_profitable", "too_few_trades", "short_record", "one_hit", "inconsistent", "inflated", "cash_flow", "unscreened"];
    let rows = "";
    const lr = (lq && lq.reasons) || {}, br = qb.reasons_at_end || {};
    for (const k of order) {
      if (!lr[k] && !br[k] && k !== "tiny") continue;
      const tiny = k === "tiny" && lq && lq.funnel ? lq.funnel.tiny : null;
      rows += `<tr><td>${NAME[k]}</td><td>${k === "tiny" ? (tiny == null ? "–" : `${tiny.toLocaleString()} of the leaderboard`) : lr[k] ?? 0}</td><td>${k === "tiny" ? "–" : br[k] ?? 0}</td></tr>`;
    }
    const lpass = lq ? lq.passed : null, lscr = lq ? lq.screened : null;
    rows += `<tr class="sep"><td><b>passed every check</b></td><td><b>${lpass ?? "–"} of ${lscr ?? "–"}</b></td><td><b>${br.passed ?? 0} of ${qb.covered_at_end}</b></td></tr>`;
    const f = lq && lq.funnel;
    const fl = lq && lq.funnel_live, rl = lq && lq.real;
    const hu = lq && lq.human;
    const HN = { "fill rate": "fills per day above the human ceiling", "maker share": "mostly maker orders (quoting, not trading)", "no sleep gap": "trades around the clock with no daily quiet stretch", "regular timing": "metronome gaps between trades", "API-like sizes": "same order size over and over", ...NAME };
    const thr = hu ? hu.thresholds : {};
    const wide = hu && fl ? `<div class="facts"><p class="lede"><b>The human hunt.</b> The whole leaderboard, not just the top 500: ${fl.after_filters.toLocaleString()} wallets out of ${fl.leaderboard_rows.toLocaleString()} survive the base filters ($10,000 or more, a profitable month, turnover of at most 100 times equity). ${hu.scanned.toLocaleString()} were scanned for open positions; <b>${hu.holders}</b> hold or recently held HYPE or SOL, and only those can vote. Each gets a 30 day record check (net gain including open profit, enough trades and active days, no hedged books, no deposit games) and then a bot check: fills per day over ${thr.max_fills_per_day}, maker share over ${Math.round(100 * thr.max_maker)}%, no daily quiet stretch of at least ${thr.min_sleep_h} hours, metronome gaps between trades (spread under ${thr.min_gap_cv}), or more than ${Math.round(100 * thr.max_size_repeat)}% of fills at the same size. <b>${hu.passed} pass as real human traders</b> (${lq.broad ? `${lq.broad.passed} pass the record check before the bot check; ` : ""}${fl.real_passed} pass the older strict 7 day screen). They vote in the "Real human traders" herd, the default on the Live tab when it has at least 8 voters in both coins.</p>
      <div class="t-wrap"><table><caption class="sr">Real human traders now</caption><thead><tr><th>Wallet</th><th>Consistency</th><th>Equity</th><th>30-day net</th><th>Longest quiet stretch</th><th>Timing spread</th><th>Holding</th></tr></thead><tbody>${(hu.top || []).map((t) => `<tr><td>${t.a}</td><td>${nf(t.score, 2)}</td><td>${dol(t.eq, 0)}</td><td class="${cls(t.pnl30d)}">${dol(t.pnl30d, 0)}</td><td>${t.sleep_h == null ? "–" : nf(t.sleep_h, 1) + " h"}</td><td>${t.gap_cv == null ? "–" : nf(t.gap_cv, 2)}</td><td>${t.coins.join(", ")}</td></tr>`).join("")}</tbody></table></div>
      <p class="cap">Table W2. The 15 most consistent wallets that pass. Why the other holders were dropped: ${Object.entries(hu.reasons || {}).sort((x, y) => y[1] - x[1]).map(([k, v]) => `${HN[k] || k} ${v}`).join("; ")}. Honest limit: the live human herd has no backtest of its own, because fills only go back about five weeks per wallet. Its calls are shown, not trusted. A bot test can only look at behaviour, not identity, so a careful script could still slip through and a very mechanical person could be dropped.</p></div>` : "";
    return `${wide}<p class="lede">${lq ? `Of the ${lscr} PnL top-500 wallets that hold HYPE or SOL, <b>${lpass}</b> passed the screen.` : ""} In the backtest pool, <b>${br.passed ?? 0} of ${qb.covered_at_end}</b> wallets passed at the end of the window (${Math.round(qb.pass_share_mean * 100)}% on average through the test).</p>
    <div class="t-wrap"><table><caption class="sr">Why wallets were dropped</caption><thead><tr><th>First check a wallet failed</th><th>Live: top ${lscr ?? 500}</th><th>Backtest pool, end of window</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table W. Each dropped wallet is counted once, under the first check it failed, in the order shown. ${f ? `Before this screen, the leaderboard of ${f.rows.toLocaleString()} wallets lost ${f.tiny.toLocaleString()} for equity under $10,000, ${f.not_profitable_month.toLocaleString()} for no gain this month and ${f.turnover.toLocaleString()} for turnover above 100×.` : ""} Every check uses only data at or before the moment of the call. Linked-wallet wash trading (same price, same size, opposite side, within a second, at least 5 times and 30% of a wallet's fills) was looked for in the backtest pool and found in ${qb.linked_wallets} wallets. Hedging of HYPE against SOL removed ${qb.hedged_among_passing_at_end} of the ${qb.passing_at_end} passing wallets at the end of the window. The backtest cannot see maker share, deposits, other coins or unrealised PnL, because the pool stored only net PnL per fill and HYPE and SOL positions; the live screen uses those.</p>`;
  }

  function cleanVsRaw(edge) {
    const rc = edge.raw_vs_clean;
    const keys = Object.keys(rc.raw.x10);
    let rows = "";
    for (const k of keys) {
      const [coin, tf] = k.split("|");
      const g = (c, s) => rc[c][s][k];
      rows += `<tr><td>${coin}</td><td>${tf}</td><td>${g("raw", "x10").n}</td><td class="num-r">${dol(g("raw", "x10").usd)}</td><td>${g("clean", "x10").n}</td><td class="${g("clean", "x10").usd >= 100 ? "num-g" : "num-r"}">${dol(g("clean", "x10").usd)}</td><td class="${cls(g("raw", "r1").usd - 100)}">${dol(g("raw", "r1").usd)}</td><td class="${cls(g("clean", "r1").usd - 100)}">${dol(g("clean", "r1").usd)}</td></tr>`;
    }
    const mt = (c) => edge.states[c].multiple_testing;
    return `<div class="t-wrap"><table><caption class="sr">Raw herd against clean herd</caption><thead><tr><th>Coin</th><th>Horizon</th><th>Raw herd: trades</th><th>$100 becomes, all-in 10×</th><th>Clean herd: trades</th><th>$100 becomes, all-in 10×</th><th>Raw herd, risking 1% a trade</th><th>Clean herd, risking 1% a trade</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table K. Same strategy as the Backtest tab (follow the herd, ladder + breakeven + trail), whole window, on the raw herd (top quarter by prior-week PnL) and on the clean herd (every wallet that passes the screen). The last two columns size each trade to risk 1% of the account with 10× as the ceiling instead of going all-in. Edge tests: raw herd ${mt("raw").n_significant} of ${mt("raw").m_tests} candidate actions survive correction, clean herd ${mt("clean").n_significant} of ${mt("clean").m_tests}.</p>`;
  }

  function variants(edge) {
    const v = edge.variants;
    const rows = [...v.table].sort((a, b) => b.oos_lg - a.oos_lg);
    const keys = Object.keys(rows[0].cells);
    const best = rows.find((r) => r.name === v.best_by_is);
    let tr = rows.map((r) => `<tr class="${r.name === v.best_by_is ? "win" : ""}"><td>${r.name === v.best_by_is ? '<span class="mark-y">' + r.name + "</span>" : r.name}</td><td>${nf(r.is_lg, 3)}</td><td class="${cls(r.oos_lg)}">${nf(r.oos_lg, 3)}</td><td>${r.n_oos}</td>${keys.map((k) => `<td class="${r.cells[k].oos_usd >= 100 ? "num-g" : "num-r"}">${dol(r.cells[k].oos_usd)}</td>`).join("")}</tr>`).join("");
    const wf = v.walk_forward.map((w) => `<tr><td>${w.train.join("+")}</td><td>${w.test}</td><td>${w.picked}</td><td>${nf(w.train_lg, 3)}</td><td class="${cls(w.test_lg)}">${nf(w.test_lg, 3)}</td></tr>`).join("");
    const rnd = keys.map((k) => { const r = v.random_oos[k]; return `<td>${dol(r.median)}<div class="cap">${dol(r.p05)} to ${dol(r.p95)}</div></td>`; }).join("");
    const sh = keys.map((k) => `<td>${dol(v.random_oos[k].always_short)}</td>`).join("");
    const lg = keys.map((k) => `<td>${dol(v.random_oos[k].always_long)}</td>`).join("");
    const mv = keys.map((k) => `<td>${pct(v.random_oos[k].coin_move, 0)}</td>`).join("");
    const head = keys.map((k) => `<th>${k.replace("|", " ")}</th>`).join("");
    return `<div class="t-wrap"><table class="vt"><caption class="sr">All variants</caption><thead><tr><th>Variant (herd / direction / gate / exit)</th><th>1st-half log growth</th><th>2nd-half log growth</th><th>2nd-half trades</th>${head}</tr></thead><tbody>${tr}
      <tr class="sep"><td><b>Coin-flip direction, same gate and exit as the highlighted variant</b><div class="cap">median, 5th to 95th of 100 runs</div></td><td></td><td></td><td></td>${rnd}</tr>
      <tr><td>Always short, same exit (no herd at all)</td><td></td><td></td><td></td>${sh}</tr>
      <tr><td>Always long, same exit</td><td></td><td></td><td></td>${lg}</tr>
      <tr><td>What the coin itself did in the 2nd half</td><td></td><td></td><td></td>${mv}</tr></tbody></table></div>
    <p class="cap">Table V2. ${v.n_variants} variants, each run through the full simulator (stops, targets, fees, funding, liquidation) at ${v.risk_per_trade * 100}% risk per trade. Names read cohort / direction / gate / exit: <i>raw</i> or <i>clean</i> herd; <i>follow</i> or <i>fade</i>; gate <i>none</i>, <i>strong</i> (lean at 0.75 or 0.25), <i>flip</i> (fresh signals only) or <i>trend</i> (only with the EMA trend); exit <i>full</i> (ladder, breakeven, trail) or <i>hold</i> (2 ATR stop, trail, up to 30 bars). Columns show what a $100 account becomes on the second half. The highlighted row had the best first-half log growth. The same window saw the coin fall, so anything that ends up short looks good for free; the bottom rows show how much of it is just that.</p>
    <div class="t-wrap"><table><caption class="sr">Walk-forward</caption><thead><tr><th>Trained on</th><th>Tested on</th><th>Variant picked</th><th>Train log growth</th><th>Test log growth</th></tr></thead><tbody>${wf}</tbody></table></div>
    <p class="cap">Table V3. Walk-forward in three expanding folds (the window is cut into four blocks of about nine days). Each fold picks the best variant on the past and is judged on the next block. A $100 account that followed those picks ended at ${keys.map((k) => `${k.replace("|", " ")} ${dol(v.walk_forward_usd[k])}`).join(", ")}.</p>
    <div class="grid3"><div class="stat"><div class="k">White's reality check p</div><div class="v">${nf(v.reality_check_p, 3)}</div><div class="cap">chance of a best-of-${v.n_variants} this good with no edge at all; small is good, and ${v.reality_check_p > 0.1 ? "this is not small" : "this is small"}</div></div>
    <div class="stat"><div class="k">Deflated Sharpe ratio</div><div class="v">${nf(v.dsr, 3)}</div><div class="cap">probability the best variant's Sharpe is real after ${v.n_variants} tries; 0.95 or more would count</div></div>
    <div class="stat"><div class="k">Picked variant, mean trade, 95% interval</div><div class="v">${pct(v.picked_oos_trade_mean_ci[0], 2)} to ${pct(v.picked_oos_trade_mean_ci[1], 2)}</div><div class="cap">${v.picked_oos_trades} second-half trades, of equity; an interval that includes zero is not an edge</div></div></div>`;
  }

  function lag(edge) {
    const L = edge.why.lag;
    const hs = ["15m", "30m", "1h", "4h"], ds = ["0", "5m", "15m", "30m", "1h"];
    let rows = "";
    for (const d of ds) {
      const x = L.by_delay[d] || {};
      rows += `<tr><td>${d === "0" ? "at the wallet's own fill" : `copied ${d} later`}</td>${hs.map((h) => x[h] ? `<td class="${cls(x[h].mean_bps)}">${nf(x[h].mean_bps, 1)} bps <span class="cap">${pct0(x[h].hit, 0)} hit</span></td>` : "<td>–</td>").join("")}</tr>`;
    }
    return `<div class="t-wrap"><table><caption class="sr">Lag cost</caption><thead><tr><th>You enter</th>${hs.map((h) => `<th>after ${h}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="cap">Table D. ${L.events_from_top_wallets} times a wallet that was in the top quarter by prior-week PnL opened a HYPE or SOL position from flat. Each cell is the average price move in that trade's direction, in basis points of price (1 bp = 0.01%), from the moment you enter to the horizon. The round-trip cost is ${nf(L.round_trip_cost_bps.HYPE, 0)} bps on HYPE and ${nf(L.round_trip_cost_bps.SOL, 0)} bps on SOL, so any cell under that loses money.</p>`;
  }

  function why(edge, live) {
    const w = edge.why, pc = (a, i) => (a ? a[i] : null);
    const f = (x) => nf(x, 0);
    const tw = w.trip_pnl.winners, tl = w.trip_pnl.losers;
    const hold = (g) => w.hold_minutes[g];
    const hm = (m) => (m == null ? "–" : m >= 1440 ? `${(m / 1440).toFixed(1)} days` : m >= 60 ? `${(m / 60).toFixed(1)} h` : `${m.toFixed(0)} min`);
    const cn = w.concentration;
    return `<ul class="facts">
      <li><b>Half of the "winners" are not skilled, they are the lucky half.</b> ${w.winners.n} of the ${w.pool} sampled active wallets made money over the window and ${w.winners.losers} did not. A top-500 leaderboard is the right tail of that, picked after the fact.</li>
      <li><b>Their profit is lumpy.</b> Among the winners, the median wallet made ${pct0(cn.top1_hour_share_pctl[2], 0)} of its gross profit in its single best hour. ${pct0(cn.share_wallets_top1_over_50pct, 0)} made more than half of it in one hour, and ${pct0(cn.share_wallets_top5_over_80pct, 0)} made over 80% in five fills.</li>
      <li><b>They cut losers and let winners run.</b> Their HYPE and SOL round trips win ${pct0(tw.win_rate, 0)} of the time with a payoff ratio of ${nf(tw.payoff, 1)} (average win ${dol(tw.avg_win, 0)} against average loss ${dol(tw.avg_loss, 0)}). The unprofitable wallets win ${pct0(tl.win_rate, 0)} with a payoff of ${nf(tl.payoff, 2)}. A copier who enters late and exits on a rule never gets the same payoff.</li>
      <li><b>They scale in and out.</b> A winner's round trip is a median of ${nf(w.fills_per_trip.winners.median, 0)} fills, and ${pct0(w.fills_per_trip.winners.share_3plus, 0)} of them take three or more. A single copied entry is not their trade.</li>
      <li><b>They hold for a very different time.</b> Median hold of a winning wallet's HYPE or SOL position: ${hm(pc(hold("winners"), 2))}; the middle half runs from ${hm(pc(hold("winners"), 1))} to ${hm(pc(hold("winners"), 3))}. Scalping their direction on 30 minutes does not copy that.</li>
      <li><b>Some of them are not directional at all.</b> ${pct0(w.mm_like_share_of_winners, 0)} of the winners trade at a market-maker pace (over 300 fills a day); the median winner makes ${f(pc(w.fills_per_day.winners, 2))} fills a day and the busiest tenth make ${f(pc(w.fills_per_day.winners, 4))}. Their profit is the spread, not the direction.</li>
      <li><b>Following costs real money; they pay less.</b> The live 500 show a median maker share of ${(live && live.cohort && live.cohort.quality && live.cohort.quality.profile && live.cohort.quality.profile.maker_share_pctl) ? pct0(live.cohort.quality.profile.maker_share_pctl[2], 0) : "–"} (resting orders pay a rebate-level fee) against your taker fee of 0.045% plus slippage on every fill.</li>
      <li><b>Copying is late, and the direction they pick earns nothing anyway.</b> From the wallet's own fill price, the average move in its direction is ${nf((w.lag.by_delay["0"]["30m"] || {}).mean_bps, 1)} bps after 30 minutes and ${nf((w.lag.by_delay["0"]["4h"] || {}).mean_bps, 1)} bps after 4 hours. See Table D.</li></ul>`;
  }

  function renderEdge(edge, live, bt) {
    const mt = edge.states.clean.multiple_testing, mr = edge.states.raw.multiple_testing, v = edge.variants;
    const sigF = [].concat(...TFS.map((tf) => edge.states.clean.features[tf].map((e) => ({ ...e, tf })))).filter((e) => e.bh_sig);
    const nIC = sigF.filter((e) => e.feature !== "trend_ema").length;
    const real = mt.n_significant > 0 || nIC > 0 || v.reality_check_p < 0.05;
    const lead = (edge.leads || []).find((l) => l.cohort === "clean" && l.feature === "trend_ema");
    let html = `<div class="block">${heading(2, "h-noedge", "The verdict on edge", "ink", 31)}
      <p class="lede">${real ? "Something cleared the bar. Read the tables before you get excited." : "No herd edge found."} I tested ${mt.m_tests} candidate rules on the clean herd and ${mr.m_tests} on the raw herd, each chosen on the first half of the data and judged on the second, with the false-discovery rate held to 10%. ${mt.n_significant} survived on the clean herd and ${mr.n_significant} on the raw herd. ${v.n_variants} full strategy variants were also run; the best of them has a reality-check p of ${nf(v.reality_check_p, 2)} and a deflated Sharpe of ${nf(v.dsr, 2)}. The herd's lean predicted the next bar no better than a coin, and the cost of a round trip is far above the typical move. ${lead ? `One thing did get flagged: the plain EMA trend (not a herd signal) on ${lead.coin} ${lead.tf} has a rank correlation of ${nf(lead.ic, 2)} with the next bar (adjusted p ${nf(lead.p_adj, 3)}, ${lead.n_bars} bars). Trading it against the trend earned ${nf(lead.oos.gross * 100, 3)}% before costs per trade on the second half, and a trade costs ${nf(lead.oos.cost * 100, 2)}%, so after costs it lost ${nf(-lead.oos.net * 100, 3)}% per trade. A curiosity, not an edge. ` : ""}I then widened the hunt: copying the winners' trade management, plain non-herd signals (EMA trend, breakouts, funding fades, flush reversals) with the herd as a filter, and two machine-learning models with meta-labelling, ${edge.v2.n_variants_total + 30} variants in all. Several made money in the second half, mostly because the market fell and a short bias paid; none cleared the out-of-sample bar (best reality-check p ${nf(Math.min(edge.v2.reality_check_p, edge.ml.robust.reality_check_p), 2)}). So the playbook says do nothing, and the Kelly maths says bet zero.</p>
      <p class="cap">${edge.window ? `Window ${new Date(edge.window.from_ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" })} to ${new Date(edge.window.to_ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" })} (${edge.window.days.toFixed(1)} days), split at ${new Date(edge.window.split_ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" })}. That is one short, mostly falling market: an edge that exists elsewhere could be invisible here, and a small sample can hide a small edge. What it cannot do is prove one.` : ""}</p></div>`;
    html += `<div class="block rule-top">${heading(2, "h-edge-intro", "Edge maths in plain words", "ink", 32)}<div class="ledger">
      <div class="n">1</div><div class="k">Expected value</div><div>EV = p·W − (1 − p)·L − c. A trade wins W with chance p, loses L otherwise, and always pays costs c (two taker fees plus slippage). Trade only when EV is above zero.</div>
      <div class="n">2</div><div class="k">Break-even hit rate</div><div>Set EV to zero: p* = (L + c) / (W + L). At 10× the costs eat a big share of a scalp's typical move, so p* is far above 50% on short horizons.</div>
      <div class="n">3</div><div class="k">Information coefficient</div><div>The rank correlation between a signal and the next bar's return. 0 is nothing. A p-value from shifting the signal around the calendar keeps its autocorrelation honest.</div>
      <div class="n">4</div><div class="k">Beta posterior</div><div>With k wins in n trades, the hit rate has a Beta(1 + k, 1 + n − k) posterior. A Bayesian bootstrap of the trade results gives the chance that the average trade is above zero.</div>
      <div class="n">5</div><div class="k">Kelly</div><div>The stake that maximises long-run growth: f* = p − (1 − p) / b with b = average win over average loss. If f* is zero or negative the answer is no bet. I would use a quarter of it, capped at 2% of the account.</div>
      <div class="n">6</div><div class="k">Multiple testing</div><div>Test enough rules and some win by luck. Benjamini-Hochberg limits the share of false winners among the ones I keep; White's reality check and the deflated Sharpe ratio ask whether the best of all my variants beats chance.</div></div></div>`;
    html += `<div class="block rule-top">${heading(2, "h-hurdle", "The hurdle you have to clear", "ink", 33)}${hurdle(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-predict", "Does anything predict anything", "ink", 34)}${predict(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-states", "Every herd state, tested", "ink", 35)}${stateTables(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-regime", "Trend or chop", "ink", 36)}${crossed(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-quality", "The wallet check", "ink", 37)}${quality(edge, live)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-cleanraw", "Clean herd against raw herd", "ink", 38)}${cleanVsRaw(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-cohorts", "Which wallets count", "ink", 61)}${cohortsBlock(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-roi", "Who really made 20 percent", "ink", 62)}${roiBlock(edge, live)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-variants", "Everything I tried", "ink", 39)}${variants(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-v2", "Copying how the whales trade", "ink", 63)}${v2Block(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-ml", "Patterns the machine found", "ink", 64)}${mlBlock(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-long", "Two years of candles", "ink", 66)}${longBlock(edge)}</div>`;
    html += edge.stress ? `<div class="block rule-top">${heading(2, "h-ch13", "Stress test of the lead", "ink", 60)}${stressBlock(edge)}</div>` : "";
    html += `<div class="block rule-top">${heading(2, "h-credits", "Borrowed methods, credited", "ink", 65)}${creditsBlock()}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-lag", "What copying late costs", "ink", 40)}${lag(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-why", "Why the whales win and you don't", "ink", 41)}${why(edge, live)}</div>`;
    html += nfaBlock();
    return html;
  }
  return { playbook, meter, renderEdge, cellOf, setCohort: (c) => { COH = c; }, getCohort: () => COH, CNAME, LIVEKEYS };
}
