import json
from research import signals_now as S


def test_floor_size_and_conflict(tmp_path, monkeypatch):
    st = tmp_path / "s.json"; st.write_text(json.dumps({"SOL": {"label": "SELL"}, "HYPE": {"label": "NEUTRAL"}}))
    monkeypatch.setattr(S, "ROOT", tmp_path); (tmp_path / "data").mkdir(); (tmp_path / "data/meter_label_state.json").write_text(st.read_text())
    assert S.entry_copy_floor("HYPE", "LONG", 150_000, 2)["passes"]
    assert not S.entry_copy_floor("HYPE", "LONG", 20_000, 2)["passes"]          # tiny combined size
    assert not S.entry_copy_floor("SOL", "LONG", 500_000, 3)["passes"]          # stable SELL conflicts with LONG
    assert S.entry_copy_floor("SOL", "SHORT", 500_000, 3)["passes"]


def test_plan_matches_meter_plan():
    from research import meter as M
    lv = S.levels("SOL", "SHORT", 60.0, 0.5); p = S.plan_from_levels(lv); m = M._plan("SOL", "SELL", 60.0, 0.5)
    assert (p["entry"], p["stop"], p["tp1"], p["tp2"]) == (m["entry"], m["stop"], m["tp1"], m["tp2"])
    assert "TP2" in S.plan_text(p)
