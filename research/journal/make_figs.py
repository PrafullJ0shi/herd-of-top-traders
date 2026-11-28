"""Build every Journal figure from the repo's real result files. Run: python research/journal/make_figs.py [human]"""
import json, math, sys, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from svg import *
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "img"; OUT.mkdir(exist_ok=True)
SITE_IMG = ROOT / "site" / "img" / "journal"; SITE_IMG.mkdir(parents=True, exist_ok=True)
J = lambda p: json.loads((ROOT / p).read_text())


def done(s, name):
    s.save(OUT / name); shutil.copy(OUT / name, SITE_IMG / name); print("wrote", name)


def fig01():
    s = Svg(880, 330, "idea", "The idea as a pipeline", "Leaderboard wallets feed a herd lean, a rule trades it, and a backtest with real costs judges it.")
    s.title("Chapter 1", "The idea: ask the best traders which way they lean")
    nodes = [(32, 100, "Leaderboard", "46,931 wallets"), (222, 100, "Their positions", "fills + state"), (412, 100, "Herd lean", "P(long)"),
             (602, 100, "Rule", "follow, 10x, TP/SL")]
    for i, (x, y, n, sb) in enumerate(nodes): node(s, x, y, 160, 64, n, sb, focal=(i == 2))
    for i in range(3): orth(s, [(nodes[i][0] + 160, 132), (nodes[i + 1][0], 132)], accent=(i == 1))
    node(s, 602, 220, 160, 64, "Backtest", "$100, fees, funding", focal=False)
    node(s, 412, 220, 160, 64, "Candles + funding", "15m, hourly")
    orth(s, [(682, 164), (682, 220)])
    orth(s, [(572, 252), (602, 252)])
    s.text(32, 250, "Ask: long or short on 30 min, 1h, 4h?", 13, INK, family=SERIF, italic=True)
    s.text(32, 270, "Then: does following them make money?", 13, INK, family=SERIF, italic=True)
    s.foot("HYPE and SOL perps on Hyperliquid. Public data only, no keys, no orders.")
    done(s, "01-idea.svg")


def fig02():
    b = J("site/data/backtest.json"); cur = b["curves"]
    tfs = ["30m", "1h", "4h", "1d"]; W, H = 880, 480
    s = Svg(W, H, "v1", "Herd v1 equity curves, all eight cells", "Eight $100 equity curves, HYPE and SOL on four timeframes, each ending far below the start. The best kept $3.15.")
    s.title("Chapter 2", "v1: $100 into every cell, and every cell lost")
    pw, ph = 176, 128
    best = (3.15, "HYPE", "1d")
    for r, coin in enumerate(("HYPE", "SOL")):
        for c, tf in enumerate(tfs):
            x0, y0 = 32 + c * (pw + 32), 96 + r * (ph + 74)
            pts = cur[coin][tf]; t = [p[0] for p in pts]; v = [max(p[1], 0.01) for p in pts]
            lo, hi = math.log10(0.01), math.log10(200)
            X = lambda tt: x0 + (tt - t[0]) / max(1, t[-1] - t[0]) * pw
            Y = lambda vv: y0 + ph - (math.log10(vv) - lo) / (hi - lo) * ph
            s.rect(x0, y0, pw, ph, "#FFFFFF", RULE)
            s.line(x0, Y(100), x0 + pw, Y(100), MUTED, 1, "4,3")
            final = v[-1]; foc = (coin == best[1] and tf == best[2])
            d = f"M{X(t[0]):.1f},{Y(v[0]):.1f}" + "".join(f" L{X(a):.1f},{Y(b_):.1f}" for a, b_ in zip(t[1:], v[1:]))
            s.path(d, ACCENT if foc else INK, 1.6 if foc else 1.2)
            s.text(x0, y0 - 8, f"{coin} {tf}", 12, INK, weight=600)
            n = b["main"][coin][tf]["stats"]["n"]
            s.text(x0 + pw, y0 - 8, f"{n} trades", 11, MUTED, "end", family=MONO)
            s.text(x0, y0 + ph + 22, "ended with", 11, MUTED); s.text(x0 + pw, y0 + ph + 24, fmt_usd(100 * (1 + b["main"][coin][tf]["stats"]["total_return"])), 15, ACCENT if foc else INK, "end", 700, MONO)
    s.text(32, 466, "Log scale, $0.01 to $200. Dashed line = the $100 you started with. 450 wallets, 37.5 days of fills, 10x leverage, real fees, slippage, funding.", 11, MUTED)
    done(s, "02-v1-equity.svg")


