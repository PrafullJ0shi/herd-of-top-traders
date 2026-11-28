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
  const cellOf = (edge, tf, coin, state, cohort = "clean") => (((edge.states[cohort].tfs[tf] || {}).states || {}).base || {})[coin]?.[state];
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
      const st = live && live.assets[coin].state;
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
    const m = edge.states.clean.multiple_testing;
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
      const st = live.assets[coin].state || {};
      let rows = "";
      for (const tf of TFS) rows += meterRow(edge, coin, tf, st[tf]);
      html += `<div class="meter"><h4>${coin}</h4><div class="t-wrap"><table><caption class="sr">Edge meter, ${coin}</caption><thead><tr><th>Horizon</th><th>Herd state now</th><th>Cases (2nd half)</th><th>Better side, EV per $100 at 10×</th><th>Hit rate (95% interval)</th><th>P(edge above 0)</th><th>Kelly f*</th><th>Risk on $100</th><th>Decision</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
    }
    return html + `<p class="cap">Table M. The edge meter reads the live state of each coin, looks up what that state did on the second half of the backtest, and does the maths. EV is the average result of one trade after fees and slippage. P(edge above 0) is the share of a Bayesian bootstrap of those trades whose average is positive. Kelly f* = p − (1 − p) / b, with p the hit rate and b the average win over the average loss; a negative Kelly means the bet loses money on average, so the stake is zero. A bet needs a surviving cell and P(edge above 0) of at least 90%.</p>`;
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
    return `<p class="lede">${lq ? `Of the ${lscr} top wallets, <b>${lpass}</b> passed the screen and vote in the live herd.` : ""} In the backtest pool, <b>${br.passed ?? 0} of ${qb.covered_at_end}</b> wallets passed at the end of the window (${Math.round(qb.pass_share_mean * 100)}% on average through the test).</p>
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
      <p class="lede">${real ? "Something cleared the bar. Read the tables before you get excited." : "No herd edge found."} I tested ${mt.m_tests} candidate rules on the clean herd and ${mr.m_tests} on the raw herd, each chosen on the first half of the data and judged on the second, with the false-discovery rate held to 10%. ${mt.n_significant} survived on the clean herd and ${mr.n_significant} on the raw herd. ${v.n_variants} full strategy variants were also run; the best of them has a reality-check p of ${nf(v.reality_check_p, 2)} and a deflated Sharpe of ${nf(v.dsr, 2)}. The herd's lean predicted the next bar no better than a coin, and the cost of a round trip is far above the typical move. ${lead ? `One thing did get flagged: the plain EMA trend (not a herd signal) on ${lead.coin} ${lead.tf} has a rank correlation of ${nf(lead.ic, 2)} with the next bar (adjusted p ${nf(lead.p_adj, 3)}, ${lead.n_bars} bars). Trading it against the trend earned ${nf(lead.oos.gross * 100, 3)}% before costs per trade on the second half, and a trade costs ${nf(lead.oos.cost * 100, 2)}%, so after costs it lost ${nf(-lead.oos.net * 100, 3)}% per trade. A curiosity, not an edge. ` : ""}So the playbook says do nothing, and the Kelly maths says bet zero.</p>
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
    html += `<div class="block rule-top">${heading(2, "h-variants", "Everything I tried", "ink", 39)}${variants(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-lag", "What copying late costs", "ink", 40)}${lag(edge)}</div>`;
    html += `<div class="block rule-top">${heading(2, "h-why", "Why the whales win and you don't", "ink", 41)}${why(edge, live)}</div>`;
    html += nfaBlock();
    return html;
  }
  return { playbook, meter, renderEdge, cellOf };
}
