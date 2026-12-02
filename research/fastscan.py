"""Fast, resumable wallet scanner (public Hyperliquid data only). SQLite checkpoint: data/universe/fastscan.sqlite
Stages, cheapest first, each wallet moves forward only if it survives:
  ingest  union of every address source into one table (leaderboard all rows, trade-feed collector, web/X/social finds, vaults)
  A       clearinghouseState (weight 2): account value must be >= $2,000 (same floor as the census)
  B       portfolio (weight 20): perp month PnL > 0 and deposits/withdrawals under 50% of equity (same basic screen)
  C       userFills + the human/quality checks of app/quality.py (weight ~20-40): real human verdict, ROI from the portfolio
Leaderboard wallets already carry equity and month PnL in the file, so their first pass is free (stage A/B skipped; the 4,262 that pass are the census pool and are
screened by research.census, not here). Run:  setsid nohup .venv/bin/python -m research.fastscan run >> /tmp/fastscan.log 2>&1 &
Other commands: ingest | stats. Throughput is logged per stage and stored in table meta."""
from __future__ import annotations
import asyncio, subprocess, json, logging, sqlite3, sys, time
from pathlib import Path
from app import config, quality as Q, sweep as S
from app.hl_client import HyperliquidClient
from app.rate_limit import WeightBucket
from research.audit import model as NM
from research.prio_active import apply_active_prio
from research.pass_prio import apply_pass_prio
from research import state_cache as CH

ROOT = config.ROOT; U = ROOT / "data/universe"; DB = U / "fastscan.sqlite"
PER_MIN = int(__import__("os").environ.get("FASTSCAN_PER_MIN", "1000")); CONC = int(__import__("os").environ.get("FASTSCAN_CONC", "24")); CHUNK = 200
log = logging.getLogger("fastscan")
SCHEMA = """create table if not exists wallets(address text primary key, sources text, stage int default 0, equity real, pnl_month real, flow real, roi real, mean_av real,
  status text, hok int, hscore real, hreason text, pnl30d real, updated real, hp real, q real, nreason text);
create table if not exists meta(k text primary key, v text);"""


def db() -> sqlite3.Connection:
    U.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(DB); c.executescript(SCHEMA)
    for col, typ in (("hp", "real"), ("q", "real"), ("nreason", "text"), ("prio", "real"), ("pass_prio", "real")):
        try: c.execute(f"alter table wallets add column {col} {typ}")
        except sqlite3.OperationalError: pass
    c.commit(); return c


def add(c, addr: str, src: str) -> None:
    a = addr.lower()
    if not (a.startswith("0x") and len(a) == 42):
        return
    r = c.execute("select sources from wallets where address=?", (a,)).fetchone()
    if r is None:
        c.execute("insert into wallets(address,sources,stage,status,updated) values(?,?,0,'new',?)", (a, src, time.time()))
    elif src not in r[0].split(","):
        c.execute("update wallets set sources=? where address=?", (r[0] + "," + src, a))


def ingest_hf(c) -> None:
    """Every wallet in the public Hugging Face fill files (research/bulkscan_hf.py). Those that already fail the bulk checks are decided there
    (stage 9, 'hf_screened', no API calls); the candidates that pass them enter the normal funnel with top priority."""
    allf, cf = U / "hf_addrs.txt", U / "hf_candidates.csv"
    if not allf.exists():
        return
    cands = {}
    if cf.exists():
        for ln in cf.read_text().splitlines()[1:]:
            p = ln.split(",")
            cands[p[0].lower()] = float(p[6])
    known = {r[0] for r in c.execute("select address from wallets")}
    now = time.time()
    new = [(a.lower(), "hf:reservoir", 0 if a.lower() in cands else 9, "new" if a.lower() in cands else "hf_screened", now) for a in allf.read_text().split() if a.lower() not in known and a.startswith("0x") and len(a) == 42]
    c.executemany("insert into wallets(address,sources,stage,status,updated) values(?,?,?,?,?)", new)
    for a, ts in cands.items():
        c.execute("update wallets set prio=max(coalesce(prio,0), ?), sources=case when instr(sources,'hf:reservoir')>0 then sources else sources||',hf:reservoir' end where address=?", (1e6 + ts * 1000, a))
        c.execute("update wallets set stage=0, status='new' where address=? and status='hf_screened'", (a,))
    c.commit()
    log.info("hf ingest: %d new wallets, %d candidates", len(new), len(cands))