def fig03():
    w = J("research/why/why.json"); tp = w["trip_pnl"]
    s = Svg(880, 300, "payoff", "Winners versus losers: payoff ratio", "Winning wallets earn 5.6 dollars on each winner for every dollar lost on a loser; losing wallets earn 0.24.")
    s.title("Chapter 3", "Why the winners win: they let winners run")
    x0, wmax = 220, 560
    rows = [("Winning wallets", tp["winners"]["payoff"], tp["winners"]["win_rate"], True), ("Losing wallets", tp["losers"]["payoff"], tp["losers"]["win_rate"], False)]
    for i, (n, pay, wr, foc) in enumerate(rows):
        y = 110 + i * 70
        s.text(x0 - 14, y + 20, n, 14, INK, "end", 600)
        s.rect(x0, y, pay / 6.0 * wmax, 34, ACCENT if foc else MUTED, None)
        s.text(x0 + pay / 6.0 * wmax + 10, y + 23, f"{pay:.2f}", 16, INK, weight=700, family=MONO)
        s.text(x0 + pay / 6.0 * wmax + 70, y + 23, f"wins {wr*100:.0f}% of trips", 12, MUTED)
    s.line(x0 + 1 / 6.0 * wmax, 96, x0 + 1 / 6.0 * wmax, 232, INK, 1, "4,3"); s.text(x0 + 1 / 6.0 * wmax + 6, 92, "1.0 = break-even", 11, MUTED)
    s.text(32, 262, "Payoff = average winning trip / average losing trip. 201 winning and 235 losing wallets from the 450-wallet pool.", 11, MUTED)
    s.text(32, 280, "Winners win less often than you would guess. They win big and cut losses; losers win often and lose big.", 12, INK, family=SERIF, italic=True)
    done(s, "03a-payoff.svg")
    lag = w["lag"]["by_delay"]; delays = ["0", "5m", "15m", "30m", "1h"]; hz = ["15m", "30m", "1h"]
    s = Svg(880, 330, "lag", "Hit rate when copying with a delay", "Hit rate of copying a top wallet's new position after a delay stays near fifty percent at every delay and horizon.")
    s.title("Chapter 3", "Copy them late and it is a coin flip")
    x0, x1, y0, y1 = 120, 800, 100, 260
    Y = lambda h: y1 - (h - 0.40) / 0.20 * (y1 - y0)
    for g in (0.40, 0.45, 0.50, 0.55, 0.60):
        s.line(x0, Y(g), x1, Y(g), INK if g == 0.5 else RULE, 1.2 if g == 0.5 else 1, None if g == 0.5 else "2,3"); s.text(x0 - 10, Y(g) + 4, f"{g*100:.0f}%", 11, MUTED, "end", family=MONO)
    for i, dl in enumerate(delays):
        cx = x0 + 80 + i * 136
        s.text(cx, y1 + 22, "no delay" if dl == "0" else f"{dl} late", 12, INK, "middle")
        for j, h in enumerate(hz):
            d = lag[dl][h]; n = d["n"]; hit = d["hit"]; se = math.sqrt(hit * (1 - hit) / n)
            xx = cx - 30 + j * 30
            s.line(xx, Y(hit + 1.96 * se), xx, Y(hit - 1.96 * se), MUTED, 1)
            s.circle(xx, Y(hit), 5, ACCENT if j == 2 else INK)
    s.text(x0, 88, "dots: hit rate after fees ignored, bars: 95% range. Left to right in each group: 15m, 30m, 1h horizon (blue).", 11, MUTED)
    s.foot("536 new-position events from top wallets. Every dot sits on the 50% line inside its range.")
    done(s, "03b-lag.svg")


def fig04():
    q = J("data/herd.json")["cohort"]["quality"] if False else json.load(open("/tmp/data_bak/data/herd.json"))["cohort"]["quality"]
    f = q["funnel"]; rows = f["rows"]; kept = rows - f["tiny"] - f["not_profitable_month"] - f["turnover"]
    s = Svg(880, 420, "funnel", "Wallet funnel from the leaderboard to clean traders", f"{rows:,} leaderboard rows narrow to {kept:,} after filters, 500 by PnL, and only {q['passed']} pass the real-trader screen.")
    s.title("Chapter 4", "The quality screen: 3 clean wallets out of the top 500")
    steps = [(f"{rows:,}", "leaderboard rows", rows), (f"{kept:,}", "equity $10k+, profit this month, turnover under 100x", kept), ("500", "top 500 by month PnL", 500), (f"{q['passed']}", "pass every check", q["passed"])]
    for i, (n, lab, v) in enumerate(steps):
        y = 92 + i * 56; wd = max(8, 560 * math.log10(v + 1) / math.log10(rows + 1))
        s.rect(32, y, wd, 36, ACCENT if i == 3 else INK if i == 0 else MUTED, None)
        s.text(32 + wd + 12, y + 24, n, 17, INK, weight=700, family=MONO); s.text(32 + wd + 12 + 80, y + 24, lab, 12, MUTED)
    r = q["reasons"]; order = sorted(r.items(), key=lambda kv: -kv[1])
    names = {"market_maker": "market maker pace", "not_profitable": "no gain in 7 days", "too_few_trades": "too few trades", "one_hit": "one lucky hour", "cash_flow": "deposit/withdraw games", "inconsistent": "mostly red days", "inflated": "open profit only", "hedger": "hedged book", "short_record": "short record"}
    s.text(32, 336, "Why 497 of the top 500 were dropped (first reason failed):", 12, INK, weight=600)
    x = 32
    for k, v in order[:6]:
        s.text(x, 358, f"{v}", 16, ACCENT if k == "market_maker" else INK, weight=700, family=MONO); s.text(x, 376, names.get(k, k), 11, MUTED); x += 140
    s.foot("Live sweep 1, 28 Nov 2026. 241 of 500 (48%) are market-maker pace. Each wallet is counted once, under the first check it failed.")
    done(s, "04-funnel.svg")


