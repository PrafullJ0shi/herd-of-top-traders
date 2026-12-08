"""Unit tests for the live move-watch (research/live_feed.py). No live API calls."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research.live_feed import (  # noqa: E402
    classify_szi,
    counts_for,
    diff_wallet,
    load_state,
    load_tiers,
    parse_positions,
    plan_fetch,
    same_szi,
    save_state,
    short_addr,
    tracked_of,
)


def test_classify_open_close_flip_add_cut_and_same():
    assert classify_szi(0, 1.5) == "open"
    assert classify_szi(-2.0, 0) == "close"
    assert classify_szi(1.0, -1.0) == "flip"
    assert classify_szi(-2.0, -3.0) == "add"
    assert classify_szi(4.0, 2.0) == "cut"
    assert classify_szi(1.0, 1.0) == "same"
    assert classify_szi(0.0, 0.0) == "same"
    # Tiny floating noise is not a cut or add.
    assert classify_szi(10.0, 10.0 + 1e-9) == "same"


def test_same_szi_dust_and_relative():
    assert same_szi(0, 0)
    assert same_szi(0, 1e-10)
    assert not same_szi(0, 0.01)
    assert same_szi(1000.0, 1000.0 + 1e-6)


def test_diff_ignores_mark_to_market_only():
    old = {"BTC": {"szi": -2.0, "notional": 100_000, "entry": 60_000}}
    new = {"BTC": {"szi": -2.0, "notional": 120_000, "entry": 60_000}}
    ev = diff_wallet("0xabc", old, new, {"BTC": 60_000}, 1_000.0, "verified")
    assert ev == []


def test_diff_emits_open_and_cut():
    ev = diff_wallet(
        "0x1234567890abcdef1234567890abcdef12345678",
        {},
        {"HYPE": {"szi": 10.0, "notional": 620, "entry": 62.0}},
        {"HYPE": 62.0},
        50.0,
        "good",
    )
    assert len(ev) == 1
    assert ev[0]["action"] == "open"
    assert ev[0]["side"] == "long"
    assert ev[0]["tier"] == "good"
    assert ev[0]["short"] == short_addr("0x1234567890abcdef1234567890abcdef12345678")

    ev2 = diff_wallet(
        "0xabc",
        {"SOL": {"szi": -5.0, "notional": 300, "entry": 70}},
        {"SOL": {"szi": -2.0, "notional": 120, "entry": 70}},
        {"SOL": 60.0},
        51.0,
        "verified",
    )
    assert ev2[0]["action"] == "cut"
    assert ev2[0]["side"] == "short"
    assert ev2[0]["size_from"] == -5.0
    assert ev2[0]["size"] == -2.0


def test_parse_raw_clearinghouse_and_extract_cache():
    raw = {
        "assetPositions": [
            {"position": {"coin": "BTC", "szi": "-1.5", "positionValue": "79500", "entryPx": "64000"}},
            {"position": {"coin": "DOGE", "szi": "10", "positionValue": "1", "entryPx": "0.1"}},
            {"position": {"coin": "ETH", "szi": "0", "positionValue": "0", "entryPx": "0"}},
        ]
    }
    got = parse_positions(raw, mids={"BTC": 53000})
    assert "DOGE" not in got
    assert "ETH" not in got
    assert got["BTC"]["szi"] == -1.5
    assert got["BTC"]["notional"] == 79500
    # extract() cache row (HYPE/SOL only historically)
    cache = {"pos": {"HYPE": {"szi": 3.0, "entry": 60.0}}}
    got2 = parse_positions(cache, mids={"HYPE": 62.0})
    assert got2["HYPE"]["szi"] == 3.0
    assert got2["HYPE"]["notional"] == 186.0


def test_legacy_state_round_trip(tmp_path: Path):
    legacy = {
        "0xAAAAaaaaAAAAaaaaAAAAaaaaAAAAaaaaAAAAaaaa": {
            "BTC": [-2.0, 100000, 50000],
            "HYPE": [10.0, 600, 60],
        }
    }
    p = tmp_path / "state.json"
    p.write_text(json.dumps(legacy))
    st = load_state(p)
    assert st["migrated"] is True
    w = st["wallets"]["0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]
    assert w["pos"]["BTC"]["szi"] == -2.0
    assert w["src"] == "legacy"
    save_state(p, st)
    st2 = load_state(p)
    assert st2["migrated"] is False
    assert st2["wallets"]["0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]["pos"]["HYPE"]["szi"] == 10.0


def test_load_tiers_verified_wins_over_cohort(tmp_path: Path):
    db = tmp_path / "w.sqlite"
    con = sqlite3.connect(db)
    con.execute(
        "create table wallets (address text, status text, pnl_month real, equity real, updated real)"
    )
    rows = [
        ("0xVERIFIED000000000000000000000000000001", "real_human", 10.0, 5000, 1),
        ("0xPROBABLE000000000000000000000000000002", "probable", 5.0, 5000, 1),
        ("0xCFAILPOS000000000000000000000000000003", "C_fail", 20.0, 5000, 1),
        ("0xCFAILNEG000000000000000000000000000004", "C_fail", -3.0, 5000, 1),
        ("0xATINY00000000000000000000000000000005", "A_tiny", 0.0, 100, 1),
    ]
    con.executemany("insert into wallets values (?,?,?,?,?)", rows)
    con.commit()
    con.close()
    cohort = tmp_path / "cohort.json"
    # The verified address is also in the PnL cohort; verified must win.
    cohort.write_text(json.dumps({
        "pnl": [{"address": "0xVERIFIED000000000000000000000000000001"},
                {"address": "0xCOHORT00000000000000000000000000000006"}],
        "roi": [],
    }))
    tiers, counts, total = load_tiers(db, cohort)
    assert total == 5
    assert tiers["0xverified000000000000000000000000000001"] == "verified"
    assert tiers["0xprobable000000000000000000000000000002"] == "verified"
    assert tiers["0xcfailpos000000000000000000000000000003"] == "good"
    assert "0xcfailneg000000000000000000000000000004" not in tiers
    assert "0xatiny00000000000000000000000000000005" not in tiers
    assert tiers["0xcohort00000000000000000000000000000006"] == "good"
    assert counts["verified"] == 2
    assert counts["good"] == 2
    assert counts["universe"] == 2  # tiny + unprofitable C_fail; the extra cohort address is not in the db


def test_plan_fetch_prefers_stale_verified(tmp_path: Path):
    now = 1_000_000.0
    tiers = {"0xv1": "verified", "0xg1": "good"}
    state = {"wallets": {
        "0xv1": {"t": now - 20 * 60, "pos": {}},  # stale vs 15 min
        "0xg1": {"t": now - 10 * 60, "pos": {}},  # still fresh vs 45 min
    }}
    got = plan_fetch(tiers, state, now, max_n=10)
    assert got[0] == "0xv1"
    assert "0xg1" not in got


def test_counts_open_vs_close_and_side():
    ev = [
        {"coin": "BTC", "action": "open", "side": "long", "ts_unix": 900},
        {"coin": "BTC", "action": "close", "side": "short", "ts_unix": 950},
        {"coin": "HYPE", "action": "open", "side": "short", "ts_unix": 100},  # 3900s ago at now=4000: outside 1h, inside 24h
    ]
    c = counts_for(ev, now=4000.0)
    assert c["BTC"]["1h"]["open"] == 1
    assert c["BTC"]["1h"]["close"] == 1
    assert c["BTC"]["1h"]["long"] == 1
    assert c["BTC"]["1h"]["short"] == 1
    assert c["HYPE"]["1h"]["open"] == 0
    assert c["HYPE"]["24h"]["open"] == 1
    assert c["HYPE"]["24h"]["short"] == 1


def test_diff_skips_untracked_coins():
    # ETH was not in the old watcher; a first ETH size must not count as an open.
    ev = diff_wallet(
        "0xabc",
        {"BTC": {"szi": -1.0, "notional": 50_000, "entry": 50_000}},
        {"BTC": {"szi": -1.0, "notional": 52_000, "entry": 50_000},
         "ETH": {"szi": -2.0, "notional": 3_000, "entry": 1_500}},
        {"BTC": 52_000, "ETH": 1_500},
        10.0,
        "good",
        tracked={"BTC", "HYPE", "SOL"},
    )
    assert ev == []


def test_first_sighting_is_callers_job(tmp_path: Path):
    # load_state of a fresh file has no wallets; diff_wallet with tracked=None still diffs
    # the given coins, so first-sighting suppression lives in run(), not here.
    ev = diff_wallet("0xabc", {}, {"BTC": {"szi": 1.0, "notional": 50_000, "entry": 50_000}},
                     {"BTC": 50_000}, 1.0, "verified", tracked=set())
    assert ev == []


def test_tracked_of_placeholder_is_first_sighting():
    assert tracked_of(None) == set()
    assert tracked_of({"src": "cache", "t": 0.0, "pos": {}}) == set()
    assert tracked_of({"src": "legacy", "t": 0.0, "pos": {"BTC": {"szi": 1}}}) == {"BTC", "HYPE", "SOL"}
    assert tracked_of({"src": "cache", "t": 100.0, "pos": {}}) == {"HYPE", "SOL"}
    assert tracked_of({"tracked": ["BTC"], "src": "cache", "t": 0.0}) == {"BTC"}


def test_full_pass_counts_when_every_wallet_read_since_pass_start():
    from research import live_feed as L
    tiers = {f"0x{i}": "verified" for i in range(3)}
    st = {"wallets": {a: {"t": 100.0 + i * 10} for i, a in enumerate(tiers)}}   # reads at 100, 110, 120
    L.mark_full_passes(st, tiers, 130.0)
    assert st["last_full_pass"]["verified"] == 120.0 and st["pass_start"]["verified"] == 120.0
    st["wallets"]["0x0"]["t"] = 140.0                                             # one wallet re-read: pass not complete
    L.mark_full_passes(st, tiers, 150.0)
    assert st["last_full_pass"]["verified"] == 120.0
    st["wallets"]["0x1"]["t"] = 150.0; st["wallets"]["0x2"]["t"] = 160.0          # all read again since 120
    L.mark_full_passes(st, tiers, 170.0)
    assert st["last_full_pass"]["verified"] == 160.0
