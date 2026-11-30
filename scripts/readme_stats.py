"""Fill the <!--STATS--> block of README.md from the published data files. Run by scripts/publish_pages.sh.

Every number in the block is read from site/data/*.json; nothing is typed by hand."""
import json, re, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "site" / "data"


def load(name):
    p = D / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


def n(x):
    return "n/a" if x is None else f"{round(x):,}"


def pct(x, d=1):
    return "n/a" if x is None else f"{100 * x:.{d}f}%"


def usd(x):
    if x is None:
        return "n/a"
    s = "+" if x > 0 else "−" if x < 0 else ""
    a = abs(x)
    return f"{s}${a / 1e6:.2f}M" if a >= 1e6 else f"{s}${a:,.0f}"


def lean(t):
    if not t or not t.get("voters"):
        return "no holders"
    p = t["p_long"]
    side = "long lean" if p >= 0.7 else "short lean" if p <= 0.3 else "no lean"
    return f"{side}: {t['long']} long / {t['short']} short of {t['voters']} holders ({pct(p, 0)} long)"


def block():
    u, sn, tp, ab = load("universe"), load("signals_now"), load("trader_pnl"), load("active_baseline")
    ps = load("profitability_study") or {}
    rows = ["| Measure | Value |", "|---|---|"]
    if u:
        rows += [f"| Addresses collected | {n(u['total'])} |",
                 f"| Screened so far | {n(u['total'] - u.get('unscreened', 0))} ({n(u.get('unscreened'))} still in the queue) |",
                 f"| Real traders (strict + probable) | **{n(u.get('real_humans_total'))}** ({n(u.get('real_humans_fastscan'))} strict, {n(u.get('probable_fastscan'))} probable), {pct(u.get('real_humans_total', 0) / u['total'], 2)} of all addresses |"]
    if tp:
        ws = [w for w in tp["wallets"] if w.get("pnl_30d_after_fees") is not None]
        if ws:
            pos = sum(w["pnl_30d_after_fees"] > 0 for w in ws) / len(ws)
            med = statistics.median(w["pnl_30d_after_fees"] for w in ws)
            roi = [w["roi_30d_lb"] for w in ws if w.get("roi_30d_lb") is not None]
            rows.append(f"| Real traders with 30-day fill data | {n(len(ws))}: {pct(pos)} in profit after fees, median {usd(med)}" + (f", median 30-day ROI {pct(statistics.median(roi))}" if roi else "") + " |")
    a30 = load("hl_active_30d")
    if a30 and a30.get("hyperliquid_perps"):
        hp, wide = a30["hyperliquid_perps"], a30.get("all_venues_including_hip4") or {}
        w = a30.get("window") or {}
        win = f"{w.get('start_utc')} to {w.get('end_utc')}"
        rows.append(
            f"| Every wallet with a Hyperliquid perp fill ({win}) | "
            f"{n(hp.get('wallets_ge1'))} with ≥1 fill, {hp.get('pct_profitable_after_fees_ge1')}% profitable after fees; "
            f"{n(hp.get('wallets_ge5'))} with ≥5 fills, {hp.get('pct_profitable_after_fees_ge5')}% profitable after fees "
            f"(see docs/hl-active-30d.md) |"
        )
        if wide.get("wallets_ge5"):
            rows.append(
                f"| Same window, all published venues (perps, spot, HIP-4) | "
                f"{n(wide.get('wallets_ge1'))} with ≥1 fill, {n(wide.get('wallets_ge5'))} with ≥5 fills |"
            )
    elif ab:
        a = ab["all"]
        rows.append(f"| Every wallet with a fill ({ab['window_fills']}) | {n(a['n'])}: {pct(a['share_positive'])} in profit after fees, median {usd(a['median_net_usd'])} |")
    if sn:
        rows.append(f"| Live tiers | {n(sn.get('tracked_wallets'))} tracked, {n(sn.get('persistent_wallets'))} persistent, {n(sn.get('live_herd_wallets'))} on the current live-herd sweep |")
        for coin, c in sn["coins"].items():
            rows.append(f"| {coin}, persistent traders | {lean(c.get('persistent'))} |")
    oos = ps.get("oos_copy_test")
    tests = "No test has shown an edge"
    if oos:
        tests += f" (latest copy test: permutation p {oos.get('permutation_p')}, passed: {'yes' if oos.get('passed') else 'no'})"
    rows.append(f"| Copying them | {tests} |")
    when = (sn or {}).get("built_at_ist") or (u or {}).get("updated_ist") or ""
    return f"Updated {when}. Refreshed from `site/data/` on every publish.\n\n" + "\n".join(rows)