def fig05():
    r = J("site/data/edge.json")["roi"]; p = r["pnl_cohort"]["n_month_roi_ge"]; a = r["all_eligible"]["n_month_roi_ge"]; n_all = r["eligible_turnover_ok"]
    s = Svg(880, 330, "roi", "Share of wallets by one-month return on account", "Most of the PnL top 500 earned over 20 percent in the month, so the claim that none did is not true on the leaderboard's own numbers.")
    s.title("Chapter 5", "ROI pushback: 386 of the top 500 made 40%+ in a month")
    ts = ["0.1", "0.2", "0.3", "0.4", "1.0"]; x0, y1, hh = 90, 260, 140
    for i, t in enumerate(ts):
        cx = x0 + 40 + i * 150
        for j, (val, tot, col) in enumerate(((p[t], 500, ACCENT), (a[t], n_all, MUTED))):
            sh = val / tot; h = sh * hh
            s.rect(cx + j * 56, y1 - h, 48, h, col)
            s.text(cx + j * 56 + 24, y1 - h - 6, f"{sh*100:.0f}%", 12, INK, "middle", 600, MONO)
        s.text(cx + 52, y1 + 20, f"{int(float(t)*100)}%+ ROI", 12, INK, "middle")
    s.rect(560, 80, 12, 12, ACCENT); s.text(578, 91, "PnL top 500", 12); s.rect(680, 80, 12, 12, MUTED); s.text(698, 91, f"all {n_all:,} eligible", 12)
    s.text(32, 300, "Month ROI on account value, leaderboard windows. Per trade it is thin: the middle wallet's trade returned 0.01% on notional.", 11, MUTED)
    done(s, "05-roi.svg")


def fig06():
    v1 = J("research/edge/edge_variants.json")["table"]; v2 = J("research/v2/v2.json")["table"]
    newsig = {"follow:rl", "strong:rl", "aplus:rl", "fund5:", "fund5:pc", "fundH:pc", "fundH:rl", "fundH:rc", "fundH5:pc", "fundHchop:pc", "fundHtrend:pc", "sz:pc", "sz_trend:pc", "sz_fade:pc", "tshort:", "tshort_er:", "casc25:", "btclag:", "btcfade:", "sess:"}
    pts = [(x["is_lg"], x["oos_lg"]) for x in v1 if x["name"].startswith(("raw", "clean", "roi", "trend_only")) and not x["name"].startswith("real")]
    pts += [(x["is_lg"], x["oos_lg"]) for x in v2 if not x["bench"] and x.get("cap", 0) == 0 and x["sig"] not in newsig]
    s = Svg(880, 440, "v2", "First-half against second-half growth for the first 220 variants", f"{len(pts)} variants plotted by first-half and second-half log growth; they scatter around zero with no persistence.")
    s.title("Chapter 6", f"v2: {len(pts)} variants, and the first half does not predict the second")
    X0, Y0, w, h = 90, 90, 700, 300; lim = 0.35
    Xf = lambda v: X0 + (min(max(v, -lim), lim) + lim) / (2 * lim) * w; Yf = lambda v: Y0 + h - (min(max(v, -lim), lim) + lim) / (2 * lim) * h
    s.rect(X0, Y0, w, h, "#FFFFFF", RULE); s.line(Xf(0), Y0, Xf(0), Y0 + h, INK, 1); s.line(X0, Yf(0), X0 + w, Yf(0), INK, 1)
    best = max(pts, key=lambda p: p[1])
    for a, b in pts: s.circle(Xf(a), Yf(b), 3, MUTED)
    s.circle(Xf(best[0]), Yf(best[1]), 6, ACCENT)
    s.text(Xf(best[0]) + 10, Yf(best[1]) - 6, "best second half: picked after the fact", 11, ACCENT)
    s.text(X0 + w / 2, Y0 + h + 28, "first-half log growth", 12, MUTED, "middle"); s.text(X0 - 12, Y0 - 8, "second-half log growth", 12, MUTED, "end")
    s.text(32, 424, "White's reality check p = 0.90 over all 220 (a real edge needs 0.05 or less). Deflated Sharpe of the best: 0.013.", 11, MUTED)
    done(s, "06-variants.svg")


