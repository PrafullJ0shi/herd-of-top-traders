"""entry_copy floor replay on the stored signal log. Paper / untested, not advice.

Floor, fixed before looking at outcomes:
  1. combined fresh notional of the same-side entries in the 60 min before the alert >= $100k
  2. at least one of those entries is by a persistent or verified wallet
  3. the stable meter label for that coin at the alert time does not point the other way
     (BUY vs SHORT, SELL vs LONG). NEUTRAL or unknown = no conflict.
"""
import json, pickle, re, sys, bisect
sys.path.insert(0, '/workspace/herd-of-top-traders')
import research.label_stability as LS
FLOOR_USD = 100_000
ROOT = '/workspace/herd-of-top-traders/'
sl = json.load(open(ROOT + 'data/signal_log.json'))['rows']
fe = [x for x in sl if x['type'] == 'fresh_entry']; ec = [x for x in sl if x['type'] == 'entry_copy']
rx = re.compile(r'entry: (\S+) \((\w+)\) opened \$([\d.]+)([kM]?) ')
fes = []
for f in fe:
    m = rx.search(f['reason'])
    fes.append(dict(t=f['t_ms'], coin=f['coin'], side=f['side'], who=m.group(1), tier=m.group(2), usd=float(m.group(3)) * (1e3 if m.group(4) == 'k' else 1e6 if m.group(4) == 'M' else 1)))
hist = json.load(open('/workspace/herd-signal-quality/meter_hist/scores.json'))
stable = {}
for c in ('HYPE', 'SOL'):
    h = [r for r in hist if c in r and r[c]['score'] is not None]
    ts = [int(r['built'] * 1000) for r in h]; sc = [r[c]['score'] for r in h]
    stable[c] = (ts, LS.replay(sc, ts), [r[c]['label'] for r in h])
def at(c, t):
    ts, st, raw = stable[c]; i = bisect.bisect_right(ts, t) - 1
    return (st[i], raw[i]) if i >= 0 else (None, None)
opp = {'BUY': 'SHORT', 'SELL': 'LONG'}
rows = []
for x in ec:
    t = x['t_ms']; seen = {}
    for f in fes:
        if f['coin'] == x['coin'] and f['side'] == x['side'] and t - 60 * 60000 <= f['t'] <= t + 5 * 60000: seen[f['who']] = f
    tot = sum(f['usd'] for f in seen.values()); nq = sum(1 for f in seen.values() if f['tier'] in ('persistent', 'verified'))
    st, raw = at(x['coin'], t)
    conflict = st is not None and opp.get(st) == x['side']
    agree = st is not None and ((st == 'BUY' and x['side'] == 'LONG') or (st == 'SELL' and x['side'] == 'SHORT'))
    rows.append(dict(t=t, coin=x['coin'], side=x['side'], usd=tot, nq=nq, stable=st, raw=raw, conflict=conflict, agree=agree,
                     size_ok=tot >= FLOOR_USD, tier_ok=nq >= 1,
                     o4=(x.get('out_4h') or {}).get('right'), r4=(x.get('out_4h') or {}).get('ret_pct'),
                     o24=(x.get('out_24h') or {}).get('right'), r24=(x.get('out_24h') or {}).get('ret_pct')))
def summ(rs):
    o = {'alerts': len(rs)}
    for h in ('4', '24'):
        v = [r for r in rs if r['o' + h] is not None]
        o[h + 'h_scored'] = len(v); o[h + 'h_hit'] = round(sum(r['o' + h] for r in v) / len(v), 3) if v else None
        o[h + 'h_mean_ret_pct'] = round(sum(r['r' + h] for r in v) / len(v), 3) if v else None
    return o
res = {
    'before_all': summ(rows),
    'size_floor_only': summ([r for r in rows if r['size_ok']]),
    'tier_only': summ([r for r in rows if r['tier_ok']]),
    'no_conflict_only': summ([r for r in rows if not r['conflict']]),
    'after_floor': summ([r for r in rows if r['size_ok'] and r['tier_ok'] and not r['conflict']]),
    'after_floor_and_agrees': summ([r for r in rows if r['size_ok'] and r['tier_ok'] and r['agree']]),
}
import collections
res['stable_at_alert'] = dict(collections.Counter(f"{r['stable']} vs {r['side']}" for r in rows))
res['stable_unknown'] = sum(1 for r in rows if r['stable'] is None)
res['rule'] = {'floor_usd': FLOOR_USD, 'min_persistent_or_verified': 1, 'direction': 'stable label must not conflict'}
res['label'] = 'paper / untested, not advice'
json.dump(res, open(ROOT + 'data/entry_copy_floor_replay.json', 'w'), indent=1)
print(json.dumps(res, indent=1))
