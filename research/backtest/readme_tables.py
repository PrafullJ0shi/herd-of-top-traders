"""Fill the numbered blocks of README.md from the result files: python research/backtest/readme_tables.py"""
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
J = lambda p: json.loads((ROOT / p).read_text())


def put(s, tag, body):
    return re.sub(rf"<!--{tag}-->.*?<!--/{tag}-->", lambda m: f"<!--{tag}-->\n{body}\n<!--/{tag}-->", s, flags=re.S)


_cw = ROOT / "site/data/cand_wf.json"
CW = ""
if _cw.exists():
    _c = J("site/data/cand_wf.json"); CW = _c["verdict"].rstrip(".").lower() + " (random-direction p " + " and ".join(f"{v['random_direction_p']:.2f}" for v in _c["candidates"].values()) + ")"
b = J("site/data/backtest.json"); W = b["window"]; pl = b["pool"]
rows = ["| Asset | Timeframe | Trades | Trades/day | Win rate | Payoff | $100 becomes |", "|---|---|---:|---:|---:|---:|---:|"]
for coin in ("HYPE", "SOL"):
    for tf in ("30m", "1h", "4h", "1d"):
        s = b["main"][coin][tf]["stats"]; n = s["n"]
        win = f"{100*s['win_rate']:.0f}%" if s.get("win_rate") is not None else "n/a"; pay = f"{s['payoff']:.2f}" if s.get("payoff") else "n/a"
        rows.append(f"| {coin} | {tf} | {n} | {n / W['days']:.2f} | {win} | {pay} | ${100 * (1 + s['total_return']):.2f} |")
v = b["verdict"]
above_l = [f"{c} {tf}" for c in ("HYPE","SOL") for tf in ("30m","1h","4h","1d") if b["main"][c][tf]["stats"]["total_return"] > 0]
n_above = len(above_l); above = ", ".join(above_l)
bt = (f"On {pl['wallets']} randomly drawn active wallets, {W['days']:.1f} days of public fills (latest data), following the quality-weighted herd with the final rules (one trade a day, post-only limit entry with maker fees, exit model **{b['winner']}**, 10x, funding charged) gave {v['printed']} of {v['cells']} cells that pass the bar (return above $100, positive in the second half, at least 15 trades, better than 90% of coin-flip runs). " + (f"{n_above} cells end above $100 ({above}), but each has too few trades or fails another test. " if n_above else "") +
      "The first decision bar of the UTC day on which the herd leans at least 75% one way is the day's only trade, and only if its limit fills.\n\n" + "\n".join(rows) +
      "\n\n**How to read this table:** the last column is the final balance of a $100 account, not profit ($0.00 is a wiped account). Each row is one of eight cells and the ones above $100 are the best of eight, picked after the fact, on 5 to 23 trades, so small samples and best-of-eight selection mean none of this is proven. " +
      ("Preregistered re-test of HYPE 1h and SOL 1d on 335 days: " + CW + " ([details](docs/backtest-candidates.md)).\n\n" if CW else "\n\n") +
      "Exit model picked on the first half only. Full tables, equity curves, baselines, worked trades and bias tests are on the Backtest tab.")
s = (ROOT / "README.md").read_text(); s = put(s, "BT", bt)
F = J("site/data/final_backtest.json"); names = {"legacy_market": "Old rule (taker entry, size-weighted votes)", "quality_market": "Quality-only votes, taker entry", "limit": "**Final: quality votes + post-only limit**", "limit_ema": "Final + 4h EMA 200 gate", "limit_pool": "Final + limit beyond the stop pool", "limit_pool_ema": "Final + pool limit + EMA 200 gate"}
cells = list(F["cells"]["limit"]); hdr = "| Variant | " + " | ".join(c.replace("|", " ") for c in cells) + " | Fill rate |"
tab = [hdr, "|---|" + "---:|" * (len(cells) + 1)]
for k, nm in names.items():
    cs = F["cells"][k]; o = sum(cs[c]["full"]["orders"] or 0 for c in cells); f = sum(cs[c]["full"]["fills"] or 0 for c in cells)
    tab.append(f"| {nm} | " + " | ".join(f"${cs[c]['full']['usd']:.0f} ({cs[c]['full']['n']})" for c in cells) + f" | {f'{100*f/o:.0f}% ({f} of {o})' if o else 'n/a'} |")
