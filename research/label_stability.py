"""Label stability for the meter: a debounced, hysteresis label that sits beside the raw BUY / SELL / NEUTRAL label.

The raw label (research/meter.py label()) flips whenever the score crosses +-30, so a score hovering near 30 gives
SELL, NEUTRAL, SELL ... within hours. This module adds two rules, fixed before the replay was run (docs/label-stability.md):

  enter  the score stays beyond +-30 on the same side for at least 60 minutes of consecutive reads
  leave  only when the score is back inside +-15 (a 15 point band), not when it dips under 30

It does not change the raw score, the raw label, the preregistered scorecard or the public site. Paper / untested, not advice.
"""
from __future__ import annotations

ENTER, EXIT, CONFIRM_MS = 30.0, 15.0, 60 * 60 * 1000


def fresh_state() -> dict:
    return {"label": "NEUTRAL", "since_ms": None, "pending": None, "pending_since_ms": None}


def step(state: dict, score: float | None, t_ms: int, enter: float = ENTER, exit_: float = EXIT, confirm_ms: int = CONFIRM_MS) -> dict:
    """Advance one reading. Returns the new state; state['changed'] is True when the stable label changed on this read."""
    s = dict(state or fresh_state()); s["changed"] = False
    if score is None:
        return s
    want = "BUY" if score >= enter else "SELL" if score <= -enter else None
    if s["label"] == "NEUTRAL":
        if want is None:
            s["pending"] = None; s["pending_since_ms"] = None
        else:
            if s.get("pending") != want:
                s["pending"] = want; s["pending_since_ms"] = t_ms
            if t_ms - s["pending_since_ms"] >= confirm_ms:
                s.update(label=want, since_ms=t_ms, pending=None, pending_since_ms=None, changed=True)
    else:
        inside = (s["label"] == "BUY" and score < exit_) or (s["label"] == "SELL" and score > -exit_)
        if inside:
            s.update(label="NEUTRAL", since_ms=t_ms, pending=None, pending_since_ms=None, changed=True)
    return s


def replay(scores, times_ms, **kw):
    """Labels for a whole series, using the same step() as the live meter."""
    st = fresh_state(); out = []
    for x, t in zip(scores, times_ms):
        st = step(st, None if x is None else float(x), int(t), **kw); out.append(st["label"])
    return out
