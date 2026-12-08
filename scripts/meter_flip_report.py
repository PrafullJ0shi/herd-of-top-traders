"""Meter flips for the herd-signal-alerts routine: every raw label flip, with the stable (debounced) label beside it.

  python scripts/meter_flip_report.py          print flips logged since the last run (research/meter.py appends them to data/meter_label_log.jsonl), then the current reading
  python scripts/meter_flip_report.py --all    print the whole log
Prints nothing but the current-reading line when there is no new flip. Paper / untested, not advice.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data/meter_label_log.jsonl"; CURSOR = ROOT / "data/meter_flip_report_state.json"; METER = ROOT / "data/meter.json"


def plan_txt(p):
    if not p: return "no plan (NEUTRAL)"
    return f"plan {p['side']}: entry {p['entry']}, stop {p['stop']}, TP1 {p['tp1']}, TP2 {p['tp2']} (half off at TP1, then stop to entry)"


def main():
    rows = [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()] if LOG.exists() else []
    cur = json.loads(CURSOR.read_text()) if CURSOR.exists() else {"reported": 0}
    start = 0 if "--all" in sys.argv else int(cur.get("reported", 0))
    new = rows[start:]
    out = []
    for r in new:
        kind = "RAW meter flip" if r.get("kind", "stable") == "raw" else "STABLE label flip"
        frm = f" from {r['from']}" if r.get("from") else ""
        out.append(f"{r.get('time_ist', '')} {r['coin']} {kind}{frm} to {r['to']} (score {r['score']}; raw {r.get('raw_label')}, stable {r.get('stable_label')}); {plan_txt(r.get('plan'))}")
    m = json.loads(METER.read_text())
    now = "; ".join(f"{c} score {r['score']}, raw {r['label']}, stable {r.get('stable_label')}" + (f" (pending {r['stable_pending']})" if r.get("stable_pending") else "")
                    for c, r in m["coins"].items())
    if out: print("paper / untested, not advice")
    for l in out: print(l)
    print(f"Now ({m['built_at_ist']}): {now}")
    if "--all" not in sys.argv:
        CURSOR.write_text(json.dumps({"reported": len(rows)}))


if __name__ == "__main__":
    main()