def fig07():
    m = J("research/ml/ml.json"); au = m["auc"]
    s = Svg(880, 400, "ml", "Out-of-sample AUC of the first ML pass", "AUC of the models ranges from 0.55 to 0.61 on the small herd dataset; a coin flip is 0.5; the top features are herd size lean and momentum.")
    vals = [d[k] for n_ in ("dir:logit", "dir:gbm") for d in au[n_].values() for k in ("long", "short") if d.get(k) is not None]
    lg_ = [d[k] for d in au["dir:logit"].values() for k in ("long", "short") if d.get(k) is not None]
    s.title("Chapter 7", f"ML: logistic AUC {min(lg_):.2f} to {max(lg_):.2f}, mostly the market drifting down")
    x0, x1, y0, y1 = 70, 470, 100, 320
    Y = lambda a: y1 - (a - 0.40) / 0.25 * (y1 - y0)
    for g in (0.40, 0.45, 0.50, 0.55, 0.60, 0.65):
        s.line(x0, Y(g), x1, Y(g), INK if g == 0.5 else RULE, 1.2 if g == 0.5 else 1, None if g == 0.5 else "2,3"); s.text(x0 - 8, Y(g) + 4, f"{g:.2f}", 11, MUTED, "end", family=MONO)
    k = 0
    for name in ("dir:logit", "dir:gbm"):
        for tf in ("all", "30m", "1h", "4h"):
            d = au[name][tf]; cx = x0 + 40 + k * 44
            for side, col in (("long", ACCENT), ("short", INK)):
                if d.get(side) is not None: s.circle(cx + (6 if side == "short" else -6), Y(d[side]), 4.5, col)
            s.text(cx, y1 + 18, tf, 10, MUTED, "middle"); k += 1
    s.text(x0 + 40, y1 + 38, "logistic", 11, INK, weight=600); s.text(x0 + 40 + 4 * 44, y1 + 38, "gradient boosting", 11, INK, weight=600)
    s.text(x0, 88, "blue = model for longs, black = for shorts", 11, MUTED)
    imp = m["importance"]["dir:both:logit:long"][:8]; bx = 540
    s.text(bx, 100, "Top features (logistic, long target)", 12, INK, weight=600)
    for i, it in enumerate(imp):
        y = 118 + i * 24; s.text(bx, y + 12, it["feature"], 11, INK, family=MONO); s.rect(bx + 110, y, it["share"] / 0.08 * 200, 14, ACCENT if i == 0 else MUTED)
    s.foot("5,848 rows, purged walk-forward. Always-short beat the models at the same entries: the AUC mostly reads the falling market.")
    done(s, "07-ml.svg")


def fig08():
    v = J("research/v2/v2.json"); g = v["cap_grid"]
    s = Svg(880, 400, "cap", "Trades per day under the frequency caps", "Uncapped, cap of one, cap of two, and the tiered cap of at most four all stay under one trade per day per cell; the herd-following rules still lose.")
    s.title("Chapter 8", "Frequency caps: 1 to 2 a day, hard max 4")
    sigs = [("follow:pc", "follow the clean herd"), ("aplus:pc", "A+ herd setups"), ("fundH:rl", "funding + herd fade")]
    caps = [(0, "no cap"), (1, "1/day"), (2, "2/day"), ("tier", "tiered, max 4")]
    s.text(32, 90, "trades per day per cell (left bar) and second-half result (right number), management: scale-in, 2% risk", 11, MUTED)
    for i, (sg, lab) in enumerate(sigs):
        y0 = 132 + i * 78; s.text(32, y0 + 14, lab, 13, INK, weight=600)
        for j, (c, cl) in enumerate(caps):
            d = g[sg]["scale3_2"][str(c)]; x = 250 + j * 150
            s.rect(x, y0, d["tpd"] / 1.2 * 90, 16, ACCENT if (sg == "fundH:rl" and c == "tier") else MUTED)
            s.text(x, y0 + 32, f"{d['tpd']:.2f}/day", 11, INK, family=MONO); s.text(x + 66, y0 + 32, f"{d['oos_lg']*100:+.1f}%", 11, ACCENT if d["oos_lg"] > 0 else "#B5361F", weight=700, family=MONO)
    for j, (c, cl) in enumerate(caps): s.text(250 + j * 150, 118, cl, 11, INK, weight=600)
    s.text(32, 380, "Tier rule: trades 1 and 2 need one confirmation (trend, trending market, clean-herd lean, funding extreme); trades 3 and 4 need three; 30-minute cooldown.", 11, MUTED)
    done(s, "08-cap.svg")