def ingest(c) -> None:
    import httpx
    rows = httpx.get(config.LEADERBOARD_URL, timeout=90).json()["leaderboardRows"]
    pool = {r["address"] for r in S.filter_leaderboard(rows, config.REAL_MIN_EQUITY)}
    for r in rows:
        a = r["ethAddress"].lower(); add(c, a, "leaderboard")
        if a in pool:        # the leaderboard file already gives equity and month PnL (the basic screen), so these go straight to the fill-level checks, best month ROI first
            mo = dict(r.get("windowPerformances") or []).get("month", {})
            c.execute("update wallets set stage=2, status='B_pass', equity=?, pnl_month=?, roi=? where address=? and status in ('new', 'census_pool') and stage in (0, 9)",
                      (S._f(r.get("accountValue")), S._f(mo.get("pnl")), S._f(mo.get("roi")), a))
        else:
            eq = S._f(r.get("accountValue")); m = S._f(dict(r.get("windowPerformances") or []).get("month", {}).get("pnl"))
            c.execute("update wallets set stage=9, status=?, equity=?, pnl_month=? where address=? and stage=0", ("lb_basic_fail", eq, m, a))
    for fn, tag in (("trades_addrs.txt", "trades"), ("explorer_addrs.txt", "explorer")):
        f = U / fn
        if f.exists():
            for a in f.read_text().split():
                add(c, a, tag)
    for fn, tag in (("vault_depositors.txt", "vault_depositor"), ("extra_week.txt", "lb:week"), ("extra_alltime.txt", "lb:alltime"), ("hf_year_addrs.txt", "hf:reservoir"), ("hf_hub_addrs.txt", "hf:hub")):
        f = U / fn
        if f.exists():
            for a in f.read_text().split():
                add(c, a, tag)
    try:                                               # every vault leader in the public vault file (a leader is a trader with a public record)
        for v in httpx.get("https://stats-data.hyperliquid.xyz/Mainnet/vaults", timeout=90).json():
            add(c, v["summary"]["leader"], "vault_leader")
    except Exception as exc:  # noqa: BLE001
        log.warning("vault file: %s", exc)
    try:                                               # Hypurrscan public aliases (deployers, protocol and market-maker wallets, exchanges)
        for a in httpx.get("https://api.hypurrscan.io/globalAliases", timeout=60).json():
            add(c, a, "hypurrscan")
    except Exception as exc:  # noqa: BLE001
        log.warning("hypurrscan aliases: %s", exc)
    kf = ROOT / "data/kols.json"
    if kf.exists():
        for e in json.loads(kf.read_text())["entries"]:
            add(c, e["address"], "public_label")
    ingest_hf(c)
    cand = ROOT / "data/census_src/candidates.json"
    if cand.exists():
        for tag, d in json.loads(cand.read_text()).items():
            for a in d["addresses"]:
                add(c, a, tag)
    soc = U / "social.json"
    if soc.exists():
        for e in json.loads(soc.read_text()):
            add(c, e["address"], "social:" + e["platform"])
    sa = U / "social_addrs.txt"
    if sa.exists():
        for a in sa.read_text().split():
            add(c, a, "social:harvest")
    for tok in ("HYPE", "UBTC", "UETH", "USOL"):          # spot holders worth >= $2k (research/holders_source.py)
        f = U / f"holders_{tok}.txt"
        if f.exists():
            for a in f.read_text().split():
                add(c, a, "holders:" + tok)
    for fn, tag in (("large_trades.txt", "large_trades"), ("intake_addrs.txt", "intake")):
        f = U / fn
        if f.exists():
            for a in f.read_text().split():
                add(c, a, tag)
    pw = ROOT / "data/public_wallets.json"
    if pw.exists():
        try:
            for e in json.loads(pw.read_text()).get("rows") or []:
                add(c, e.get("address") or "", "public_wallet")
        except Exception as exc:  # noqa: BLE001
            log.warning("public_wallets: %s", exc)
    c.commit()
    # week / all-time profitable wallets (equity already >= the census floor in the list files) still get a fill-level check even if the month window was red
    for fn in ("extra_week.txt", "extra_alltime.txt"):
        f = U / fn
        if f.exists():
            for a in f.read_text().split():
                c.execute("update wallets set stage=2, status='B_pass', updated=? where address=? and status='lb_basic_fail' and coalesce(equity,0)>=?",
                          (time.time(), a.lower(), config.REAL_MIN_EQUITY))
    hs = U / "extra_hypesol.txt"
    if hs.exists():
        for a in hs.read_text().split():
            c.execute("update wallets set prio=max(coalesce(prio,0), ?) where address=? and status='B_pass'", (500000, a.lower()))
    c.commit()
    # leaderboard rows that are not in the pool but were found by another source are already decided by the leaderboard file (same basic screen)
    try:
        info = apply_active_prio(c)
        if not info.get("skipped"):
            log.info("prio: scored %s, promoted %s hf_screened into the official funnel", info.get("scored"), info.get("promoted_from_hf_screened"))
    except Exception as exc:  # noqa: BLE001
        log.warning("prio_active: %s", exc)
    try:                                               # order stage A by each source's measured yield of real traders (order only, no screen changes)
        from research.source_prio import apply_source_prio
        log.info("source_prio: raised %s", apply_source_prio(c).get("rows_raised"))
    except Exception as exc:  # noqa: BLE001
        log.warning("source_prio: %s", exc)


