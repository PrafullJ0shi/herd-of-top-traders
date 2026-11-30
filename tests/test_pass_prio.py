from research.pass_prio import POSITIVE_PNL, apply_pass_prio, stage0_score, stage2_score


def test_stage0_prefers_higher_net_and_green():
    assert stage0_score(10_000, 0.5) > stage0_score(10, 0.5)
    assert stage0_score(1_000, 0.8) > stage0_score(1_000, 0.2)
    trades = stage0_score(1_000, 0.5, "hf:reservoir,trades")
    plain = stage0_score(1_000, 0.5, "hf:reservoir")
    assert trades > plain


def test_stage2_positive_month_pnl_outranks_red_month():
    pos = stage2_score(500, equity=8_000, roi=0.2)
    red = stage2_score(-50_000, equity=800_000, roi=-0.1)
    zero = stage2_score(0, equity=20_000, roi=0)
    assert pos > POSITIVE_PNL
    assert pos > zero > red


def test_apply_pass_prio_orders_positive_month_first(tmp_path, monkeypatch):
    import sqlite3
    import research.pass_prio as P
    monkeypatch.setattr(P, "FEATURES", tmp_path / "missing.parquet")
    c = sqlite3.connect(":memory:")
    c.execute("create table wallets(address text primary key, sources text, stage int, equity real, pnl_month real, roi real, prio real, pass_prio real)")
    c.executemany(
        "insert into wallets values(?,?,?,?,?,?,?,?)",
        [
            ("0xaaa", "", 2, 8_000, 1_200, 0.3, 0, None),
            ("0xbbb", "", 2, 800_000, -9_000, -0.2, 0, None),
            ("0xccc", "trades", 0, None, None, None, 2_000_000, None),
        ],
    )
    info = apply_pass_prio(c)
    assert info["stage2"] == 2 and info["stage0_or_1"] == 1
    order = [r[0] for r in c.execute("select address from wallets where stage=2 order by coalesce(pass_prio,0) desc")]
    assert order == ["0xaaa", "0xbbb"]
    assert c.execute("select pass_prio from wallets where address='0xccc'").fetchone()[0] > 0
