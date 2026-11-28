import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "backtest"))

from app import strategy  # noqa: E402
from app.bars import atr, tf_bars  # noqa: E402
from app.fills import PositionTape, compact_fills  # noqa: E402
from app.lean import bootstrap_interval, verdict_from_p, voter_weight, weighted_lean  # noqa: E402
from app.sweep import classify  # noqa: E402


def test_verdict_thresholds():
    assert verdict_from_p(0.60) == "LONG"
    assert verdict_from_p(0.40) == "SHORT"
    assert verdict_from_p(0.5) == "NEUTRAL"
    assert verdict_from_p(None) == "NEUTRAL"


def test_weighted_lean_ignores_flat_and_weights():
    lean = weighted_lean([(100.0, 3.0), (-50.0, 1.0), (0.0, 99.0)])
    assert lean["n_voters"] == 2
    assert math.isclose(lean["p_long"], 0.75)
    assert lean["net_ntl"] == 50.0


def test_voter_weight_shrinks_small_accounts():
    big = voter_weight(100_000, 1_000_000, 500_000)
    small = voter_weight(100_000, 10_000, 5_000)
    assert big > small > 0


def test_bootstrap_interval_contains_point():
    votes = [(1.0, 1.0)] * 30 + [(-1.0, 1.0)] * 10
    lo, hi = bootstrap_interval(votes, n=500)
    assert lo < 0.75 < hi


def fill(t, side, sz, start, coin="HYPE", pnl=0.0, fee=0.1):
    return {"time": t, "coin": coin, "side": side, "sz": str(sz), "px": "10", "startPosition": str(start),
            "closedPnl": str(pnl), "fee": str(fee)}


def test_position_tape_is_exact_from_start_position():
    rows = compact_fills([fill(1000, "B", 5, 0), fill(2000, "B", 3, 5), fill(3000, "A", 8, 8)])["asset"]
    tape = PositionTape(rows, "HYPE", end_position=0.0)
    assert tape.at(500) == 0.0      # before the first fill
    assert tape.at(1500) == 5.0     # after fill 1
    assert tape.at(2500) == 8.0
    assert tape.at(9999) == 0.0     # after the last fill: the end position


def test_compact_fills_keeps_pnl_for_all_coins():
    c = compact_fills([fill(1, "B", 1, 0, coin="BTC", pnl=5.0, fee=1.0), fill(2, "B", 1, 0)])
    assert len(c["asset"]) == 1
    assert c["pnl"][0][1] == 4.0


def test_classify_flows():
    assert classify(0, 5) == "opened"
    assert classify(5, 0) == "closed"
    assert classify(5, 9) == "added"
    assert classify(9, 5) == "trimmed"
    assert classify(5, -2) == "flipped"


def test_liquidation_distance():
    assert math.isclose(strategy.liq_distance(10), 0.05)
    assert math.isclose(strategy.liq_distance(20), 0.075)


def test_risk_fraction_is_capped_inside_liquidation():
    assert strategy.risk_fraction(0.5, 10) == 0.6 * 0.05
    assert strategy.risk_fraction(0.0001, 10) == strategy.SL_MIN


def test_tf_bars_complete_only():
    t = np.arange(0, 8) * 900_000
    one = np.ones(8)
    b = tf_bars(t, one, one * 2, one * 0.5, one, "1h")
    assert len(b["t"]) == 2
    assert len(atr(b)) == 2


def _market(prices):
    import engine as E
    n = len(prices)
    t = np.arange(n, dtype=np.int64) * E.M15 + 1_000_000_000_000
    o = np.array([p[0] for p in prices]); h = np.array([p[1] for p in prices])
    l = np.array([p[2] for p in prices]); c = np.array([p[3] for p in prices])
    return E.Market("HYPE", t, o, h, l, c, 10.0, np.array([], dtype=np.int64), np.array([]))


def test_stop_wins_same_candle_tie_and_costs_are_charged():
    import engine as E
    # entry candle, then a candle whose range touches both the stop and the target
    m = _market([(100, 100, 100, 100), (100, 103, 97, 100), (100, 100, 100, 100)] + [(100, 100, 100, 100)] * 20)
    tr, _ = E.simulate_trade(m, 0, 1, 0.01, "single", 10, E.M15, None)
    assert tr.reason == "stop"
    assert tr.ret < -0.1            # lost the 1R stop (about -10% at 10x) plus fees and slippage


def test_liquidation_loses_the_whole_margin():
    import engine as E
    m = _market([(100, 100, 100, 100), (100, 101, 90, 95)] + [(95, 95, 95, 95)] * 20)
    tr, _ = E.simulate_trade(m, 0, 1, 0.03, "single", 10, E.M15, None)
    assert tr.liquidated and tr.ret == -1.0


def test_target_hit_is_a_win_after_costs():
    import engine as E
    m = _market([(100, 100, 100, 100), (100, 102, 99.9, 101)] + [(101, 101, 101, 101)] * 20)
    tr, _ = E.simulate_trade(m, 0, 1, 0.01, "single", 10, E.M15, None)
    assert tr.reason == "target" and tr.ret > 0
