"""python -m research.label_stability_replay -> data/label_stability_replay.json
Replay: raw threshold labels vs hysteresis + confirmation on the stored hourly v1 inputs. Paper / untested, not advice."""
import pickle, sys, json, datetime as dt
import numpy as np
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
import research.meter as M
import research.wf_run as W
D = M.backtest_inputs()   # stored hourly v1 inputs (read-only, no API)
day0 = int(dt.datetime.combine(W.DAY0, dt.time(), dt.timezone.utc).timestamp() * 1000); nd = (W.DAY1 - W.DAY0).days + 1
for c in M.COINS:
    m = (D[c]["t"][D[c]["dec"]] + M.M15 >= day0) & (D[c]["t"][D[c]["dec"]] + M.M15 < day0 + nd * 86400000)
    D[c]["dec"] = D[c]["dec"][m]; D[c]["X"] = {k: v[m] for k, v in D[c]["X"].items()}; D[c]["hi"] = D[c]["hi"][m]; D[c]["atr1h"] = D[c]["atr1h"][m]

ENTER, EXIT, CONFIRM = 30.0, 15.0, 2   # frozen before looking at results

def raw_labels(s): return np.array([0 if abs(x) < 30 else (1 if x > 0 else -1) for x in s])

def sticky_labels_old(s, enter=ENTER, exit_=EXIT, confirm=CONFIRM):
    """Schmitt trigger: enter a side after `confirm` consecutive reads beyond +-enter; leave only when the score is back inside +-exit_ or crosses to the other side's enter zone."""
    cur = 0; run = 0; pend = 0; out = []
    for x in s:
        want = 1 if x >= enter else -1 if x <= -enter else 0
        if cur == 0:
            if want != 0 and want == pend: run += 1
            elif want != 0: pend = want; run = 1
            else: pend = 0; run = 0
            if want != 0 and run >= confirm: cur = want; pend = 0; run = 0
        else:
            if (cur == 1 and x < exit_) or (cur == -1 and x > -exit_): cur = 0; pend = 0; run = 0
            elif want == -cur:
                pass
        out.append(cur)
    return np.array(out)

import research.label_stability as LS
def sticky_labels(s, t_ms):
    m = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}
    return np.array([m[x] for x in LS.replay(s, t_ms)])

def trades_from(c, lab, d):
    """First hour of each BUY/SELL episode -> one trade with the frozen plan (3 ATR stop, 2R/4R, 48h time stop), same sim and cooldown as the backtest."""
    t, h, l, cc, ft, fr, dec, a1 = d["t"], d["h"], d["l"], d["c"], d["ft"], d["fr"], d["dec"], d["atr1h"]
    tr = []; free_at = -1; prev = 0
    for n, x in enumerate(lab):
        i = dec[n]
        if x != 0 and x != prev and i > free_at and not np.isnan(a1[n]):
            r = M.sim(c, int(x), cc[i], M.stop_frac(c, a1[n], cc[i]), t, h, l, cc, i, ft, fr)
            if r["complete"]:
                r.update({"n": n, "d": int(x), "t": int(t[i] + M.M15), "coin": c}); tr.append(r); free_at = r["exit_k"] + M.COOLDOWN_BARS
        prev = x
    return tr

def dir_hit(c, lab, d, hrs=24):
    cc = d["c"][d["dec"]]; fwd = np.full(len(cc), np.nan); fwd[:-hrs] = cc[hrs:] / cc[:-hrs] - 1
    m = (lab != 0) & ~np.isnan(fwd) & (fwd != 0)
    return int(m.sum()), float(np.mean(np.sign(fwd[m]) == lab[m])) if m.sum() else None

def flips(lab): return int(np.sum(lab[1:] != lab[:-1]))
def flipflops(lab, hrs=6):
    """label leaves a side and returns to the SAME side within `hrs` hours: a flip-flop that produced alert noise"""
    n = 0; i = 0; L = list(lab)
    last = {}
    for k in range(1, len(L)):
        if L[k] != L[k-1]:
            if L[k] != 0 and last.get(L[k], -999) >= 0 and k - last[L[k]] <= hrs: n += 1
            if L[k-1] != 0: last[L[k-1]] = k
    return n
def episodes(lab):
    return int(sum(1 for k in range(len(lab)) if lab[k] != 0 and (k == 0 or lab[k-1] != lab[k])))
def med_len(lab):
    runs = []; k = 0
    while k < len(lab):
        if lab[k] != 0:
            j = k
            while j < len(lab) and lab[j] == lab[k]: j += 1
            runs.append(j - k); k = j
        else: k += 1
    return float(np.median(runs)) if runs else 0

res = {}
for c in M.COINS:
    s, _ = M.scores_from(D[c]["X"], D[c]["hi"])
    a = raw_labels(s); tms = D[c]['t'][D[c]['dec']] + M.M15; b = sticky_labels(s, tms); b_old = sticky_labels_old(s); assert (b == b_old).all()
    row = {}
    for name, lab in (("before", a), ("after", b)):
        tr = trades_from(c, lab, D[c]); R = np.array([x["R"] for x in tr])
        n, hit = dir_hit(c, lab, D[c])
        row[name] = {"label_changes": flips(lab), "flipflops_6h": flipflops(lab), "episodes": episodes(lab), "median_episode_hours": med_len(lab),
                     "hours_in_signal": int((lab != 0).sum()), "hours": len(lab),
                     "trades": len(tr), "trade_hit_rate": round(float(np.mean(R > 0)), 3) if len(R) else None, "avg_R": round(float(R.mean()), 3) if len(R) else None, "total_R": round(float(R.sum()), 2) if len(R) else 0,
                     "dir24_n": n, "dir24_hit": round(hit, 3) if hit is not None else None}
    row["scores"] = s.tolist(); row["labels_before"] = a.tolist(); row["labels_after"] = b.tolist()
    res[c] = row
pickle.dump(res, open('/tmp/herd_replay.pkl', 'wb'))
out = {c: {k: v for k, v in r.items() if k in ('before', 'after')} for c, r in res.items()}
out_f = __import__('pathlib').Path(__file__).resolve().parents[1] / "data/label_stability_replay.json"
out_f.write_text(json.dumps({"label": "paper / untested, not advice", "rule": {"enter": ENTER, "exit": EXIT, "confirm_minutes": 60}, "period": [W.DAY0.isoformat(), W.DAY1.isoformat()], "coins": out}, indent=1))
print(json.dumps(out, indent=1))
