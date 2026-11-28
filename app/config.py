"""Tunable constants. Every number the site quotes traces back to this file."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
SITE_DIR = ROOT / "site"
SITE_DATA_DIR = SITE_DIR / "data"
COHORT_JSON = DATA_DIR / "cohort.json"
SIGNAL_JSON = DATA_DIR / "herd.json"
SITE_SIGNAL_JSON = SITE_DATA_DIR / "herd.json"
HISTORY_JSON = DATA_DIR / "history.json"
SITE_HISTORY_JSON = SITE_DATA_DIR / "history.json"
LEADERBOARD_CACHE = CACHE_DIR / "leaderboard.json"

LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
INFO_URL = "https://api.hyperliquid.xyz/info"
USER_AGENT = "herd-of-top-traders/0.1 (+https://github.com/PrafullJ0shi/herd-of-top-traders)"

ASSETS = ("HYPE", "SOL")
# Look-back windows for "what is the herd doing". 4h is the maximum.
WINDOWS_MIN = (30, 60, 240)

# Cohort filters (same family as the BTC plate)
MIN_EQUITY = 10_000.0
REAL_MIN_EQUITY = 2_000.0       # equity floor of the wide real-trader / human search only (the PnL and ROI top-500 sets keep MIN_EQUITY)
MIN_MONTH_PNL = 0.0
MAX_TURNOVER = 100.0
import os as _os
TOP_N = int(_os.environ.get("HERD_TOP_N", "500"))          # env overrides are for local smoke tests only
CANDIDATE_POOL = int(_os.environ.get("HERD_POOL", "700"))

# Weights (same as the BTC plate)
EQUITY_FULL_WEIGHT = 100_000.0
CONVICTION_CAP = 3.0

# Verdict thresholds (same as the BTC plate)
P_LONG_THRESHOLD = 0.60
P_SHORT_THRESHOLD = 0.40
BOOTSTRAP_N = 3000
BOOTSTRAP_SEED = 42
CI_LEVEL = 0.95

# Rate limits (official info API, per IP)
WEIGHT_CAPACITY = 1200
WEIGHT_REFILL_PER_MINUTE = 1200
WEIGHT_CLEARINGHOUSE = 2
WEIGHT_ALL_MIDS = 2
WEIGHT_PORTFOLIO = 20
WEIGHT_META_AND_CTXS = 20
WEIGHT_CANDLES = 20
WEIGHT_FUNDING = 20
WEIGHT_FILLS = 20
MAX_CONCURRENCY = 6
HTTP_TIMEOUT = 60.0
RETRY_STATUS = (429, 500, 502, 503, 504)
MAX_RETRIES = 6

# Refresh policy
COHORT_TTL_SEC = 6 * 60 * 60  # the portfolio re-rank is the expensive part
HISTORY_MAX_POINTS = 1440     # 30 days of half-hourly rows

# Wallet-quality screen (see app/quality.py)
QUALITY_JSON = DATA_DIR / "quality.json"
SITE_QUALITY_JSON = SITE_DATA_DIR / "quality.json"
QUALITY_TTL_SEC = 12 * 60 * 60     # a wallet's verdict is reused for this long
QUALITY_MAX_REFRESH = int(_os.environ.get("HERD_QUALITY_MAX", "200"))         # at most this many wallets are re-fetched per half-hourly pass
QUALITY_WINDOW_DAYS = 30           # live screen looks at the last 30 days (swing traders close too few trades in 7)
QUALITY_PAGES = 1                  # one page of 2,000 fills from the last 7 days; more than that is a market-maker pace anyway
MIN_VOTERS_LIVE = 8   # below this the call is NOBODYS HOME (applies to the quality-screened herd)