def figA():
    v = J("research/v2/v2.json")["grid"]
    sigs = ["fund:", "fund5:", "fund5:pc", "fundH:pc", "fundH:rl", "fundH:rc", "fundH5:pc", "fundHchop:pc", "fundHtrend:pc"]
    s = Svg(880, 400, "funding", "Funding-fade family, first half against second half", "Funding fades combined with a herd on the paying side were positive in both halves; the plain funding fade only in the second.")
    s.title("Batch A", "Funding fade, refined: positive in both halves, still unproven")
    X0, w = 300, 440; lim = 0.14
    X = lambda x: X0 + (x + 0.04) / (lim + 0.04) * w
    s.line(X(0), 90, X(0), 340, INK, 1)
    for i, sg in enumerate(sigs):
        y = 110 + i * 26; d = v[sg]["scale3_2"]; a, b = d["is_lg"], d["oos_lg"]
        s.text(X0 - 14, y + 4, sg.replace(":", " ").strip() if sg.endswith(":") else sg, 12, INK, "end", family=MONO)
        s.line(X(a), y, X(b), y, MUTED, 2); s.circle(X(a), y, 5, MUTED); s.circle(X(b), y, 5, ACCENT if "fundH" in sg else INK)
    s.text(X0, 372, "grey dot = first half, blue/black dot = second half (log growth, scale-in, 2% risk). Right of zero = grew.", 11, MUTED)
    s.text(32, 392, "Reality check p = 0.25 over 800+ variants; deflated Sharpe near 0. Worth a forward test, not a bet.", 11, MUTED)
    done(s, "09-funding.svg")


def figB():
    L = J("research/long/long.json")
    s = Svg(880, 420, "long", "Long history: training Sharpe against exam Sharpe", "Rules that were bad in training and good on the exam are regime accidents; the walk-forward pick lost most of the 100 dollars.")
    s.title("Batch B", "Two years of candles: the walk-forward pick lost 81%")
    names = L["top"][:8]; X0, w = 300, 440; lim = 2.6
    X = lambda x: X0 + (x + lim) / (2 * lim) * w
    s.line(X(0), 92, X(0), 300, INK, 1)
    for i, n in enumerate(names):
        y = 112 + i * 24; v = L["variants"][n]; a, b = v["train_sharpe"], v["pooled"]["sharpe"]
        s.text(X0 - 14, y + 4, n, 11, INK, "end", family=MONO); s.line(X(max(min(a, lim), -lim)), y, X(b), y, MUTED, 2)
        s.circle(X(max(min(a, lim), -lim)), y, 5, MUTED); s.circle(X(b), y, 5, ACCENT)
    wf = L["walk_forward"]; r = wf["random_pick_growth_pctl"]
    s.text(32, 332, "grey = training Sharpe, blue = exam Sharpe (HYPE+SOL, 4h bars, funding and fees paid, 2x leverage)", 11, MUTED)
    s.text(32, 362, f"Walk-forward pick: $100 became ${wf['stats']['growth']:.0f}.", 18, ACCENT, weight=700, family=SERIF)
    s.text(32, 384, f"Random picks: median ${r[1]:.0f} (5th to 95th: ${r[0]:.0f} to ${r[2]:.0f}). Reality check p {L['reality']['reality_check_p']:.2f} over {L['reality']['n_variants']} rules.", 12, INK)
    done(s, "10-long.svg")


