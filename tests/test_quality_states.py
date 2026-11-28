import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import quality as Q  # noqa: E402
from app import states as ST  # noqa: E402

DAY = Q.DAY
NOW = 10 * DAY


def _events(vals_per_day, per_day=4, start_day=3):
    t, v = [], []
    for d, x in enumerate(vals_per_day):
        for k in range(per_day):
            t.append(NOW - (len(vals_per_day) - d) * DAY + k * (Q.HOUR if per_day < 50 else 1000))
            v.append(x / per_day)
    return np.array(t), np.array(v)


def test_steady_winner_passes():
    t, v = _events([10, 8, 12, -3, 9, 11, 7])
    assert Q.screen(t, v, NOW).ok


def test_loser_is_not_profitable():
    t, v = _events([-5, -2, 1, -4, -6, 2, -3])
    r = Q.screen(t, v, NOW)
    assert not r.ok and r.reason == "not_profitable"


def test_one_hit_wonder_dropped():
    t, v = _events([0.5, 0.5, 100, 0.5, -0.4, 0.5, 0.5], per_day=1)
    r = Q.screen(t, v, NOW)
    assert not r.ok and r.reason == "one_hit"


def test_market_maker_pace_dropped():
    t, v = _events([10, 8, 12, 9, 9, 11, 7], per_day=400)
    r = Q.screen(t, v, NOW)
    assert not r.ok and r.reason == "market_maker"


def test_hedge_detection():
    px = {"HYPE": 40.0, "SOL": 150.0}
    assert Q.hedged_now({"HYPE": 100.0, "SOL": -26.0}, px)       # 4000 vs 3900 notional, opposite sides
    assert not Q.hedged_now({"HYPE": 100.0, "SOL": 26.0}, px)    # same side
    assert not Q.hedged_now({"HYPE": 100.0, "SOL": -5.0}, px)    # ratio outside 0.5..2
    assert Q.delta_neutral([1000, -980, 20])
    assert not Q.delta_neutral([1000, 500])


def test_states():
    assert ST.state_of(0.7, 0.4, 0.3) == "FLIP_LONG"
    assert ST.state_of(0.7, 0.68, 0.05) == "LONG_RISING"
    assert ST.state_of(0.7, 0.75, -0.05) == "LONG_FADING"
    assert ST.state_of(0.7, 0.7, 0.0) == "LONG_STEADY"
    assert ST.state_of(0.5, 0.5, 0.0) == "SPLIT"
    assert ST.state_of(0.3, 0.6, -0.3) == "FLIP_SHORT"
    assert ST.state_of(0.3, 0.35, -0.05) == "SHORT_RISING"
    assert ST.state_of(0.3, 0.25, 0.05) == "SHORT_FADING"


def test_efficiency_ratio():
    assert ST.efficiency_ratio(list(range(30))) == 1.0
    assert ST.efficiency_ratio([1, 2] * 15) < 0.1
