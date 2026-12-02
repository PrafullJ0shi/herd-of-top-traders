"""Counts of short, long and flat wallets in a herd tier (research/signals_now.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research.signals_now import group_reason, holders_lean, side_stats, split_counts  # noqa: E402


MEMBERS = {"a", "b", "c", "d", "e"}
POS = {
    "a": {"HYPE": 200.0, "SOL": 0.0},
    "b": {"HYPE": -500.0, "SOL": -200.0},
    "c": {"HYPE": 50.0, "SOL": 0.0},   # under the $100 floor: flat
    "d": {"HYPE": 0.0, "SOL": 0.0},
    # e is in the tier but missing from this snapshot: also flat
}


def test_side_stats_counts_dust_and_missing_as_flat():
    st = side_stats(POS, MEMBERS, "HYPE")
    assert st["long"] == 1
    assert st["short"] == 1
    assert st["flat"] == 3
    assert st["tier_total"] == 5
    assert st["voters"] == 2
    assert st["long_usd"] == 200
    assert st["short_usd"] == 500
    assert split_counts(st) == "1 short / 1 long / 3 flat of 5"
    assert holders_lean(st, "HYPE") == "50% long of the 2 that hold HYPE"


def test_group_reason_mentions_flat_when_too_few_holders():
    st = side_stats(POS, MEMBERS, "HYPE")
    side, text, trig = group_reason("HYPE", st, "persistent traders", [])
    assert side == "NONE" and trig is False
    assert "only 2 persistent traders hold at least $100" in text
    assert "1 short / 1 long / 3 flat of 5" in text


def test_group_reason_mentions_holders_lean_below_the_bar():
    # 4 short, 3 long, 3 flat = 10 wallets, 57% short, below 70%
    members = {f"w{i}" for i in range(10)}
    pos = {f"w{i}": {"HYPE": -200.0} for i in range(4)}
    pos.update({f"w{i}": {"HYPE": 200.0} for i in range(4, 7)})
    pos.update({f"w{i}": {"HYPE": 0.0} for i in range(7, 10)})
    st = side_stats(pos, members, "HYPE")
    assert split_counts(st) == "4 short / 3 long / 3 flat of 10"
    side, text, trig = group_reason("HYPE", st, "persistent traders", [], " (up over 18 to 23 Nov)")
    assert side == "NONE" and trig is False
    assert "4 short / 3 long / 3 flat of 10" in text
    assert "57% short of the 7 that hold HYPE" in text
    assert "below the 70% bar" in text


def test_holders_lean_names_the_short_side_when_it_wins():
    pos = {a: {"HYPE": -200.0} for a in list("abc")} | {"d": {"HYPE": 200.0}, "e": {"HYPE": 0.0}}
    # members is just a,b,c,d,e = 3 short, 1 long, 1 flat
    st = side_stats(pos, set(pos), "HYPE")
    assert st["short"] == 3 and st["long"] == 1 and st["flat"] == 1
    assert holders_lean(st, "HYPE") == "75% short of the 4 that hold HYPE"
    side, text, trig = group_reason("HYPE", st, "persistent traders", [])
    assert side == "SHORT" and trig is True
    assert text.startswith("HYPE short lean: 3 short / 1 long / 1 flat of 5; 75% short of the 4 that hold HYPE")


def test_side_stats_cached_pending_is_not_flat():
    from research.signals_now import side_stats_cached
    members = {"a", "b", "c", "d", "e"}
    pos = {"a": {"HYPE": 200.0, "SOL": 0.0}, "b": {"HYPE": -500.0, "SOL": 0.0}}
    fetched = {"a", "b", "c"}  # c has no row: flat; d and e not read: pending
    st = side_stats_cached(pos, members, "HYPE", fetched)
    assert st["long"] == 1 and st["short"] == 1
    assert st["flat"] == 1
    assert st["pending"] == 2
    assert st["cached"] == 3
    assert st["tier_total"] == 5
    assert st["label"] == "all verified holders"
    assert st["long_usd"] == 200 and st["short_usd"] == 500


def test_plan_fetch_prefers_unseen_then_oldest():
    from research.signals_now import FRESH_MS, STALE_MS, plan_fetch
    now = 1_000_000_000_000
    ver = ["v1"]
    all_v = ["v1", "n1", "h1", "o1"]
    pos = {"h1": {"HYPE": 500.0, "SOL": 0.0}, "o1": {"HYPE": 0.0, "SOL": 0.0}, "v1": {"HYPE": 0.0, "SOL": 0.0}}
    fetched_at = {
        "v1": now - (FRESH_MS + 1),
        "h1": now - (STALE_MS + 1),
        "o1": now - (STALE_MS + 50_000),
        # n1 never fetched
    }
    got = plan_fetch(ver, all_v, pos, fetched_at, now, max_n=10)
    assert got[0] == "n1"
    assert got[1] == "v1"
    assert "h1" in got and got.index("h1") < got.index("o1")


def test_plan_fetch_puts_stale_v3_voters_before_tracked_and_other_old_wallets():
    from research.signals_now import FRESH_MS, STALE_MS, V3_MS, plan_fetch
    now = 1_000_000_000_000
    ver = ["v1"]
    all_v = ["v1", "voter", "other"]
    pos = {a: {"HYPE": 0.0, "SOL": 0.0} for a in all_v}
    fetched_at = {
        "v1": now - (FRESH_MS + 1),
        "voter": now - (V3_MS + 1),
        "other": now - (V3_MS + 3_600_000),
    }
    got = plan_fetch(ver, all_v, pos, fetched_at, now, max_n=10, v3_voters={"voter"})
    assert got[0] == "voter"
    assert got[1] == "v1"
    assert "other" in got and got.index("other") > got.index("v1")


def test_plan_fetch_skips_fresh_tracked_wallets():
    from research.signals_now import FRESH_MS, plan_fetch
    now = 1_000_000_000_000
    ver = ["v1"]
    all_v = ["v1"]
    pos = {"v1": {"HYPE": 0.0, "SOL": 0.0}}
    fetched_at = {"v1": now - 60_000}  # 1 minute ago, still fresh
    assert plan_fetch(ver, all_v, pos, fetched_at, now, max_n=10) == []