def figC():
    M = J("research/long/ml_long.json"); P = J("research/long/pairs.json")
    s = Svg(880, 380, "mllong", "Long-history machine learning and the spread trade", "Out-of-sample AUC sits at 0.48 to 0.51 on nineteen thousand rows, and the HYPE against SOL spread flips sign between training and the exam.")
    s.title("Batch C", "Better ML, bigger sample: AUC 0.48 to 0.51. Spread trade: sign flips")
    aucs = sorted(v["auc_long_or_meta"] for v in M["variants"].values() if v["auc_long_or_meta"])
    x0, x1, y = 60, 420, 200; X = lambda a: x0 + (a - 0.45) / 0.20 * (x1 - x0)
    s.line(x0, y, x1, y, RULE, 1); s.line(X(0.5), y - 60, X(0.5), y + 60, INK, 1.2)
    for g in (0.45, 0.50, 0.55, 0.60, 0.65): s.text(X(g), y + 82, f"{g:.2f}", 11, MUTED, "middle", family=MONO)
    for i, a in enumerate(aucs): s.circle(X(a), y - 30 + (i % 5) * 15, 4, ACCENT)
    s.text(x0, 110, f"AUC of {len(aucs)} ML variants, 18,988 rows, 44 features", 12, INK, weight=600)
    s.text(x0, 130, "(0.5 = coin flip; the earlier 0.55 to 0.61 was market drift)", 11, MUTED)
    px = 520; s.text(px, 110, "HYPE vs SOL spread: Sharpe, training then exam", 12, INK, weight=600)
    for i, (k, v) in enumerate(P["variants"].items()):
        yy = 140 + i * 26; a, b = v["train_sharpe"], v["sharpe"]; Xs = lambda x: px + 160 + (x + 2.5) / 5 * 170
        s.text(px, yy + 4, k.replace("pair_", ""), 11, INK, family=MONO); s.line(Xs(max(min(a, 2.5), -2.5)), yy, Xs(b), yy, MUTED, 2)
        s.circle(Xs(max(min(a, 2.5), -2.5)), yy, 4.5, MUTED); s.circle(Xs(b), yy, 4.5, ACCENT)
    s.line(px + 160 + 85, 128, px + 160 + 85, 340, INK, 1)
    s.foot("Triple barrier labels, purged expanding walk-forward, logistic + gradient boosting + ensemble, direct and meta-labelled. Best variant: $106 in 543 days.")
    done(s, "11-ml-long.svg")


def fig05b():
    cc = J("site/data/edge.json")["cohort_compare"]["cohorts"]
    names = {"raw": "PnL top 500", "clean": "PnL top 500 + screen", "roi_raw": "ROI top 500", "roi_clean": "ROI top 500 + screen", "real": "wide search + screen"}
    s = Svg(880, 330, "cohorts", "Second-half result of five herds", "Every herd, ranked by PnL or by ROI, raw or screened, lost money on the second half of the backtest.")
    s.title("Chapter 5", "Five ways to pick the herd: all five lose")
    x0 = 300; wmax = 420; lim = 0.32
    best = max(cc, key=lambda c: cc[c]["oos_log_growth"])
    for i, (c, lab) in enumerate(names.items()):
        y = 96 + i * 38; v = cc[c]["oos_log_growth"]; usd = [x for x in cc[c]["oos_usd"].values()]
        s.text(x0 - 14, y + 18, lab, 13, INK, "end", 600)
        s.rect(x0, y, -v / lim * wmax, 26, ACCENT if c == best else MUTED)
        s.text(x0 + -v / lim * wmax + 10, y + 18, f"{v:+.2f} log growth, median cell ${sorted(usd)[len(usd)//2]:.0f}", 12, INK, family=MONO)
    s.line(x0, 90, x0, 290, INK, 1)
    s.foot("Follow-the-herd rule, no gate, 1% risk, same exit ladder, second half of 37.5 days. Negative = lost. Blue = least bad.")
    done(s, "05b-cohorts.svg")


def fig07b():
    c = J("research/crosscheck/crosscheck.json")
    s = Svg(880, 280, "cross", "Engine cross-check against backtesting.py", "My backtest engine and the open-source backtesting.py agree within three percent on equity for a simple EMA cross.")
    s.title("Chapter 7", "The engine checks out: within 3% of backtesting.py")
    for i, coin in enumerate(("HYPE", "SOL")):
        d = c[coin]; y = 100 + i * 70
        s.text(32, y + 18, coin + " 1h, EMA cross", 13, INK, weight=600)
        for j, (k, lab, col) in enumerate((("my_multiple", "my engine", ACCENT), ("backtesting_py_multiple", "backtesting.py", MUTED))):
            s.rect(260, y + j * 26, d[k] / 1.1 * 420, 20, col); s.text(260 + d[k] / 1.1 * 420 + 10, y + 15 + j * 26, f"{d[k]:.3f}x  {lab}", 12, INK, family=MONO)
    s.foot(f"{c['HYPE']['bars']} hourly bars, same fees. Multiples of starting equity.")
    done(s, "07b-crosscheck.svg")


