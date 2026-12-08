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


def test_v2_inputs_bounded_and_signed():
    from research import meter_v2 as V
    assert V.ofi_input(0, 0) is None and V.ofi_input(100, 0) == 1.0 and abs(V.ofi_input(55, 45) - 0.4) < 1e-9
    assert V.flush_input(60_000, 0, 50_000, 1e9) == 1.0 and V.flush_input(0, 60_000, 1e9, 50_000) == -1.0 and V.flush_input(40_000, 0, 10_000, 1e9) is None
    assert V.tf_input(0.02, 0.01) == 1.0 and V.tf_input(None, 0.01) is None and abs(V.tf_input(-0.005, 0.01) + 0.25) < 1e-9
    fr = np.r_[np.random.default_rng(1).normal(0, 1e-6, 744), np.full(24, 1e-3)]; assert V.funding_z_input(fr, len(fr) - 1) == -1.0 and V.funding_z_input(fr, 700) is None
    v, S, L = V.magnet_input(100, [{"px": 97, "ntl": 1e6}], [{"px": 103, "ntl": 3e6}]); assert v == 0.5 and S == 3e6 and L == 1e6
    assert V.magnet_input(100, [{"px": 80, "ntl": 1e7}], [])[0] is None


def test_v2_weights_and_combine():
    from research import meter_v2 as V
    n = 24 * 400; rng = np.random.default_rng(3); fwd = rng.normal(0, 1, n); good = np.sign(fwd) * 0.5; noise = rng.choice([-0.5, 0.5], n)
    w = V.weights_fit({"good": good, "noise": noise, "bad": -good}, fwd, np.ones(n, bool))
    assert w["good"] == 1.0 and w["bad"] == -1.0 and w["noise"] == 0.0
    s, cb = V.combine_w({"good": 0.5, "bad": -0.5, "noise": 1.0}, w, False); assert abs(s - 50) < 1e-9 and "noise" not in cb
    s, cb = V.combine_w({"good": 0.5}, {"good": 0.0}, False); assert s == 0.0 and cb == {}


def test_label_stability_debounce_and_hysteresis():
    from research import label_stability as LS
    H = 3_600_000
    # a score hovering around -30 flips the raw label every read; the stable label enters after 60 min and stays until the score is inside +-15
    sc = [-31, -29, -32, -28, -33, -34, -35, -36, -37, -31, -29, -20, -16, -14]
    t = [i * 15 * 60_000 for i in range(len(sc))]
    raw = [M.label(x) for x in sc]; st = LS.replay(sc, t)
    assert sum(a != b for a, b in zip(raw, raw[1:])) == 5
    assert st[:8] == ["NEUTRAL"] * 8 and st[8:13] == ["SELL"] * 5 and st[-1] == "NEUTRAL"
    assert sum(a != b for a, b in zip(st, st[1:])) == 2
    assert LS.replay([None, 40, 40], [0, 0, H])[-1] == "BUY" and LS.replay([40, 10, 40], [0, H, 2 * H])[-1] == "NEUTRAL"
