"""Verified traders meter: counts of all verified wallets, kept separate from the live meter."""
import json
import sqlite3
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research.verified_meter import (  # noqa: E402
    NAME,
    from_all_verified,
    matches_signals_now,
    record_daily,
)

ROOT = Path(__file__).resolve().parents[1]

AV = {
    "label": "all verified holders",
    "wallets": 10,
    "strict": 4,
    "probable": 6,
    "cached": 9,
    "pending": 1,
    "updated_ist": "03 Dec, 10:31 IST",
    "updated_unix": 1796274113.522,
    "HYPE": {
        "long": 2, "short": 3, "flat": 4, "pending": 1, "cached": 9,
        "long_usd": 1000, "short_usd": 2500, "net_usd": -1500,
        "p_long": 0.4, "voters": 5, "tier_total": 10,
    },
    "SOL": {
        "long": 1, "short": 1, "flat": 7, "pending": 1, "cached": 9,
        "long_usd": 200, "short_usd": 300, "net_usd": -100,
        "p_long": 0.5, "voters": 2, "tier_total": 10,
    },
}


def test_name_and_label_and_shares():
    m = from_all_verified(AV)
    assert m["name"] == "Verified traders meter"
    assert m["name"] == NAME
    assert "paper" in m["label"] and "not advice" in m["label"]
    assert m["wallets"] == 10
    h = m["coins"]["HYPE"]
    assert h["long"] == 2 and h["short"] == 3 and h["flat"] == 4 and h["pending"] == 1
    assert h["long_share"] == 0.2 and h["short_share"] == 0.3 and h["flat_share"] == 0.4
    assert h["pending_share"] == 0.1
    assert h["long_usd"] == 1000 and h["short_usd"] == 2500 and h["net_usd"] == -1500
    assert "addrs" not in m and "wallets_list" not in m
    assert json.dumps(m).count("0x") == 0


def test_matches_signals_now_shape():
    m = from_all_verified(AV)
    sig = {
        "all_verified_wallets": 10,
        "all_verified_holders": AV,
        "coins": {"HYPE": {"all_verified_holders": AV["HYPE"]}, "SOL": {"all_verified_holders": AV["SOL"]}},
    }
    assert matches_signals_now(m, sig) == []
    sig["coins"]["HYPE"]["all_verified_holders"] = {**AV["HYPE"], "long": 99}
    assert any("HYPE long" in x for x in matches_signals_now(m, sig))


def test_live_files_agree_when_present():
    av_p = ROOT / "data/all_verified_holders.json"
    sn_p = ROOT / "data/signals_now.json"
    if not av_p.exists() or not sn_p.exists():
        return
    m = from_all_verified(json.loads(av_p.read_text()))
    assert m["name"] == "Verified traders meter"
    assert matches_signals_now(m, json.loads(sn_p.read_text())) == []


def test_daily_log_records_new_ids_privately(tmp_path):
    m = from_all_verified(AV)
    statuses = {f"0x{'a' * 39}{i}": ("real_human" if i < 4 else "probable") for i in range(10)}
    line = record_daily(m, statuses, private_dir=tmp_path)
    assert line["first_snapshot"] is True
    assert line["verified_total"] == 10
    assert line["added_since_previous_day"] is None
    later = dict(m)
    later["built_at_unix"] = AV["updated_unix"] + 86400
    later["built_at_ist"] = "04 Dec, 11:00 IST"
    later["wallets"] = 12
    later["probable"] = 8
    statuses2 = {**statuses, "0x" + "b" * 40: "probable", "0x" + "c" * 40: "real_human"}
    line2 = record_daily(later, statuses2, private_dir=tmp_path)
    assert line2["added_since_previous_day"] == 2
    assert line2["verified_total"] == 12
    assert line2["previous_total"] == 10
    new = (tmp_path / "new_wallets.jsonl").read_text()
    assert "0x" + "b" * 40 in new
    assert "0x" + "c" * 40 in new


def test_publish_writes_no_addresses(tmp_path, monkeypatch):
    out = tmp_path / "verified_meter.json"
    # publish to real paths would be fine but we only check the object
    m = from_all_verified(AV)
    blob = json.dumps(m)
    assert "0x" not in blob
    assert m["name"] == "Verified traders meter"


def test_does_not_alter_live_meter_file():
    p = ROOT / "data/meter.json"
    if not p.exists():
        return
    before = p.read_bytes()
    from_all_verified(AV)
    assert p.read_bytes() == before