wf, rc = F["walk_forward"], F["reality"]; co = F["costs"]
import math
geo = lambda xs: sum(xs) / len(xs)
g = lambda k: geo([co[k][c]["usd"] for c in cells])
fin = ("**Final-rules re-run** (`research/backtest/final_rerun.py`, $100 at 10x, one trade a day, trades in brackets): \n\n" + "\n".join(tab) +
       f"\n\nWalk-forward: picked on the first half, **{names[wf['selected_on_first_half']].replace('**','')}**; second half, mean $100 outcome per cell: " + "; ".join(f"{names[k].replace('**','').split(' (')[0]} ${v:.0f} (median ${wf['second_half_usd_median_per_cell'][k]:.0f})" for k, v in wf["second_half_usd_mean_per_cell"].items()) +
       f". Reality check over {rc['series']} variant-by-cell series ({rc['T_days']} days): studentised p = {rc['p_studentised']:.2f}, raw p = {rc['p_raw']:.2f}. "
       f"Costs on the final rule (mean outcome per cell): base ${g('base'):.0f}, fees doubled ${g('fees_x2'):.0f}, fees doubled and slippage tripled ${g('fees_x2_slip_x3'):.0f}. No edge is proven.")
s = put(s, "FINAL", fin)
H = J("data/herd.json")["cohort"]["quality"]["funnel_live"]; hr = H["human_reasons"]
grp = {"market-making bots": ["market_maker", "maker share", "fill rate"], "other bots": ["API-like sizes", "no sleep gap", "bot"], "hedgers": ["hedger"], "wash": ["wash"], "one-hit wonders": ["one_hit"], "not profitable": ["not_profitable", "inconsistent", "inflated"], "too few trades": ["too_few_trades", "short_record"], "deposit games": ["cash_flow"]}
dr = sorted(((n, sum(hr.get(k, 0) for k in ks)) for n, ks in grp.items()), key=lambda x: -x[1])
fun = (f"> **{H['leaderboard_rows']:,} wallets scanned → {H['universe']:,} pass the basic screen → {H['holding']} hold HYPE or SOL now → only {H['human_passed']} real traders.**\n>\n> Dropped among the {H['holding']} holders: " + ", ".join(f"{n} {v}" for n, v in dr if v) + ". Degen caption: the leaderboard is mostly bots farming rebates; copy the few humans.")
s = put(s, "FUNNEL", fun)
if (ROOT / "data/census_all.json").exists():
    C = J("data/census_all.json"); lb = C["leaderboard"]
    names = {"leaderboard": "leaderboard", "x": "X posts", "vault": "vault leaders", "lb:allwindows": "leaderboard week+all-time"}
    srcs = "; ".join(f"{names.get(k, k.replace('web:', 'web: '))} {v['found']} found, {v['screened']} screened, {v['passed']} real" for k, v in C["per_source"].items())
    cen = (f"> **Census: {C['real_humans']} real human traders found so far in the original source-by-source pass (early target 100)**, {C['from_new_sources_only']} of them only through the new sources. Leaderboard check: {lb['screened']:,} of {lb['universe']:,} wallets screened{'' if lb['complete'] else ' (still running)'}. "
           f"Per source: {srcs}. Same fixed tests for every source, ranked by month ROI %, size gives no weight. Updated {C['updated_ist']}.")
    # do not leave 29 as if it were the current total — fastscan on the wider universe is the live count
    try:
        import sqlite3
        dbp = ROOT / "data/universe/fastscan.sqlite"
        if dbp.exists():
            cx = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
            rh = cx.execute("select count(*) from wallets where status='real_human'").fetchone()[0]
            pr = cx.execute("select count(*) from wallets where status='probable'").fetchone()[0]
            cen += f" The current fastscan of the wider universe stands at {rh} verified (strict) and {pr} probable; those figures are the ones in the Universe and Herd now blocks."
    except Exception:
        pass
    s = put(s, "CENSUS", cen)
