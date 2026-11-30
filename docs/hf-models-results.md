# Hugging Face model tests (preregistered)

Run at 30 Nov 2026, 16:32 IST (UTC+5:30). Preregistration: `docs/hf-models-prereg.md` (locked 30 Nov 2026, 16:25 IST, before this run). Official checkpoints: `google/timesfm-2.5-200m-pytorch` and `amazon/chronos-2`, used zero-shot. TabPFN was not importable and was skipped, as preregistered. Costs, slippage and funding are on. No edge is claimed unless a variant meets the pass rule on FRESH.

TimesFM and Chronos-2 are used zero-shot; the context at each decision is only past 1-hour closes. TabPFN, when run, is fit on period A only. Verified-herd features used by TabPFN come from today's verified set, so OOS still carries membership look-ahead. FRESH is the only clean segment and the only segment that can pass. Moirai was not in the environment and was not added after the fact.

| Variant | Segment | Signals | Filled | Void% | Win% | Mean $ | Total $ | Gross $ | t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HF-TS-1 | IS | 4 | 4 | 0% | 25% | -1.011 | -4.05 | -3.81 | -1.66 |
| HF-TS-1 | OOS | 3 | 3 | 0% | 67% | -0.501 | -1.50 | -1.35 | -0.63 |
| HF-TS-1 | FRESH | 1 | 1 | 0% | 0% | -1.030 | -1.03 | -0.97 |  |
| HF-TS-2 | IS | 1 | 1 | 0% | 0% | -0.477 | -0.48 | -0.43 |  |
| HF-TS-2 | OOS | 1 | 1 | 0% | 0% | -1.353 | -1.35 | -1.32 |  |
| HF-TS-2 | FRESH | 5 | 4 | 20% | 50% | 0.509 | 2.04 | 2.19 | 0.70 |

Reality check (White; family of the run variants; HYPE and SOL added on the same day):

```
{
 "IS": {
  "p": 0.9908,
  "best_mean_usd_per_day": -0.032,
  "n_days": 15,
  "variants": 2,
  "best_variant": "HF-TS-2"
 },
 "OOS": {
  "p": 0.7512,
  "best_mean_usd_per_day": -0.09,
  "n_days": 15,
  "variants": 2,
  "best_variant": "HF-TS-2"
 },
 "FRESH": {
  "p": 0.0812,
  "best_mean_usd_per_day": 0.157,
  "n_days": 13,
  "variants": 2,
  "best_variant": "HF-TS-2"
 }
}
```

**Verdict:** EDGE NOT SHOWN: no variant meets the preregistered FRESH pass rule (positive mean after costs, at least 15 fills, latest third positive, and family reality-check p below 0.05). OOS is reported but is not enough to claim an edge.

- **HF-TS-1:** insufficient FRESH fills (need 15)
- **HF-TS-2:** insufficient FRESH fills (need 15)
- **HF-TAB-1:** skipped: TabPFN 10 is importable but requires a one-time license acceptance to download weights; that acceptance is not available in this environment. The family reality check uses TimesFM and Chronos-2 only.