def requeue_stale(c, hours: float = 24.0) -> dict:
    """Send stale decisions back through the unchanged funnel. Rules are the same; only the data is refreshed.
      B_fail older than `hours`                                  -> stage 1 (portfolio read again)
      C_fail / probable / real_human older than `hours`, with a
        positive official month PnL or a verified label           -> stage 2 (fills and human checks again)
      A_tiny older than `hours` from a trade, leaderboard or holder source -> stage 0 (account value read again)
    A wallet that was verified keeps its label until the new C decision replaces it."""
    cut = time.time() - hours * 3600; out = {}
    out["B_fail"] = c.execute("update wallets set stage=1, status='A_pass' where status='B_fail' and updated<?", (cut,)).rowcount
    out["C_recheck"] = c.execute("update wallets set stage=2 where stage=10 and updated<? and (status in ('real_human','probable') or (status='C_fail' and coalesce(pnl_month,0)>0))", (cut,)).rowcount
    out["A_tiny"] = c.execute("""update wallets set stage=0, status='new' where status='A_tiny' and updated<? and
        (instr(sources,'trades')>0 or instr(sources,'leaderboard')>0 or instr(sources,'lb:')>0 or instr(sources,'holders:')>0 or instr(sources,'explorer')>0)""", (cut,)).rowcount
    c.commit(); meta_set(c, "requeue_last", time.time()); meta_set(c, "requeue_counts", json.dumps(out)); return out


def meta_set(c, k, v): c.execute("insert or replace into meta values(?,?)", (k, str(v))); c.commit()


