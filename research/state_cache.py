"""Short-lived cache of official clearinghouseState extracts.

A hit is a previous official info call (weight 2), not a substitute source.
Expired entries are ignored so stage A/C still use a live read. Official pass
rules are unchanged.
"""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data/universe/state/ch_cache.sqlite"
DEFAULT_TTL = 15 * 60  # same 10–15 minute refresh window as the herd sweep


def _conn(path: Path = PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    c.execute("create table if not exists ch(address text primary key, t real, payload text)")
    return c


def put(address: str, payload: dict, path: Path = PATH, now: float | None = None) -> None:
    a = address.lower()
    c = _conn(path)
    c.execute("insert or replace into ch(address,t,payload) values(?,?,?)",
              (a, now if now is not None else time.time(), json.dumps(payload, separators=(",", ":"))))
    c.commit(); c.close()


def put_many(rows: list[tuple[str, dict]], path: Path = PATH, now: float | None = None) -> None:
    t = now if now is not None else time.time()
    c = _conn(path)
    c.executemany("insert or replace into ch(address,t,payload) values(?,?,?)",
                  [(a.lower(), t, json.dumps(p, separators=(",", ":"))) for a, p in rows])
    c.commit(); c.close()


def get(address: str, ttl: float = DEFAULT_TTL, path: Path = PATH, now: float | None = None) -> dict | None:
    a = address.lower()
    tnow = now if now is not None else time.time()
    c = _conn(path)
    row = c.execute("select t, payload from ch where address=?", (a,)).fetchone()
    c.close()
    if not row:
        return None
    t, blob = row
    if tnow - float(t) > ttl:
        return None
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        return None
