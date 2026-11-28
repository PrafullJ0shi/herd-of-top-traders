"""Cross-check of the candle and fee maths against backtesting.py (AGPL-3.0, used here only as a dev-time check; it is NOT part of this repo or the site).
Rule: always in the market, long when EMA10 > EMA30 of 1h closes else short, flip at the next bar's open, taker fee 0.045% per side, no stops, 1x.
Both implementations see the same 1h bars built from the same 15m candles."""
import json, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "backtest")); sys.path.insert(0, str(ROOT / "research" / "v2")); sys.path.insert(0, str(ROOT))
import engine as E
import signals as SG
from backtesting import Backtest, Strategy
from backtesting.lib import crossover
FEE = 0.00045


def mine(bars):
    c, o = bars["c"], bars["o"]
    e10, e30 = SG.ema(c, 10), SG.ema(c, 30)
    pos = np.where(e10 > e30, 1, -1)
    eq, last = 1.0, 0
    for i in range(30, len(c) - 1):
        d = pos[i]                       # decided at close of bar i, executed at open of bar i+1
        # mark-to-market over bar i+1 from its open to its close
        if d != last:
            eq *= 1 - FEE * (1 if last == 0 else 2)    # close old (fee) and open new (fee)
            last = d
        eq *= 1 + d * (c[i + 1] / o[i + 1] - 1)
        if i + 1 < len(c) - 1 and pos[i + 1] != d:
            pass
    return eq


def main():
    mk, raw = E.load_market()
    out = {}
    for coin, m in mk.items():
        b = E.tf_bars(m, "1h")
        df = pd.DataFrame({"Open": b["o"], "High": b["h"], "Low": b["l"], "Close": b["c"]}, index=pd.to_datetime(b["t"], unit="ms"))
        class X(Strategy):
            def init(self):
                c = pd.Series(self.data.Close)
                self.e10 = self.I(lambda s: pd.Series(s).ewm(span=10, adjust=False).mean(), self.data.Close)
                self.e30 = self.I(lambda s: pd.Series(s).ewm(span=30, adjust=False).mean(), self.data.Close)
            def next(self):
                if len(self.data) <= 31: return
                if self.e10[-1] > self.e30[-1]:
                    if not self.position.is_long:
                        self.position.close(); self.buy(size=0.99)
                else:
                    if not self.position.is_short:
                        self.position.close(); self.sell(size=0.99)
        bt = Backtest(df, X, cash=100_000, commission=FEE, trade_on_close=False, exclusive_orders=True, finalize_trades=True)
        r = bt.run()
        theirs = float(r["Equity Final [$]"]) / 100_000
        out[coin] = {"my_multiple": mine(b), "backtesting_py_multiple": theirs, "bars": len(b["c"])}
    print(json.dumps(out, indent=1))
    (Path(__file__).resolve().parent / "crosscheck.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
