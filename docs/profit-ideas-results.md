# Profitability-idea tests (preregistered)

Run at 30 Nov 2026, 16:20 IST (UTC+5:30). Preregistration: `docs/profit-ideas-prereg.md` (locked 30 Nov 2026, 16:20 IST, before this run). Costs, slippage and funding are on. One call per coin per UTC day, live-call execution spec. No edge is claimed unless a variant meets the pass rule on FRESH.

PF-1 and PF-2 feature tags use period A only (19 Oct–2 Nov). The member pool is today's verified and probable set, chosen with the whole 19 Oct–17 Nov window in view, so IS and OOS carry membership look-ahead. FRESH (after the public fill files, positions from the API) is the only clean segment and is the only segment that can pass. PF-2 leverage uses an end-of-A equity proxy that starts from today's account value and subtracts later fill-file PnL; it assumes no deposits or withdrawals after period A.

Tagged on period A (19 Oct–2 Nov 2026): PF-1 early-and-consistently-right 45 of 977; PF-2 maker-heavy modest-leverage winners 33 of 977. PF-3 uses the current verified herd (328 wallets) on SOL only.

| Variant | Segment | Signals | Filled | Void% | Win% | Mean $ | Total $ | Gross $ | t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PF-1 | IS | 2 | 2 | 0% | 50% | 1.233 | 2.47 | 2.73 |  |
| PF-1 | OOS | 1 | 1 | 0% | 0% | -2.060 | -2.06 | -2.00 |  |
| PF-1 | FRESH | 1 | 1 | 0% | 0% | -2.058 | -2.06 | -2.00 |  |
| PF-2 | IS | 3 | 3 | 0% | 33% | -0.859 | -2.58 | -2.48 | -0.72 |
| PF-2 | OOS | 10 | 10 | 0% | 60% | 0.847 | 8.47 | 8.96 | 1.17 |
| PF-2 | FRESH | 0 | 0 |  |  |  | 0.00 | 0.00 |  |
| PF-3 | IS | 0 | 0 |  |  |  | 0.00 | 0.00 |  |
| PF-3 | OOS | 0 | 0 |  |  |  | 0.00 | 0.00 |  |
| PF-3 | FRESH | 0 | 0 |  |  |  | 0.00 | 0.00 |  |

Reality check (White; family of the three variants; HYPE and SOL added on the same day):

```
{
 "IS": {
  "p": 0.3887,
  "best_mean_usd_per_day": 0.164,
  "n_days": 15,
  "variants": 3,
  "best_variant": "PF-1"
 },
 "OOS": {
  "p": 0.1376,
  "best_mean_usd_per_day": 0.565,
  "n_days": 15,
  "variants": 3,
  "best_variant": "PF-2"
 },
 "FRESH": {
  "p": 1.0,
  "best_mean_usd_per_day": 0.0,
  "n_days": 13,
  "variants": 3,
  "best_variant": "PF-2"
 }
}
```

**Verdict:** EDGE NOT SHOWN: no variant meets the preregistered FRESH pass rule (positive mean after costs, at least 15 fills, latest third positive, and family reality-check p below 0.05). OOS is reported but is not enough to claim an edge.

Failure of the pass rule means the idea is not added as a paper rule. Earlier failed tests stay failed. The early-and-consistently-right tag is still not an insider label.

- **PF-1:** insufficient FRESH fills (need 15)
- **PF-2:** insufficient FRESH fills (need 15)
- **PF-3:** insufficient FRESH fills (need 15)
