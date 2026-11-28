"""Analysis on the decision-bar panels: breakeven, predictive tests, state->action table, Bayes, Kelly."""
from __future__ import annotations
import math
import numpy as np
import stats as S
import panel as PN
import lab as LB
E = LB.E
FEE, SLIP, MAKER, LEV = E.TAKER_FEE, E.SLIP, 0.00015, E.LEVERAGE
MIN_CELL_IS = 20     # a state needs this many in-sample bars before we even consider an action
MIN_CELL_OOS = 15
BH_Q = 0.10
KELLY_FRACTION = 0.25
RISK_CAP = 0.02


def cost_of(coin, maker=False):
    return 2 * MAKER if maker else 2 * (FEE + SLIP[coin])


def nets(rows, d, maker=False):
    return np.array([d * x["fwd"] - cost_of(x["coin"], maker) for x in rows])


def desc(rows, d, maker=False):
    if not rows:
        return None
    net = nets(rows, d, maker)
    gross = np.array([d * x["fwd"] for x in rows])
    k = int((net > 0).sum()); n = len(net)
    lo, hi = S.wilson(k, n)
    return {"n": n, "gross": float(gross.mean()), "net": float(net.mean()), "hit": k / n, "hit_ci": [lo, hi],
            "ev_equity10x": float(net.mean() * LEV), "ev_usd100": float(100 * LEV * net.mean()),
            "t": S.tstat(net), "q05": float(np.percentile(net, 5)), "q50": float(np.percentile(net, 50)),
            "q95": float(np.percentile(net, 95)), "avg_win": float(net[net > 0].mean()) if k else None,
            "avg_loss": float(-net[net <= 0].mean()) if k < n else None}


def breakeven(rows):
    out = {}
    for coin in ("HYPE", "SOL"):
        r = np.array([x["fwd"] for x in rows if x["coin"] == coin])
        if not len(r):
            continue
        W = float(np.abs(r[r != 0]).mean()); c = cost_of(coin)
        out[coin] = {"n": int(len(r)), "avg_move": W, "cost_rt": c, "cost_equity10x": c * LEV,
                     "breakeven_hit": 0.5 + c / (2 * W), "move_over_cost": W / c, "up_rate": float((r > 0).mean())}
    return out


def kelly(p, avg_win, avg_loss):
    """Full Kelly fraction of equity to risk on a bet that wins avg_win or loses avg_loss (same units)."""
    if avg_win is None or avg_loss is None or avg_loss <= 0:
        return None
    b = avg_win / avg_loss
    return p - (1 - p) / b


def bayes(net):
    """Beta posterior on the hit rate and a Bayesian-bootstrap posterior on the mean net return."""
    net = np.asarray(net)
    n = len(net)
    if n < 5:
        return None
    k = int((net > 0).sum())
    rng = np.random.default_rng(1)
    a, b = 1 + k, 1 + n - k
    w = rng.dirichlet(np.ones(n), size=4000)
    means = w @ net
    pm = a / (a + b)
    draws = rng.beta(a, b, size=4000)
    return {"post_hit_mean": pm, "post_hit_ci": [float(np.percentile(draws, 5)), float(np.percentile(draws, 95))],
            "p_ev_gt0": float((means > 0).mean()), "ev_ci90": [float(np.percentile(means, 5)), float(np.percentile(means, 95))]}


def size_plan(post_p, avg_win, avg_loss, p_edge):
    """Kelly from the posterior hit rate; fractional, capped; 'no bet' when Kelly <= 0 or the edge is not credible."""
    f = kelly(post_p, avg_win, avg_loss)
    if f is None or f <= 0:
        return {"kelly_full": f, "risk_pct": 0.0, "decision": "NO BET"}
    risk = min(RISK_CAP, KELLY_FRACTION * f)
    return {"kelly_full": f, "risk_pct": risk, "risk_usd100": 100 * risk,
            "decision": "BET" if p_edge >= 0.90 else "NO BET"}


STATE_DIR = {"FLIP_LONG": 1, "LONG_RISING": 1, "LONG_STEADY": 1, "LONG_FADING": 1,
             "FLIP_SHORT": -1, "SHORT_RISING": -1, "SHORT_STEADY": -1, "SHORT_FADING": -1, "SPLIT": 0}