NOT = re.compile(r"not shown|no variant|does not pass|neither|not pass|fail", re.I)


def first(v):
    t = re.sub(r"^EDGE NOT SHOWN: ", "", str(v or "")).split(". ")[0].rstrip(".")
    return t[:1].upper() + t[1:]


def tests_block():
    rows = []
    add = lambda name, result, ok, doc: rows.append(f"| {name} | {result} | {'passed' if ok else 'no edge'} | [write-up]({doc}) |")
    ps = load("profitability_study") or {}
    o = ps.get("oos_copy_test")
    if o:
        add("Copy the most consistent traders (picked 19 Oct to 2 Nov, tested 3 to 17 Nov)", f"green hours {pct(o.get('green_hour_share'))}, permutation p {o.get('permutation_p')}", o.get("passed"), "docs/profitability-study.md")
    oc = ps.get("oos_copy_test_costed")
    if oc and oc.get("results"):
        r = oc["results"].get("OOS") or {}
        fr = oc["results"].get("FRESH") or {}
        rp = (oc.get("reality_check") or {}).get("FRESH") or {}
        add("Same wallets, with fees and slippage",
            f"OOS {r.get('filled', 0)} fills, total {usd(r.get('total_usd'))}; FRESH {fr.get('filled', 0)} fills, total {usd(fr.get('total_usd'))}, reality-check p {rp.get('p')}",
            oc.get("passed"), "docs/profitability-study.md")
    pc = ((ps.get("persistence") or {}).get("recheck_18_nov_onward") or {}).get("picked_vs_control")
    if pc:
        add("Picked traders against rejected profitable ones, from 18 Nov", f"median difference {pct(pc['median_diff'])}, p {pc['permutation_p']} for picked being better", pc["permutation_p"] < 0.05 and pc["median_diff"] > 0, "docs/fastscan.md")
    b = load("backtest")
    if b:
        v = b["verdict"]
        add(f"Follow the herd lean ({b['pool']['wallets']} wallets, {b['window']['days']:.0f} days, 8 cells)", f"{v['printed']} of {v['cells']} cells pass", v["printed"] > 0, "docs/backtest-candidates.md")
    c = load("cand_wf")
    if c:
        add(f"Re-test the two best cells on {c['days']} days", "; ".join(f"{k}: {x['trades']} trades, $100 to ${100 * (1 + x['total_return']):.2f}" for k, x in c["candidates"].items()), any(x["passed"] for x in c["candidates"].values()), "docs/backtest-candidates.md")
    f = load("fastbt")
    if f:
        add("Replay of the live call", f"fresh-data reality-check p {f['reality_check']['FRESH']['p']}", not NOT.search(f["verdict"]), "docs/fastbt.md")
    for k, name, doc in [("wf_results", "A year of public fills, walked forward", "docs/fastbt-walkforward.md"), ("wf_hf2", "Order flow and liquidations", "docs/fastbt-hf2.md"),
                         ("fastbt_ideas", "Ideas on the clean window", "docs/fastbt-ideas.md"), ("asym_wf", "Asymmetric herd rule", "docs/herd-asymmetric.md"),
                         ("scalp_wf", "Herd scalp setups", "docs/herd-scalp.md"), ("profit_ideas", "Profitability-study ideas", "docs/profit-ideas-results.md")]:
        d = load(k)
        if d:
            add(name, first(d.get("verdict")), not NOT.search(d.get("verdict") or ""), doc)
    w = load("winners")
    if w:
        add("Turn the winners' habits into rules", f"reality-check p {w['reality_check_p']['out_of_sample_pre_2026_08']:.2f}", w.get("passes"), "docs/winners.md")
    m = (load("meter") or {}).get("backtest")
    if m:
        a, ho = m.get("all") or {}, m.get("holdout") or {}
        add("One meter from every input (equal weights, BUY/SELL at ±30)", f"{a.get('trades', 0)} trades, {a.get('expectancy_R', 0):+.3f}R each after costs; holdout {ho.get('expectancy_R', 0):+.3f}R, DSR {m.get('dsr')}, reality-check p {m.get('reality_check_p')}", m.get("passed"), "docs/meter.md")
    h = load("hf_models")
    if h:
        add("TimesFM 2.5 and Chronos-2 forecasts (Hugging Face)", f"fresh-data reality-check p {h['reality_check']['FRESH']['p']}", not NOT.search(h["verdict"]), "docs/hf-models-results.md")
    passed = sum(1 for r in rows if "| passed |" in r)
    head = f"**{passed} of {len(rows)} tests passed.**" if passed else f"**None of the {len(rows)} completed tests has shown an edge.**"
    return head + "\n\n| Test | Result | Verdict | |\n|---|---|---|---|\n" + "\n".join(rows)


