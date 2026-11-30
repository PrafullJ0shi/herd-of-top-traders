import numpy as np
from research import meter as M


def test_inputs_are_bounded_and_signed():
    assert M.count_input(0.9, 10) > 0 and M.count_input(0.1, 10) < 0 and M.count_input(0.9, 2) is None
    assert M.size_input(10_000, 10_000) is None and M.size_input(0, 100_000) == -1.0
    fr = np.r_[np.zeros(168), 1.0]; assert M.funding_input(fr, 168) == -1.0   # highest funding of the week -> points short
    assert M.oi_input(105, 100, 0.02) == 1.0 and M.oi_input(95, 100, 0.02) == -1.0
    assert M.liq_input(90_000, 0) is None and M.liq_input(200_000, 0) == 1.0


def test_combine_and_labels():
    s, cb = M.combine({"a": 1.0, "b": 0.2, "c": None}, False); assert abs(s - 60) < 1e-9 and set(cb) == {"a", "b"}
    s2, _ = M.combine({"a": 1.0, "b": 0.2}, True); assert abs(s2 - 45) < 1e-9
    assert M.label(30) == "BUY" and M.label(-30) == "SELL" and M.label(29.9) == "NEUTRAL"


def test_sim_stop_and_targets():
    n = 50; t = np.arange(n) * M.M15; c = np.full(n, 100.0); h = c + 0.1; l = c - 0.1
    ft = np.array([0], np.int64); fr = np.array([0.0])
    h2 = h.copy(); h2[5] = 120   # a long reaches TP2 at bar 5 (stop 2%: TP1 104, TP2 108)
    r = M.sim("SOL", 1, 100.0, 0.02, t, h2, l, c, 0, ft, fr, hold=40); assert r["exit"] == "tp2" and 2.5 < r["R"] < 3.0
    l2 = l.copy(); l2[3] = 90
    r = M.sim("SOL", 1, 100.0, 0.02, t, h, l2, c, 0, ft, fr, hold=40); assert r["exit"] == "stop" and -1.2 < r["R"] < -1.0
    assert M.stop_frac("HYPE", 10, 100) == 0.6 * (0.1 - 0.05)
