"""Check that the frozen lists of the forward tests are unchanged and print what is being collected (counts only, no results).
Run:  .venv/bin/python -m research.forward_guard
"""
from __future__ import annotations
import hashlib, json, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def sha(o) -> str: return hashlib.sha256(json.dumps(o).encode()).hexdigest()


def main() -> dict:
    out = {}
    f = ROOT / "data/skill_forward/frozen.json"
    if f.exists():
        d = json.loads(f.read_text()); out["skill_forward_frozen_ok"] = hashlib.sha256(json.dumps(d["groups"], sort_keys=True).encode()).hexdigest() == d["sha256"]
        b = ROOT / "data/skill_forward/baseline.json"; out["skill_forward_baseline_reads"] = len(json.loads(b.read_text())) if b.exists() else 0
    f = ROOT / "data/copy_forward/frozen.json"
    if f.exists():
        d = json.loads(f.read_text()); out["copy_forward_frozen_ok"] = sha(d["wallets"]) == d["sha256"]; out["copy_forward_wallets"] = d["n"]
    m = ROOT / "data/meter_v3/readings.jsonl"
    if m.exists(): out["meter_v3_readings"] = sum(1 for _ in m.open())
    ps = subprocess.run(["pgrep", "-af", "research.|scripts/"], capture_output=True, text=True).stdout
    out["running"] = {k: (k in ps) for k in ("scripts/box_loop.sh", "scripts/signals_loop.sh", "scripts/census_publish.sh", "scripts/xex_loop.sh", "research.fastscan run", "research.ofx_collector", "research.feat_collector", "research.xex_collector", "research.universe.collector", "research.skill_forward --baseline")}
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
