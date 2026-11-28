import numpy as np
from app import calls as C

M15 = 15 * 60_000
T0 = 1_800_000_000_000 // M15 * M15


def candles(path, t0=T0, spread=0.002):
    out = []
    for i, c in enumerate(path):
        o = path[i - 1] if i else c
        out.append({"t": t0 + i * M15, "o": o, "h": max(o, c) * (1 + spread), "l": min(o, c) * (1 - spread), "c": c})
    return out


def funding(n, last, t_end):
    base = [{"time": t_end - (n - i) * 3_600_000, "fundingRate": 0.00001 * (1 + (i % 7) / 7)} for i in range(n)]
    base[-1]["fundingRate"] = last
    return base


def herd(p, nv=8):
    return {"assets": {"HYPE": {"windows_real": {"now": {"p_long": p, "n_voters": nv}}}}}


def flat_then(n_flat, price=100.0):
    return [price + 0.05 * np.sin(i / 3) for i in range(n_flat)]


def test_no_call_when_funding_not_extreme():
    now = T0 + 400 * M15
    cs = candles(flat_then(400)); f = funding(200, 0.000005, now)
    call, why = C.decide("HYPE", herd(0.8), f, cs, now)
    assert call is None and "not at an extreme" in why


def test_no_call_when_herd_on_other_side():
    now = T0 + 400 * M15
    cs = candles(flat_then(400)); f = funding(200, 0.001, now)         # longs pay hard
    call, why = C.decide("HYPE", herd(0.2), f, cs, now)
    assert call is None and "other side" in why


def test_call_fades_crowded_longs_and_has_all_fields():
    now = T0 + 400 * M15
    cs = candles(flat_then(400)); f = funding(200, 0.001, now)
    call, why = C.decide("HYPE", herd(0.8), f, cs, now)
    assert call and call["side"] == "SHORT"
    assert call["sl"] > call["entry"] > call["tp1"] > call["tp2"]
    assert abs(call["rr"] - 3.0) < 1e-9 and abs(call["risk_usd"] - 2.0) < 0.5
    for k in ("entry_zone", "split", "leverage", "validity", "invalidation", "expires_ms", "why"):
        assert k in call


def test_grade_tp2_stop_and_nofill():
    now = T0 + 400 * M15
    cs = candles(flat_then(400)); f = funding(200, 0.001, now)
    call, _ = C.decide("HYPE", herd(0.8), f, cs, now)
    ref = call["entry"]
    def path(moves):
        p = [ref] * 4 + moves
        return candles(p, t0=((call["created_ms"] + M15 - 1) // M15) * M15 - 4 * M15 + 4 * M15 - 4 * M15)
    # short: price pops to the entry (fill), then falls through TP2
    up = [ref * 1.0005] * 2
    down = list(np.linspace(ref, call["tp2"] * 0.995, 12))
    g = C.grade(call, candles([ref * 1.001] * 2 + down + [call["tp2"]] * 100, t0=((call["created_ms"] + M15 - 1) // M15) * M15), f, call["created_ms"] + 30 * 3_600_000)
    assert g["final"] and g["status"] in ("tp2", "expired_after_tp1", "tp1_then_breakeven") and g["ret"] > 0
    # short: price runs straight up through the stop
    g = C.grade(call, candles([ref * 1.001] * 2 + list(np.linspace(ref, call["sl"] * 1.02, 12)) + [call["sl"] * 1.02] * 100, t0=((call["created_ms"] + M15 - 1) // M15) * M15), f, call["created_ms"] + 30 * 3_600_000)
    assert g["final"] and g["status"] == "sl" and g["ret"] < 0
    # never gets back to the entry: void
    g = C.grade(call, candles([ref * 0.99] * 120, t0=((call["created_ms"] + M15 - 1) // M15) * M15), f, call["created_ms"] + 30 * 3_600_000)
    assert g["final"] and g["status"] == "no_fill" and g["roi_usd"] == 0.0


def test_stats_win_rate_roi_and_drawdown():
    calls = [{"id": "a", "created_ms": 1}, {"id": "b", "created_ms": 2}, {"id": "c", "created_ms": 3}]
    g = {"a": {"final": True, "status": "tp2", "ret": 0.05, "roi_usd": 5.0, "t_out": 10}, "b": {"final": True, "status": "sl", "ret": -0.02, "roi_usd": -2.0, "t_out": 20},
         "c": {"final": True, "status": "no_fill", "ret": 0.0, "roi_usd": 0.0}}
    s = C.stats(calls, g)
    assert s["traded"] == 2 and s["no_fill"] == 1 and s["win_rate"] == 0.5
    assert abs(s["final_balance"] - 100 * 1.05 * 0.98) < 1e-9 and s["max_drawdown_pct"] > 1.9
