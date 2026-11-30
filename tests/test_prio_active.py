from research.prio_active import eligible_to_promote, prio_score, reject_reason


def test_reject_reasons_match_bulk_rules():
    assert reject_reason(1001, 10, 0.8, 10, 0.9, 0.2) == "mm_fill_rate"
    assert reject_reason(400, 0.5, 0.8, 10, 0.9, 0.2) == "mm_tiny_edge"
    assert reject_reason(400, 5, 0.5, 10, 0.9, 0.2) == "mm_two_sided"
    assert reject_reason(20, 5, 0.8, 10, 0.1, 0.2) == "scheduled_bot"
    assert reject_reason(20, 5, 0.8, 10, 0.9, 0.8) == "scheduled_bot"
    assert reject_reason(20, 5, 0.8, 10, 0.9, 0.2) is None


def test_prio_puts_profitable_active_first():
    hot = prio_score(200, 1500, False)
    dull = prio_score(200, -10, False)
    bot = prio_score(5000, 10_000, True)
    tiny = prio_score(3, 100, False)
    assert hot > dull > tiny >= 0
    assert bot == 0
    assert hot > 2_000_000


def test_only_hf_screened_profitable_active_are_promoted():
    assert eligible_to_promote("hf_screened", 20, 100, False) is True
    assert eligible_to_promote("hf_screened", 20, 100, True) is False
    assert eligible_to_promote("hf_screened", 20, -1, False) is False
    assert eligible_to_promote("hf_screened", 4, 100, False) is False
    assert eligible_to_promote("A_tiny", 20, 100, False) is False
    assert eligible_to_promote("C_fail", 20, 100, False) is False
    assert eligible_to_promote("real_human", 20, 100, False) is False
    assert eligible_to_promote("B_pass", 20, 100, False) is False


def test_nan_is_not_a_reject_in_frame():
    import math
    import pandas as pd
    from research.prio_active import eligible_to_promote, prio_score
    s = pd.Series([None, "mm_fill_rate", float("nan")])
    flags = s.notna()
    # None and nan must not count as a reject
    assert flags.tolist() == [False, True, False]
    assert prio_score(20, 100, bool(flags.iloc[0])) > 0
    assert prio_score(20, 100, bool(flags.iloc[2])) > 0
    assert prio_score(20, 100, bool(flags.iloc[1])) == 0
