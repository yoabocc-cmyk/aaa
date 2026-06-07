import numpy as np
import pandas as pd
from factors.base import Factor


class Return20D(Factor):
    name = "return_20d"
    description = "20日收益率"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 21:
            return pd.Series(dtype=float)
        return close.iloc[-1] / close.iloc[-21] - 1


class Return5D(Factor):
    name = "return_5d"
    description = "5日收益率（短期动量）"
    lookback = 10

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 6:
            return pd.Series(dtype=float)
        return close.iloc[-1] / close.iloc[-6] - 1


class Breakout20D(Factor):
    """
    文章中排名第一的策略：当前收盘价在过去20日价格区间（最高-最低）中的相对位置。
    值越高说明价格越靠近区间上沿，突破趋势越强。
    """
    name = "breakout_20d"
    description = "20日突破强度：当前价格在最近20日价格区间的相对位置"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 20:
            return pd.Series(dtype=float)
        window = close.iloc[-20:]
        high_20 = window.max()
        low_20 = window.min()
        rng = high_20 - low_20
        return (close.iloc[-1] - low_20) / rng.where(rng > 0, other=np.nan)


class RSI14(Factor):
    name = "rsi_14"
    description = "14日相对强弱指数（RSI）"
    lookback = 30

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 16:
            return pd.Series(dtype=float)
        delta = close.diff()
        gain = delta.clip(lower=0).iloc[-14:].mean()
        loss = (-delta.clip(upper=0)).iloc[-14:].mean()
        rs = gain / loss.where(loss > 0, other=np.nan)
        return 100 - 100 / (1 + rs)


class MACDHistogram(Factor):
    name = "macd_hist"
    description = "MACD柱状图（DIF - DEA），正值且增大说明上升动能增强"
    lookback = 60

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 35:
            return pd.Series(dtype=float)
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        dif = ema12 - ema26
        dea = dif.ewm(span=9, adjust=False).mean()
        return (dif - dea).iloc[-1]


class PriceMA20Ratio(Factor):
    name = "price_ma20_ratio"
    description = "当前价格相对20日均线的偏离度（正值=在均线上方）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 20:
            return pd.Series(dtype=float)
        ma20 = close.iloc[-20:].mean()
        return close.iloc[-1] / ma20.where(ma20 > 0, other=np.nan) - 1