async def stage_a(c, client, limit: int = 12000) -> None:
    todo = [r[0] for r in c.execute("select address from wallets where stage=0 order by (coalesce(prio,0) >= 2000000) desc, coalesce(pass_prio,0) desc, coalesce(prio,0) desc, length(sources)-length(replace(sources,',','')) desc limit ?", (limit,))]
    t0 = time.time(); n = 0
    for i in range(0, len(todo), CHUNK):
        batch = todo[i:i + CHUNK]
        async def one(a):
            try:
                cached = CH.get(a)
                if cached and "equity" in cached:
                    return a, float(cached["equity"]), True, None
                st = S.extract(await client.clearinghouse_state(a)); return a, st["equity"], True, st
            except Exception as exc:  # noqa: BLE001
                return a, None, False, None
        fresh = []
        for a, eq, ok, st in await asyncio.gather(*[one(a) for a in batch]):
            if not ok:
                continue
            if st is not None:
                fresh.append((a, st))
            if eq >= config.REAL_MIN_EQUITY:
                c.execute("update wallets set stage=1, equity=?, status='A_pass', updated=? where address=?", (eq, time.time(), a))
            else:
                c.execute("update wallets set stage=9, equity=?, status='A_tiny', updated=? where address=?", (eq, time.time(), a))
        if fresh:
            CH.put_many(fresh)
        c.commit(); n += len(batch)
        rate = n / max((time.time() - t0) / 60, 1e-9); meta_set(c, "rate_A_per_min", round(rate, 1)); log.info("A %d/%d  %.0f wallets/min", n, len(todo), rate)


async def stage_b(c, client, limit: int = 2000) -> None:
    todo = [r[0] for r in c.execute("select address from wallets where stage=1 order by (coalesce(prio,0) >= 2000000) desc, coalesce(pass_prio,0) desc, coalesce(prio,0) desc, length(sources)-length(replace(sources,',','')) desc, equity desc limit ?", (limit,))]
    t0 = time.time(); n = 0
    for i in range(0, len(todo), CHUNK):
        batch = todo[i:i + CHUNK]
        async def one(a):
            try:
                body = next((x[1] for x in await client.portfolio(a) if x[0] == "perpMonth"), {})
                ph = body.get("pnlHistory") or []; av = [float(x[1]) for x in body.get("accountValueHistory") or []]
                s = S.portfolio_summary([["perpMonth", body]]); mean = sum(av) / len(av) if av else 0
                pnl = float(ph[-1][1]) if ph else 0.0
                return a, pnl, s["flow_ratio"], mean, True
            except Exception:  # noqa: BLE001
                return a, 0, None, 0, False
        for a, pnl, flow, mean, ok in await asyncio.gather(*[one(a) for a in batch]):
            if not ok:
                continue
            good = pnl > config.MIN_MONTH_PNL          # deposits and withdrawals are no longer a kill switch: the scored model discounts the quality instead
            c.execute("update wallets set stage=?, pnl_month=?, flow=?, mean_av=?, roi=?, status=?, updated=? where address=?",
                      (2 if good else 9, pnl, flow, mean, (pnl / mean) if mean > 0 else None, "B_pass" if good else "B_fail", time.time(), a))
        c.commit(); n += len(batch)
        rate = n / max((time.time() - t0) / 60, 1e-9); meta_set(c, "rate_B_per_min", round(rate, 1)); log.info("B %d/%d  %.0f wallets/min", n, len(todo), rate)


