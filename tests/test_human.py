import numpy as np
from app import quality as Q

H = 3_600_000
rng = np.random.default_rng(1)


def mk(hours, n, coins=("HYPE", "SOL"), sizes=None, rand_gap=True):
    days = rng.integers(0, 30, n)
    hr = rng.choice(hours, n)
    t = np.sort(days * 24 * H + hr * H + rng.integers(0, H, n))
    sz = sizes if sizes is not None else [f"{x:.3f}" for x in rng.uniform(0.5, 50, n)]
    return t, sz, [coins[i % 2] for i in range(n)]


def test_round_the_clock_is_bot():
    t, sz, c = mk(list(range(24)), 600)
    h = Q.human_stats(t, sz, c)
    assert h["enough"] and h["sleep_run_h"] < Q.HUMAN_MIN_SLEEP_H
    assert Q.human_reason(h, 0.1, 20) == "no sleep gap"


def test_person_with_sleep_gap_passes():
    t, sz, c = mk(list(range(8, 22)), 400)
    h = Q.human_stats(t, sz, c)
    assert h["sleep_run_h"] >= Q.HUMAN_MIN_SLEEP_H
    assert Q.human_reason(h, 0.2, 14) is None


def test_metronome_timing_is_bot():
    t = (np.arange(300) * 90_000 + 9 * H).astype(np.int64)      # one fill every 90 s, all inside a few hours
    sz = [f"{x:.3f}" for x in rng.uniform(1, 9, 300)]
    h = Q.human_stats(t, sz, ["HYPE"] * 300)
    assert h["gap_cv"] is not None and h["gap_cv"] < Q.HUMAN_MIN_GAP_CV
    assert Q.human_reason(h, 0.1, 40) == "regular timing"


def test_identical_sizes_is_bot():
    t, sz, c = mk(list(range(8, 22)), 400, sizes=["10.0"] * 400, coins=("HYPE", "HYPE"))
    assert Q.human_reason(Q.human_stats(t, sz, c), 0.1, 14) == "API-like sizes"


def test_fill_rate_and_maker_share():
    assert Q.human_reason(None, 0.1, 500) == "fill rate"
    assert Q.human_reason(None, 0.9, 10) == "maker share"


def test_too_few_fills_is_not_judged():
    t, sz, c = mk(list(range(8, 22)), 10)
    assert Q.human_reason(Q.human_stats(t, sz, c), 0.1, 2) is None
