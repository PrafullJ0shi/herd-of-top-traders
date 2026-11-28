"""Rebuild /tmp/lab_cache.pkl (all five herds, quality-only votes) from research/backtest/raw. Then run run_edge.py, variants.py, report_variants.py, build_edge_json.py."""
import pickle, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab as LB
t = time.time(); L = LB.Lab(); d = {}
d["sc"] = L.screen_table(); d["hc"] = L.herd("clean", d["sc"]); d["hr"] = L.herd("raw")
d["hrr"] = L.herd("roi_raw"); d["hrc"] = L.herd("roi_clean", d["sc"]); d["hl"] = L.herd("real", d["sc"])
pickle.dump(d, open("/tmp/lab_cache.pkl", "wb")); print("cache done", round(time.time() - t), "s")
