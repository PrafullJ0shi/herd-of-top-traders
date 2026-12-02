"""Helpers and the pre-April refusal for research/copy_forward.py. No live verdict, no 19 Oct–17 Nov replay."""
import sys, time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.copy_forward import (  # noqa: E402
    EVAL_AT, MAXBARS, Q15, bar_after, boot_p, entry_events, is_entry, make_series, sim_market, take_trades, variant_signals,
)


def test_evaluate_refuses_before_april_2027():
    assert time.time() < EVAL_AT
    from research.copy_forward import evaluate
    with pytest.raises(SystemExit) as e:
        evaluate()
    assert "Not before 1 Apr 2027" in str(e.value)
    assert Path("data/copy_forward/result.json").exists() is False


def test_entry_rule():
    assert is_entry(2000, 0) and is_entry(2000, 50) and is_entry(2500, -3000)
    assert not is_entry(1500, 0) and not is_entry(2500, 1500) and not is_entry(0, 3000)
    ev = entry_events([
        {"t": 1, "a": "a", "coin": "HYPE", "usd": 2500, "prev_usd": 0},
        {"t": 2, "a": "a", "coin": "HYPE", "usd": 3000, "prev_usd": 2500},
        {"t": 3, "a": "b", "coin": "SOL", "usd": -4000, "prev_usd": 50},
        {"t": 4, "a": "c", "coin": "BTC", "usd": 5000, "prev_usd": 0},
    ])
    assert [(x["a"], x["coin"], x["side"]) for x in ev] == [("a", "HYPE", 1), ("b", "SOL", -1)]


def test_k2_needs_a_second_wallet_within_60_minutes():
    ev = [
        {"t": 0, "a": "a", "coin": "HYPE", "side": 1, "usd": 3000},
        {"t": 40 * 60 * 1000, "a": "b", "coin": "HYPE", "side": 1, "usd": 3000},
        {"t": 101 * 60 * 1000, "a": "c", "coin": "HYPE", "side": 1, "usd": 3000},
        {"t": 80 * 60 * 1000, "a": "d", "coin": "SOL", "side": -1, "usd": 25_000},
    ]
    k2 = variant_signals(ev, "K2")
    assert [x["a"] for x in k2] == ["b"]          # c is more than 60 minutes after a and b; d has no pair
    assert [x["a"] for x in variant_signals(ev, "K3")] == ["d"]
    assert len(variant_signals(ev, "K1")) == 4


def _series(n, o, h, l, c, atr, fund=0.0, t0=1_700_000_000_000):
    ts = np.arange(t0, t0 + n * Q15, Q15, dtype=np.int64)
    def arr(x):
        a = np.full(n, float(x)) if np.isscalar(x) else np.asarray(x, float)
        assert len(a) == n; return a
    return {"ts": ts, "o": arr(o), "h": arr(h), "l": arr(l), "c": arr(c), "atr": arr(atr), "fund": arr(fund)}


def test_sim_stop_first_and_time_stop():
    # long, bar goes through stop and tp1: stop is taken first, about -1R minus costs
    m = _series(MAXBARS, o=100, h=110, l=90, c=100, atr=2.0)
    tr = sim_market(m, 0, 1, slip=0.0, fee=0.0)
    assert tr is not None and tr["how"] == "stop"
    assert tr["R"] == pytest.approx(-1.0)
    # no path to stop or tp: time stop at 48 hours, close unchanged, R near 0 before costs; with fees, slightly negative
    m = _series(MAXBARS, o=100, h=100.1, l=99.9, c=100, atr=2.0)
    tr = sim_market(m, 0, 1, slip=0.0, fee=0.00045)
    assert tr is not None and tr["how"] == "time" and tr["j"] == MAXBARS - 1
    assert tr["R"] < 0
    # short data: still open, not a closed trade
    m = _series(10, o=100, h=100.1, l=99.9, c=100, atr=2.0)
    tr = sim_market(m, 0, 1, slip=0.0)
    assert tr is not None and tr.get("open") is True


def test_sim_tp2_long():
    n = MAXBARS
    h = np.full(n, 100.2); h[5] = 107; h[8] = 113   # 2R = 106, 4R = 112 at atr=2, p0=100
    l = np.full(n, 100.01); c = np.full(n, 100.0)  # stay above the entry stop after TP1
    m = _series(n, o=100, h=h, l=l, c=c, atr=2.0)
    tr = sim_market(m, 0, 1, slip=0.0, fee=0.0)
    assert tr is not None and tr["how"] == "tp2"
    assert tr["R"] == pytest.approx(3.0)            # half at 2R, half at 4R


def test_one_trade_per_coin_per_day_and_bar_after():
    n = MAXBARS + 40
    t0 = 1_766_275_200_000                          # 2026-01-01 00:00 UTC
    m = _series(n, o=100, h=100.1, l=99.9, c=100, atr=2.0, t0=t0)
    # detection 30s before a bar open: wait for the next bar (1 minute lag)
    i = bar_after(m, t0 + Q15 - 30_000)
    assert i == 2
    ev = [
        {"t": t0, "a": "a", "coin": "HYPE", "side": 1, "usd": 3000},
        {"t": t0 + 60_000, "a": "b", "coin": "HYPE", "side": 1, "usd": 3000},  # same UTC day, skipped
    ]
    tr = take_trades(ev, {"HYPE": m})
    assert len(tr) == 1 and tr[0]["detect_t"] == t0


def test_boot_p_shape_and_make_series_grid():
    rng = np.random.default_rng(0)
    x = rng.normal(0.2, 0.1, 40)
    p = boot_p(x, reps=200, seed=11)
    assert 0 < p < 1
    candles = [{"t": 1000 * Q15 + i * Q15, "o": 10, "h": 11, "l": 9, "c": 10} for i in range(80)]
    # leave a gap, then a funding print on an hour close
    candles.pop(10)
    fund = [{"time": int(candles[20]["t"] + Q15), "fundingRate": 0.0001}]
    m = make_series(candles, fund)
    assert m is not None and len(m["ts"]) == 80 and np.isfinite(m["atr"][-1])