async def stage_c(c, client, limit: int = 3000, positive_pnl: bool | None = None) -> None:
    config.DATA_DIR = U / "state"; config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.QUALITY_JSON = config.DATA_DIR / "quality.json"; config.QUALITY_MAX_REFRESH = 10**9
    qj = config.QUALITY_JSON                      # seed with fill statistics the census already fetched (same 30-day window); fresh entries are not fetched again
    cur = json.loads(qj.read_text()) if qj.exists() else {}
    for d in ("census_work", "census_work_extra"):
        f = ROOT / f"data/{d}/quality.json"
        if f.exists():
            for a, v in json.loads(f.read_text()).items():
                if a not in cur: cur[a] = v
    qj.write_text(json.dumps(cur, separators=(",", ":")))
    pfl = {}
    for d in ("census_work", "census_work_extra"):
        f = ROOT / f"data/{d}/portfolio.json"
        if f.exists(): pfl.update(json.loads(f.read_text()))
    where = "where stage=2" + (" and coalesce(pnl_month,0)>0" if positive_pnl else "")
    todo = [(a, eq, pnl, flow if flow is not None else (pfl.get(a) or {}).get("flow")) for a, eq, pnl, flow in c.execute(
        "select address,equity,pnl_month,flow from wallets " + where + " order by coalesce(pass_prio,0) desc, coalesce(prio, 0) desc, roi desc limit ?", (limit,))]
    todo.sort(key=lambda r: (r[0] not in cur, float(r[2] or 0) <= 0))  # cached fills first, then official positive month PnL, then the rest
    ctxs = await client.meta_and_asset_ctxs()
    uni = [a["name"] for a in ctxs[0]["universe"]]
    marks = {k: S._f(ctxs[1][uni.index(k)].get("markPx")) for k in config.ASSETS}
    t0 = time.time(); n = 0
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]; now_ms = int(time.time() * 1000)
        async def st(row):
            a, eq, pnl, flow = row
            try:
                cached = CH.get(a)
                if cached and "equity" in cached:
                    body = {**cached, "perp_month_pnl": pnl, "flow_ratio": flow, "ok": True, "address": a}
                    return body, None
                extracted = S.extract(await client.clearinghouse_state(a))
                return {"address": a, **extracted, "perp_month_pnl": pnl, "flow_ratio": flow, "ok": True}, extracted
            except Exception:  # noqa: BLE001
                return {"address": a, "ok": False, "pos": {}}, None
        got = await asyncio.gather(*[st(r) for r in batch])
        obs = [o for o, _ in got if o["ok"]]
        CH.put_many([(o["address"], st) for o, st in got if o.get("ok") and st is not None])
        qc = await S.refresh_quality(client, obs, now_ms); v = S.judge_wallets(obs, qc, marks)
        for o in obs:
            a = o["address"]; x = v[a]; q = qc.get(a) or {}
            ex = {"hedged": Q.hedged_now({k: z["szi"] for k, z in o["pos"].items()}, marks) or Q.delta_neutral(o.get("ntls") or [])}
            m = NM.judge(q["stats"], q.get("maker"), q.get("human"), o.get("flow_ratio"), ex, o.get("perp_month_pnl")) if q.get("stats") else {"ok": False, "reason": "unscreened", "human_prob": None, "quality": None}
            status = "real_human" if x["hok"] else ("probable" if m["ok"] else "C_fail")
            c.execute("update wallets set stage=10, hok=?, hscore=?, hreason=?, pnl30d=?, status=?, hp=?, q=?, nreason=?, updated=? where address=?",
                      (int(x["hok"]), x["hscore"], None if x["hok"] else x["hreason"], q.get("stats", {}).get("total"), status, m["human_prob"], m["quality"], m["reason"], time.time(), a))
        c.commit(); n += len(batch)
        rate = n / max((time.time() - t0) / 60, 1e-9); meta_set(c, "rate_C_per_min", round(rate, 1)); log.info("C %d/%d  %.1f wallets/min", n, len(todo), rate)


def stats(c) -> dict:
    q = lambda s: c.execute(s).fetchone()[0]
    out = {"total": q("select count(*) from wallets"), "by_status": dict(c.execute("select status,count(*) from wallets group by status").fetchall()),
           "by_source": {}, "real_humans": q("select count(*) from wallets where status in ('real_human','probable')"), "verified_strict": q("select count(*) from wallets where status='real_human'"),
           "meta": dict(c.execute("select k,v from meta").fetchall()), "updated_unix": time.time()}
    cnt: dict[str, int] = {}
    for (s,) in c.execute("select sources from wallets"):
        for t in set(s.split(",")):
            cnt[t] = cnt.get(t, 0) + 1
    out["by_source"] = dict(sorted(cnt.items(), key=lambda kv: -kv[1]))
    return out


