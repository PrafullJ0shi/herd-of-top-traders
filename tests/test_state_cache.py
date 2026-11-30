from research.state_cache import get, put


def test_get_put_and_ttl(tmp_path):
    p = tmp_path / "ch.sqlite"
    assert get("0xAbc", path=p, now=1000) is None
    put("0xAbc", {"equity": 2500.0}, path=p, now=1000)
    hit = get("0xabc", ttl=60, path=p, now=1050)
    assert hit == {"equity": 2500.0}
    assert get("0xabc", ttl=60, path=p, now=1070) is None