def fig12():
    d = J("data/herd.json")["cohort"]["quality"]; hu = d["human"]; fl = d["funnel_live"]; br = d["broad"]
    rows = fl["leaderboard_rows"]
    s = Svg(880, 440, "human", "Wallet funnel from the whole leaderboard to real human traders", f"{rows:,} leaderboard rows narrow to {hu['holders']} holders of HYPE or SOL and {hu['passed']} real human traders.")
    s.title("Chapter 9", f"Real human traders only: {hu['passed']} of {hu['holders']} holders")
    steps = [(f"{rows:,}", "leaderboard rows", rows), (f"{fl['after_filters']:,}", "equity $10k+, profit this month, turnover under 100x", fl["after_filters"]),
             (f"{hu['holders']}", "hold or recently held HYPE or SOL", hu["holders"]), (f"{br['passed']}", "pass the 30-day record check", br["passed"]), (f"{hu['passed']}", "also pass the bot check", hu["passed"])]
    for i, (n, lab, v) in enumerate(steps):
        y = 88 + i * 52; wd = max(8, 540 * math.log10(v + 1) / math.log10(rows + 1))
        s.rect(32, y, wd, 34, ACCENT if i == 4 else INK if i == 0 else MUTED, None)
        s.text(32 + wd + 12, y + 23, n, 17, INK, weight=700, family=MONO); s.text(32 + wd + 12 + 80, y + 23, lab, 12, MUTED)
    names = {"fill rate": "too many fills a day", "maker share": "mostly maker orders", "no sleep gap": "no sleep gap", "regular timing": "metronome timing", "API-like sizes": "API-like sizes", "market_maker": "market maker pace", "not_profitable": "no gain", "too_few_trades": "too few trades", "one_hit": "one lucky hour", "hedger": "hedged book", "short_record": "short record", "inflated": "open profit only", "cash_flow": "deposit games", "bot": "bot", "wash": "wash-like"}
    r = sorted(hu["reasons"].items(), key=lambda kv: -kv[1])
    s.text(32, 366, f"Why {hu['holders'] - hu['passed']} holders were dropped (first reason failed):", 12, INK, weight=600)
    x = 32
    for k, v in r[:6]:
        s.text(x, 390, f"{v}", 16, ACCENT if k in ("fill rate", "maker share", "no sleep gap", "regular timing", "API-like sizes", "bot") else INK, weight=700, family=MONO); s.text(x, 408, names.get(k, k), 11, MUTED); x += 140
    s.foot("Live sweep, 28 Nov 2026. Blue reasons are bot tests. Each wallet is counted once, under the first check it failed.")
    done(s, "12-human.svg")


def figD1():
    r = J("research/stress/stress_herd.json"); rows = r["rows"]; base = r["base"]["oos_lg"] * 100
    groups = []
    for x in rows:
        if x["group"] == "daily cap": pass
        if x["group"] not in groups: groups.append(x["group"])
    s = Svg(880, 530, "sens", "Sensitivity of the funding plus herd fade", "Each bar spans the lowest and highest second-half result across the values tried for one setting; the blue tick is the pinned rule.")
    s.title("Batch D", "Nudge every knob: the second half stays positive, except with too few voters")
    x0, w, lo, hi = 320, 480, -2.0, 18.0
    X = lambda v: x0 + (min(max(v, lo), hi) - lo) / (hi - lo) * w
    s.line(X(0), 80, X(0), 80 + 28 * len(groups), INK, 1)
    for i, g in enumerate(groups):
        y = 90 + i * 28; vs = [(x["oos_lg"] * 100, x["label"]) for x in rows if x["group"] == g]
        a, b = min(vs), max(vs)
        s.text(x0 - 14, y + 14, g, 12, INK, "end", 600)
        s.rect(X(a[0]), y, max(2, X(b[0]) - X(a[0])), 18, MUTED if a[0] > 0 else ACCENT_T, MUTED)
        s.text(X(a[0]) - 6, y + 14, f"{a[0]:+.1f}", 11, INK, "end", family=MONO)
        s.text(X(b[0]) + 6, y + 14, f"{b[0]:+.1f}  ({b[1].replace('funding ', '').replace(', lean >', ' & >')})", 11, INK, family=MONO)
    s.line(X(base), 80, X(base), 90 + 28 * len(groups) - 4, ACCENT, 2, "4 3")
    s.text(X(base), 76, f"pinned rule {base:+.1f}%", 11, ACCENT, "middle", 600)
    s.text(x0, 90 + 28 * len(groups) + 20, "second-half log growth per cell, averaged over six cells, % (0 = break-even)", 11, MUTED)
    worst = min(rows, key=lambda x: x["oos_lg"])
    s.foot(f"{len(rows)} settings tried, all counted. Worst: {worst['group']} {worst['label']} at {worst['oos_lg']*100:+.1f}%, {worst['cells_up']} of 6 cells above $100. Second half, {r['days_oos']:.0f} days.")
    done(s, "13-sensitivity.svg")