def state_cell(rows_is, rows_oos, sdir):
    """Choose the action on the in-sample half only, then judge it on the out-of-sample half."""
    cell = {"n_is": len(rows_is), "n_oos": len(rows_oos), "chosen": "NONE"}
    if sdir == 0:
        cell["why"] = "split herd: no direction to follow or fade"
        cell["all"] = None
        return cell
    f_is, x_is = desc(rows_is, sdir), desc(rows_is, -sdir)
    f_oo, x_oo = desc(rows_oos, sdir), desc(rows_oos, -sdir)
    cell.update(follow_is=f_is, fade_is=x_is, follow_oos=f_oo, fade_oos=x_oo)
    if len(rows_oos) >= 10:
        for nm, dd, ds in (("follow", sdir, f_oo), ("fade", -sdir, x_oo)):
            by = bayes(nets(rows_oos, dd))
            cell["bayes_" + nm] = by
            if by and ds:
                cell["size_" + nm] = size_plan(by["post_hit_mean"], ds["avg_win"], ds["avg_loss"], by["p_ev_gt0"])
    if len(rows_is) < MIN_CELL_IS:
        cell["why"] = "too few in-sample cases"
        return cell
    best = max(("follow", f_is["net"]), ("fade", x_is["net"]), key=lambda z: z[1]) if f_is and x_is else None
    if best is None or best[1] <= 0:
        cell["why"] = "no direction beat the costs in-sample"
        return cell
    cell["chosen"] = best[0]
    d = sdir if best[0] == "follow" else -sdir
    cell["dir"] = d
    oo = desc(rows_oos, d)
    cell["oos"] = oo
    if oo and len(rows_oos) >= MIN_CELL_OOS:
        cell["p"] = S.boot_p_mean_gt0(nets(rows_oos, d))
        cell["bayes"] = bayes(nets(rows_oos, d))
        if cell["bayes"]:
            cell["size"] = size_plan(cell["bayes"]["post_hit_mean"], oo["avg_win"], oo["avg_loss"], cell["bayes"]["p_ev_gt0"])
    else:
        cell["why"] = "too few out-of-sample cases"
    return cell


def group_rows(rows, key):
    g = {}
    for r in rows:
        g.setdefault(key(r), []).append(r)
    return g


def state_tables(panel_by_coin):
    """panel_by_coin: {coin: rows}. Returns tables for base, regime-crossed and funding-crossed states, plus BOTH."""
    sets = dict(panel_by_coin)
    sets["BOTH"] = [r for rows in panel_by_coin.values() for r in rows]
    tables = {"base": {}, "regime": {}, "funding": {}}
    keyfn = {"base": lambda r: (r["state"],), "regime": lambda r: (r["state"], r["regime"]),
             "funding": lambda r: (r["state"], r["fsign"])}
    for kind, kf in keyfn.items():
        for coin, rows in sets.items():
            isr, oor = [r for r in rows if not r["oos"]], [r for r in rows if r["oos"]]
            gi, go = group_rows(isr, kf), group_rows(oor, kf)
            keys = sorted(set(gi) | set(go), key=lambda k: (PN.STATE_ORDER.index(k[0]), k[1:]))
            tab = {}
            for k in keys:
                c = state_cell(gi.get(k, []), go.get(k, []), STATE_DIR[k[0]])
                allr = gi.get(k, []) + go.get(k, [])
                c["all_n"] = len(allr)
                c["all_up_rate"] = float(np.mean([x["fwd"] > 0 for x in allr])) if allr else None
                c["all_mean_fwd"] = float(np.mean([x["fwd"] for x in allr])) if allr else None
                c["all_q"] = [float(np.percentile([x["fwd"] for x in allr], q)) for q in (5, 25, 50, 75, 95)] if allr else None
                tab["|".join(k)] = c
            tables[kind][coin] = tab
    return tables


def apply_bh(all_tables_by_tf):
    """Collect every chosen action's OOS p-value across all tables/tfs/coins, apply BH and Bonferroni."""
    refs = []
    for tf, tabs in all_tables_by_tf.items():
        for kind, by_coin in tabs.items():
            for coin, tab in by_coin.items():
                for key, c in tab.items():
                    if c.get("p") is not None:
                        refs.append((tf, kind, coin, key, c))
    if not refs:
        return {"m_tests": 0}
    ps = [c["p"] for *_, c in refs]
    rej, adj = S.bh(ps, BH_Q)
    m_all = sum(1 for tf, tabs in all_tables_by_tf.items() for kind, bc in tabs.items() for coin, tab in bc.items()
                for c in tab.values() if c.get("chosen") != "NONE" or c.get("n_is", 0) >= MIN_CELL_IS)
    for (tf, kind, coin, key, c), r, a in zip(refs, rej, adj):
        c["p_bh"] = a
        c["bh_sig"] = r
        c["p_bonf"] = min(1.0, c["p"] * len(ps))
        net_pos = c["oos"]["net"] > 0
        c["action"] = ("FOLLOW" if c["chosen"] == "follow" else "FADE") if (r and net_pos) else "DO NOTHING"
    for tf, tabs in all_tables_by_tf.items():
        for kind, bc in tabs.items():
            for coin, tab in bc.items():
                for key, c in tab.items():
                    c.setdefault("action", "DO NOTHING")
    return {"m_tests": len(ps), "m_cells": m_all, "bh_q": BH_Q, "n_significant": int(sum(rej)),
            "n_bonferroni": int(sum(1 for *_, c in refs if c["p_bonf"] <= 0.05 and c["oos"]["net"] > 0))}


