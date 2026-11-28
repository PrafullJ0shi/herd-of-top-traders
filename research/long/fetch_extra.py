"""4h candles and funding for extra Hyperliquid perps, to test the frozen rules on coins they were never tuned on."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fetch_long as F
EXTRA = ["XRP", "DOGE", "AVAX", "LINK", "ARB", "SUI", "BNB", "ADA", "AAVE", "LTC", "OP", "NEAR", "APT", "INJ", "TIA", "WLD"]
for c in EXTRA:
    try:
        if (F.RAW / f"{c}_4h.json").exists(): continue
        cs = F.candles(c, "4h")
        if len(cs) < 600: print(c, "too short", len(cs)); continue
        fu = F.funding(c)
        json.dump(cs, open(F.RAW / f"{c}_4h.json", "w")); json.dump(fu, open(F.RAW / f"{c}_funding.json", "w")); print(c, len(cs), len(fu), flush=True)
    except Exception as e:
        print(c, "failed", e, flush=True)
