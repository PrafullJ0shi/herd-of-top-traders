"""Run a source-refresh module with every Hyperliquid info POST paced to a weight budget (default 700/min, info calls
counted as weight 20), so it stays well under the ~1,200 weight/min IP limit while other collectors run.
Run: .venv/bin/python -m research.paced_run research.widen_sources [--per-min 700]"""
from __future__ import annotations
import runpy, sys, threading, time
import httpx

PER_MIN = float(sys.argv[sys.argv.index("--per-min") + 1]) if "--per-min" in sys.argv else 700.0
W = 20.0; _lock = threading.Lock(); _next = [time.time()]
_orig = httpx.post; _orig_c = httpx.Client.post


def _wait(url):
    if "hyperliquid.xyz/info" not in str(url): return
    with _lock:
        now = time.time(); t = max(now, _next[0]); _next[0] = t + W * 60.0 / PER_MIN
    if t > now: time.sleep(t - now)


def post(url, *a, **k): _wait(url); return _orig(url, *a, **k)
def cpost(self, url, *a, **k): _wait(url); return _orig_c(self, url, *a, **k)
httpx.post = post; httpx.Client.post = cpost

if __name__ == "__main__":
    mod = sys.argv[1]; sys.argv = [mod] + [x for x in sys.argv[2:] if x != "--per-min" and x != str(PER_MIN) and not x.replace(".", "").isdigit()]
    runpy.run_module(mod, run_name="__main__")
