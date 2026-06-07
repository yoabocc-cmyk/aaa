import numpy as np
import pandas as pd
from factors.base import Factor


class Volatility20D(Factor):
    name = "volatility_20d"
    description = "20日历史波动率（年化，取负值：低波动=高分）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 21:
            return pd.Series(dtype=float)
        ret = close.pct_change(fill_method=None).iloc[-20:]
        vol = ret.std() * (252 ** 0.5)
        return -vol  # Invert: lower volatility → higher score


class ATR14Ratio(Factor):
    name = "atr_14_ratio"
    description = "14日ATR相对价格的比率（取负值：低ATR=低波动=高分）"
    lookback = 20

    def score(self, matrices: dict) -> pd.Series:
        high = matrices.get("high_price")
        low = matrices.get("low_price")
        close = matrices.get("close_price")
        if high is None or low is None or close is None or len(close) < 15:
            return pd.Series(dtype=float)
        prev_close = close.shift(1)
        tr = np.maximum(
            high - low,
            np.maximum((high - prev_close).abs(), (low - prev_close).abs()),
        )
        atr = pd.DataFrame(tr).iloc[-14:].mean()
        cur_price = close.iloc[-1]
        return -(atr / cur_price.where(cur_price > 0, other=np.nan))


class VolatilityContraction(Factor):
    name = "volatility_contraction"
    description = "波动率收缩：近5日波动 / 近20日波动（取负：波动收窄=蓄势待发）"
    lookback = 30

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 25:
            return pd.Series(dtype=float)
        ret = close.pct_change(fill_method=None)
        vol5 = ret.iloc[-5:].std()
        vol20 = ret.iloc[-20:].std()
        return -(vol5 / vol20.where(vol20 > 0, other=np.nan))