af = ROOT / "data/audit/audit.json"
if af.exists():
    A = J("data/audit/audit.json"); g = A["ground_truth"]; h, bo, bk = g["humans"], g["bots"], A["bulk"]; mm = bk["old_market_maker_rejects"]
    checks = {"market_maker": "Old market-maker rule (over 300 fills/day or maker share over 70%)", "maker_share>0.5": "Maker share over 50%", "fill_rate>100": "Over 100 fills a day", "no_sleep_gap": "No 4-hour quiet stretch", "too_few_trades": "Fewer than 12 trading hours", "short_record": "Fewer than 7 active days", "one_hit": "One hour holds over half the profit", "not_profitable": "Not profitable in window"}
    rows = "\n".join(f"| {v} | {h['per_check_rejection_rate'][k]*100:.0f}% | {bo['per_check_rejection_rate'][k]*100:.0f}% |" for k, v in checks.items())
    txt = (f"Ground truth: {h['n']} publicly attributed discretionary traders and {bo['n']} known market-making or bot wallets, all with fills on record. Share rejected by each old check:\n\n| Old check | Humans | Bots |\n| --- | --- | --- |\n{rows}\n\n"
           f"The old rules flagged {h['old_flagged_nonhuman']} of {h['n']} humans as non-human. The old market-maker rule hit {mm['n']:,} wallets; the median of them made {mm['median_fills_per_day']:.0f} fills a day and {mm['share_below_100_fills_per_day']*100:.0f}% made 100 or fewer. "
           f"The scored model flags {h['new_flagged_nonhuman']} of {h['n']} humans and {bo['new_flagged_nonhuman']} of {bo['n']} bots on behaviour alone, and passes {bo['new_pass_real_trader']} of {bo['n']} bots as real traders (AUC of human probability {g['auc_new_human_prob']:.2f}; small sample, so a sanity check, not a fit). "
           f"Over the {bk['wallets_with_cached_fills']:,} wallets with fills on record: old rules {bk['old_pass_approx']} pass, new model {bk['new_pass']} pass ({bk['new_only']} new).")
    s = put(s, "AUDIT", txt)
pf = ROOT / "data/public_traders.json"
if pf.exists():
    P = J("data/public_traders.json"); ppl = [r for r in P["rows"] if r["kind"] == "person"]
    rows = "\n".join(f"| {r['handle']} | {'n/a' if r['roi_month_pct'] is None else str(r['roi_month_pct']) + '%'} | {r['old']} | {r['new']} | [{r['confidence']}]({r['source_url']}) |" for r in ppl)
    s = put(s, "PUBLIC", f"**Public traders** ({len(ppl)} publicly attributed wallets; handles and sources are public, ownership is not verified by us; ROI is last-30-day perp PnL over mean account value)\n\n| Public handle | Month ROI | Old verdict | New verdict | Attribution |\n| --- | --- | --- | --- | --- |\n{rows}")
uf = ROOT / "data/universe/fastscan_stats.json"
U, st, tot = {}, {}, 0
if uf.exists():
    U = J("data/universe/fastscan_stats.json"); st = U.get("by_status") or {}; tot = U.get("total") or 0
# prefer the live fastscan table when it exists, so the README does not lag a stale stats file
dbp = ROOT / "data/universe/fastscan.sqlite"
if dbp.exists():
    import sqlite3
    cx = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
    tot = cx.execute("select count(*) from wallets").fetchone()[0]
    st = dict(cx.execute("select status, count(*) from wallets group by 1"))
if tot:
    c = J("data/universe/collector.json") if (ROOT / "data/universe/collector.json").exists() else {}
    passed_a = sum(st.get(k, 0) for k in ("A_pass", "B_pass", "B_fail", "C_fail", "real_human", "probable"))
    passed_b = sum(st.get(k, 0) for k in ("B_pass", "C_fail", "real_human", "probable"))
    srcs = "; ".join(f"{k.replace('web:', 'web ')} {v:,}" for k, v in list((U.get("by_source") or {}).items())[:12])
    extra = ""
    if (ROOT / "data/universe/hf_expand.json").exists():
        E = J("data/universe/hf_expand.json")
        extra += f" Reservoir fill year: {E.get('unique_wallets', 0):,} wallets over {E.get('days_in_table', 0)} published days."
    if (ROOT / "data/universe/hf_hub_stats.json").exists():
        H = J("data/universe/hf_hub_stats.json")
        extra += f" Other Hugging Face Hub address lists: {H.get('unique_wallets', 0):,} unique, {H.get('new_vs_fastscan', 0):,} new to the table at ingest (see docs/hf-sources.md)."
    if (ROOT / "data/hl_active_30d.json").exists():
        A30 = J("data/hl_active_30d.json")
        hp = A30.get("hyperliquid_perps") or {}
        wide = A30.get("all_venues_including_hip4") or {}
        w = A30.get("window") or {}
        extra += (f" Latest published 30-day fill window ({w.get('start_utc')} to {w.get('end_utc')} UTC): "
                  f"{hp.get('wallets_ge5', 0):,} wallets with at least 5 Hyperliquid perp fills, "
                  f"{hp.get('pct_profitable_after_fees_ge5')}% of them profitable after fees; "
                  f"{wide.get('wallets_ge5', 0):,} with at least 5 fills across all published venues including spot and HIP-4 "
                  f"(see docs/hl-active-30d.md).")
    uni = (f"> **Universe: {tot:,} wallet addresses tracked** ({srcs}). Trade-feed collector: {c.get('addresses', 0):,} distinct wallets seen in public trades; explorer feed: {(J('data/universe/explorer.json')['addresses'] if (ROOT / 'data/universe/explorer.json').exists() else 0):,} more. "
           f"Fastscan counted {st.get('real_human', 0)} verified (strict) and {st.get('probable', 0)} probable, {st.get('real_human', 0) + st.get('probable', 0)} in all. "
           f"Fastscan so far: {passed_a:,} cleared stage A (account value), {passed_b:,} cleared stage B (month profit), {st.get('real_human', 0)} verified (strict) and {st.get('probable', 0)} probable from this scan; rates per minute A {(U.get('meta') or {}).get('rate_A_per_min', 'n/a')}, B {(U.get('meta') or {}).get('rate_B_per_min', 'n/a')}, C {(U.get('meta') or {}).get('rate_C_per_min', 'n/a')}.{extra}")
    s = put(s, "UNIVERSE", uni)