def meter_block():
    m = load("meter")
    if not m or not m.get("coins"):
        return "The meter has not been built yet."
    rows = []
    for c, r in m["coins"].items():
        p = r.get("plan")
        plan = f"{p['side'].lower()} at {p['entry']:.2f}, stop {p['stop']:.2f}, TP1 {p['tp1']:.2f}, TP2 {p['tp2']:.2f}" if p else "none (neutral band)"
        top = (r.get("reasons_for") or ["no input strong enough to name"])[0]
        rows.append(f"| {c} | **{r['label']}** | {r['score']:+.1f} | {r['inputs_used']} of {r['inputs_total']} | {top} | {plan} |")
    b = m.get("backtest") or {}
    sc = m.get("scorecard") or {}
    a = b.get("all") or {}
    tail = (f"Backtest of the {len(b.get('inputs_tested') or [])} inputs that have history ({b.get('period', ['?', '?'])[0]} to {b.get('period', ['?', '?'])[1]}, costs included): "
            f"{a.get('trades', 0)} trades, hit rate {pct(a.get('hit_rate'), 0)}, {a.get('expectancy_R', 0):+.3f}R per trade; "
            f"{'passes' if b.get('passed') else 'does not pass'} the preregistered rule. " if b else "")
    live = f"Live scorecard: {sc.get('logged', 0)} calls logged, {sc.get('closed', 0)} resolved" + (f", average {sc['avg_R']:+.2f}R." if sc.get("avg_R") is not None else ".")
    return (f"Built {m.get('built_at_ist')}. Label: **{m.get('label')}**.\n\n| Coin | Reading | Score | Inputs with data | Strongest reason | Trade plan |\n|---|---|---|---|---|---|\n"
            + "\n".join(rows) + f"\n\n{tail}{live}")


def main():
    rd = ROOT / "README.md"
    s = rd.read_text()
    if "<!--STATS-->" not in s:
        return
    s2 = re.sub(r"<!--STATS-->.*?<!--/STATS-->", lambda m: f"<!--STATS-->\n{block()}\n<!--/STATS-->", s, flags=re.S)
    s2 = re.sub(r"<!--TESTS-->.*?<!--/TESTS-->", lambda m: f"<!--TESTS-->\n{tests_block()}\n<!--/TESTS-->", s2, flags=re.S)
    s2 = re.sub(r"<!--METER-->.*?<!--/METER-->", lambda m: f"<!--METER-->\n{meter_block()}\n<!--/METER-->", s2, flags=re.S)
    if s2 != s:
        rd.write_text(s2)
    print("README stats updated")


if __name__ == "__main__":
    main()