FEATURES = {"lean": lambda r: r["p"] - 0.5, "count_lean": lambda r: r["pc"] - 0.5, "size_lean": lambda r: r["size"],
            "lean_change": lambda r: r["dp"], "funding": lambda r: r["fund"], "trend_ema": lambda r: r["trend"],
            "er": lambda r: r["er"]}


def feature_tests(panel_by_coin):
    """IC (Spearman) of each feature against the next bar's return, hit rate of the lean's sign, permutation p."""
    res = []
    for coin, rows in panel_by_coin.items():
        if len(rows) < 100:
            continue
        y = np.array([r["fwd"] for r in rows])
        for fname, fn in FEATURES.items():
            x = np.array([fn(r) for r in rows], float)
            ic, n = S.spearman(x, y)
            p = S.spearman_perm_p(x, y) if ic is not None else None
            ent = {"coin": coin, "feature": fname, "n": n, "ic": ic, "p": p}
            if fname in ("lean", "count_lean", "size_lean", "lean_change", "trend_ema"):
                ok = (x != 0) & ~np.isnan(x)
                hit = int(((np.sign(x[ok]) == np.sign(y[ok])) & (y[ok] != 0)).sum())
                nn = int((ok & (y != 0)).sum())
                ent.update(hit=hit / nn if nn else None, n_hit=nn, p_hit=S.binom_p_two_sided(hit, nn) if nn else None,
                           hit_ci=list(S.wilson(hit, nn)) if nn else None)
            res.append(ent)
    return res


def logit_test(panel_by_coin):
    out = []
    for coin, rows in panel_by_coin.items():
        isr = [r for r in rows if not r["oos"]]; oor = [r for r in rows if r["oos"]]
        if len(isr) < 100 or len(oor) < 50:
            continue
        cols = ["p", "pc", "size", "dp", "fund", "er", "trend"]
        def mat(rs):
            X = np.array([[r[c] if r[c] == r[c] else 0.0 for c in cols] for r in rs], float)
            return X
        Xi, Xo = mat(isr), mat(oor)
        yi = np.array([r["fwd"] > 0 for r in isr], float); yo = np.array([r["fwd"] > 0 for r in oor], float)
        b, mu, sd = S.logistic_fit(Xi, yi)
        po = np.clip(S.logistic_predict(b, mu, sd, Xo), 1e-6, 1 - 1e-6)
        base = yi.mean()
        ll = float(-(yo * np.log(po) + (1 - yo) * np.log(1 - po)).mean())
        ll0 = float(-(yo * math.log(base) + (1 - yo) * math.log(1 - base)).mean())
        out.append({"coin": coin, "n_is": len(isr), "n_oos": len(oor), "acc": float(((po > 0.5) == (yo > 0.5)).mean()),
                    "base_acc": float(max(yo.mean(), 1 - yo.mean())), "auc": S.auc2(yo, po), "logloss": ll,
                    "logloss_base": ll0, "coef": {c: float(v) for c, v in zip(cols, b[1:])}})
    return out


def regime_edge(panel_by_coin):
    """Herd follow vs EMA trend vs fade, split by regime, out-of-sample half, net of costs."""
    out = {}
    for coin, rows in panel_by_coin.items():
        for regime in ("TREND", "CHOP"):
            rs = [r for r in rows if r["regime"] == regime and r["oos"]]
            strong = [r for r in rs if STATE_DIR[r["state"]] != 0]
            ent = {"n": len(rs)}
            if strong:
                ent["follow_herd"] = desc([dict(r) for r in strong], 1) if False else None
                net_f = np.array([STATE_DIR[r["state"]] * r["fwd"] - cost_of(r["coin"]) for r in strong])
                ent["follow_herd"] = {"n": len(net_f), "net": float(net_f.mean()), "hit": float((net_f > 0).mean())}
                ent["fade_herd"] = {"n": len(net_f), "net": float((-net_f - 2 * np.array([cost_of(r['coin']) for r in strong])).mean())}
            if rs:
                net_t = np.array([r["trend"] * r["fwd"] - cost_of(r["coin"]) for r in rs])
                ent["ema_trend"] = {"n": len(net_t), "net": float(net_t.mean()), "hit": float((net_t > 0).mean())}
            out[f"{coin}|{regime}"] = ent
    return out