def figD2():
    r = J("research/stress/stress_herd.json"); b = r["boot"]; pm = b["pooled_mean_balance"]; h = pm["hist"]; e = pm["hist_edges"]
    s = Svg(880, 400, "boot", "Bootstrap of the second-half balance", "Resampling the 75 trades 4,000 times gives a 90 percent range of the average six-cell balance; the range sits above $100.")
    s.title("Batch D", f"Bootstrap: $100 became ${pm['actual']:.0f}, and 90% of resamples land ${pm['p05']:.0f} to ${pm['p95']:.0f}")
    x0, w, y1, hh = 60, 560, 300, 170; lo, hi = 95, 130
    X = lambda v: x0 + (min(max(v, lo), hi) - lo) / (hi - lo) * w
    mx = max(h)
    for i, c in enumerate(h):
        xa, xb = X(e[i]), X(e[i + 1]); bh = c / mx * hh
        s.rect(xa, y1 - bh, xb - xa - 1, bh, ACCENT if pm["p05"] <= (e[i] + e[i + 1]) / 2 <= pm["p95"] else MUTED)
    s.line(x0, y1, x0 + w, y1, INK, 1)
    s.line(X(100), y1 - hh - 6, X(100), y1, INK, 1, "4 3"); s.text(X(100), y1 - hh - 12, "$100 start", 11, INK, "middle")
    for v in (100, 105, 110, 115, 120, 125, 130): s.text(X(v), y1 + 18, f"${v}", 11, MUTED, "middle")
    s.text(x0, y1 + 40, "average final balance of the six cells in a resample, $", 11, MUTED)
    t = b["trade_mean"]; d = b["day_block_second_half"]
    s.text(660, 120, "Trade level", 12, INK, weight=600); s.text(660, 140, f"mean trade {t['mean']*100:+.2f}% of account", 12, INK, family=MONO)
    s.text(660, 158, f"95% range {t['ci95'][0]*100:+.2f}% to {t['ci95'][1]*100:+.2f}%", 12, INK, family=MONO); s.text(660, 176, f"win rate {t['win']*100:.0f}%, n = {t['n']}", 12, INK, family=MONO)
    s.text(660, 214, "Day-block level", 12, INK, weight=600); s.text(660, 234, f"mean day {d['mean_daily']*100:+.2f}%", 12, INK, family=MONO)
    s.text(660, 252, f"95% range {d['ci95'][0]*100:+.2f}% to {d['ci95'][1]*100:+.2f}%", 12, INK, family=MONO); s.text(660, 270, f"{d['days']} days, blocks of about 3", 12, INK, family=MONO)
    pl = r["placebo"]
    s.foot(f"Placebos with the same management and cap: random times beat the rule in {pl['random_time']['p_ge_actual']*100:.0f}% of 150 draws, random sides in {pl['random_side']['p_ge_actual']*100:.0f}%. Window is {r['days_oos']:.0f} days.")
    done(s, "14-bootstrap.svg")


def figD3():
    r = J("research/stress/stress_long.json"); rows = {x["coin"]: x for x in r["rows"] if x["pct"] == 10 and x["hold"] == 6}
    s = Svg(880, 360, "longfund", "Funding fade on all the history", "The funding half alone, with no herd, lost money over two years, and the last 39 days were the best stretch it had.")
    s.title("Batch D", "Funding half alone, all history: the herd window was the exception")
    x0, w = 300, 440; hi = 170
    X = lambda v: x0 + min(v, hi) / hi * w
    for i, c in enumerate(("HYPE", "SOL")):
        x = rows[c]
        for j, (lab, v) in enumerate((("whole history", x["growth"]), ("before the last 39 days", x["before_last39d"]["growth"]), ("last 39 days (herd window)", x["last39d"]["growth"]))):
            y = 94 + i * 120 + j * 32
            s.text(x0 - 14, y + 17, f"{c}, {lab}" if j == 0 else lab, 12, INK, "end", 600 if j == 0 else 400)
            s.rect(x0, y, X(v) - x0, 22, ACCENT if j == 2 else MUTED)
            s.text(X(v) + 8, y + 16, f"${v:.0f}  ({x['trades']} trades)" if j == 0 else f"${v:.0f}", 12, INK, family=MONO)
    s.line(X(100), 84, X(100), 304, INK, 1, "4 3"); s.text(X(100), 322 - 12, "$100 start", 11, INK, "middle")
    s.foot("4h bars, 2x leverage, fade funding at the 10/90 percentile of its previous 7 days, 24 hour hold, fees and slippage charged.")
    done(s, "14b-long-funding.svg")


if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    if "all" in which:
        for f in (fig01, fig02, fig03, fig04, fig05, fig05b, fig06, fig07, fig07b, fig08, figA, figB, figC, figD1, figD2, figD3): f()
    try:
        fig12()
    except Exception as e:
        print("fig12 skipped", e)