# live herd snapshot: universe, tiers, HYPE/SOL splits, call record, honest backtest line
sn = J("data/signals_now.json") if (ROOT / "data/signals_now.json").exists() else {}
gr = J("data/grades.json") if (ROOT / "data/grades.json").exists() else {}
coins = sn.get("coins") or {}
def split_line(coin, key, label=None):
    st = (coins.get(coin) or {}).get(key) or {}
    if not st:
        return "n/a"
    tot = st.get("tier_total"); flat = st.get("flat"); voters = st.get("voters") or 0
    hold = f"; {round(100 * max(st['p_long'], 1 - st['p_long']))}% {'long' if (st.get('p_long') or 0) >= 0.5 else 'short'} of the {voters} that hold {coin}" if voters and st.get("p_long") is not None else ""
    return f"{st.get('short', 0)} short / {st.get('long', 0)} long / {st.get('flat', 0)} flat of {tot}{hold}"
def usd(x):
    if x is None: return "n/a"
    ax = abs(x)
    return f"${ax / 1e6:.2f}M" if ax >= 1e6 else (f"${ax / 1e3:.0f}k" if ax >= 1e3 else f"${x:.0f}")
ist = sn.get("built_at_ist") or ""
stt = st or ((U or {}).get("by_status") or {})
gs = gr.get("stats") or {}
traded, fills = gs.get("traded"), gs.get("traded")
no_fill = gs.get("no_fill")
n_calls = gs.get("calls")
bal = gs.get("final_balance")
track = (f"Live track record: {n_calls} call{'s' if n_calls != 1 else ''} graded, {gs.get('traded') or 0} filled, {no_fill or 0} no-fill, equity ${bal:.0f} of $100."
         if n_calls is not None else "Live track record: no graded calls yet.")
now = (f"> **Herd now ({ist or 'time n/a'}).** Universe: {tot:,} addresses. Fastscan: {stt.get('real_human', 0)} verified (strict human checks), {stt.get('probable', 0)} probable (scored model). "
       f"Live tiers: {sn.get('tracked_wallets', 'n/a')} verified wallets with a HYPE or SOL record, {sn.get('persistent_wallets', 'n/a')} persistent, {sn.get('live_herd_wallets', 'n/a')} on the current live-herd sweep. "
       f"HYPE — verified: {split_line('HYPE','verified')}; persistent: {split_line('HYPE','persistent')}; live herd: {split_line('HYPE','live_herd')}. "
       f"SOL — verified: {split_line('SOL','verified')}; persistent: {split_line('SOL','persistent')}; live herd: {split_line('SOL','live_herd')}. "
       f"{track} Backtest status: no proven edge (0 of 8 quality-weighted cells pass the published bar; walk-forward, the reality check, the herd-lean replay on the larger verified set, the top-consistency copy test, the profitability-idea tests, and the Hugging Face TimesFM/Chronos-2 tests do not pass). Paper only, not advice.")
if "<!--NOW-->" not in s:
    s = s.replace("<!--/UNIVERSE-->", "<!--/UNIVERSE-->\n\n<!--NOW-->\n\n<!--/NOW-->", 1)
s = put(s, "NOW", now)
(ROOT / "README.md").write_text(s); print("README updated")