async def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    c = db(); ingest(c); log.info("ingested: %s", stats(c)["total"])
    async with HyperliquidClient() as client:
        client.bucket = WeightBucket(capacity=PER_MIN, refill_per_minute=PER_MIN)
        client._sem = asyncio.Semaphore(CONC)  # cap remains the 950/min weight budget; 6 in-flight was leaving that budget idle on cheap stage A
        while True:
            try:
                proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "research.bulkscan", "--write-db", cwd=str(ROOT), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                await proc.wait()                                                       # bulk pass over the leaderboard file: refreshes the queue priority, no API calls
                if time.time() - float(dict(c.execute("select k,v from meta").fetchall()).get("hf_last", 0)) > 86400:       # once a day: newest public fill files, 30-day window
                    p2 = await asyncio.create_subprocess_exec(sys.executable, "-m", "research.bulkscan_hf", "--days", "30", cwd=str(ROOT), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                    await p2.wait(); meta_set(c, "hf_last", time.time())
                ingest_hf(c)                                                            # re-assert the Hugging Face candidates' priority after the leaderboard pass
                last_seed = float(dict(c.execute("select k,v from meta").fetchall()).get("hf_seed_last", 0) or 0)
                if time.time() - last_seed > 12 * 3600:
                    p3 = await asyncio.create_subprocess_exec(sys.executable, "-m", "research.hf_seed", cwd=str(ROOT), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                    await p3.wait(); meta_set(c, "hf_seed_last", time.time())
            except Exception as exc:  # noqa: BLE001
                log.warning("bulkscan: %s", exc)
            # hf_seed at most once per 12 hours: most wallets waiting at C have no fills in the
            # published 30-day files (the archive ends 17 Nov 2026). Cached quality is reused in C.
            try:
                info = apply_pass_prio(c)
                log.info("pass_prio: scored %s at C, %s at A/B", info.get("stage2"), info.get("stage0_or_1"))
            except Exception as exc:  # noqa: BLE001
                log.warning("pass_prio: %s", exc)
            # Official rules are unchanged. Spend C budget first on wallets with a positive
            # official month PnL (historically ~10x the pass rate of a red month). Then A and B
            # so new positive-PnL wallets are created, then a short drip of the red-month backlog.
            await stage_c(c, client, 2000, positive_pnl=True)
            await stage_b(c, client, 800)
            await stage_a(c, client, 4000)
            await stage_b(c, client, 800)  # the A batch above just created A_pass wallets; screen them now, do not leave them until the next loop
            await stage_c(c, client, 400)  # keep the remaining B_pass moving, without a 40-minute red-month C blocking A
            (U / "fastscan_stats.json").write_text(json.dumps(stats(c), indent=1))
            n_ver = c.execute("select count(*) from wallets where status='real_human'").fetchone()[0]       # new verified wallets go straight into the backtest herds (research/fastbt.py reads this table)
            if n_ver - int(float(dict(c.execute("select k,v from meta").fetchall()).get("fastbt_n", 0))) >= 25 and not (U / ".fastbt.lock").exists():
                (U / ".fastbt.lock").write_text(str(time.time()))
                subprocess.Popen(f"{sys.executable} -m research.fastbt --refresh > /tmp/fastbt_auto.log 2>&1; {sys.executable} -m research.fastbt_ideas --fetch >> /tmp/fastbt_auto.log 2>&1; {sys.executable} -m research.fastbt_ideas >> /tmp/fastbt_auto.log 2>&1; rm -f {U}/.fastbt.lock", shell=True, cwd=str(ROOT), start_new_session=True)
                meta_set(c, "fastbt_n", n_ver)
            if c.execute("select count(*) from wallets where stage in (0,1,2)").fetchone()[0] == 0:
                await asyncio.sleep(600)
            ingest(c)         # pick up new trade-feed addresses and social finds, then go again


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run": asyncio.run(run())
    elif cmd == "ingest": c = db(); ingest(c); print(json.dumps(stats(c), indent=1))
    elif cmd == "requeue": c = db(); print(json.dumps(requeue_stale(c, float(sys.argv[2]) if len(sys.argv) > 2 else 24.0)))
    else:
        s = stats(db()); (U / "fastscan_stats.json").write_text(json.dumps(s, indent=1)); print(json.dumps(s, indent=1))
