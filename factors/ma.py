import numpy as np
import pandas as pd
from factors.base import Factor


class MAAlignment(Factor):
    name = "ma_alignment"
    description = "均线多头排列：MA5 > MA10 > MA20，满足条件数（0-2）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 20:
            return pd.Series(dtype=float)
        ma5 = close.iloc[-5:].mean()
        ma10 = close.iloc[-10:].mean()
        ma20 = close.iloc[-20:].mean()
        return (ma5 > ma10).astype(float) + (ma10 > ma20).astype(float)


class MASlope20(Factor):
    name = "ma_slope_20"
    description = "20日均线斜率：当前MA20 / 10日前MA20 - 1（均线是否在向上走）"
    lookback = 35

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 30:
            return pd.Series(dtype=float)
        ma20_now = close.iloc[-20:].mean()
        ma20_10d_ago = close.iloc[-30:-10].mean()
        return ma20_now / ma20_10d_ago.where(ma20_10d_ago > 0, other=np.nan) - 1


class GoldenCross(Factor):
    name = "golden_cross"
    description = "近10日内MA5上穿MA20金叉次数（信号触发时间越近越有效）"
    lookback = 35

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 25:
            return pd.Series(dtype=float)
        ma5 = close.rolling(5).mean()
        ma20 = close.rolling(20).mean()
        above = ma5 > ma20
        above_f = above.astype(float)  # NaN→NaN, bool→0.0/1.0 (avoids object dtype)
        prev_above = above_f.shift(1).fillna(0.0) > 0.5
        cross = above & ~prev_above
        # Weight recent crossings more (day -1 = weight 10, day -10 = weight 1)
        recent = cross.iloc[-10:]
        weights = pd.Series(range(1, 11), index=recent.index)
        return recent.multiply(weights, axis=0).sum()


class HigherHighs(Factor):
    name = "higher_highs"
    description = "近10日高点持续抬升比例（趋势连续性）"
    lookback = 15

    def score(self, matrices: dict) -> pd.Series:
        high = matrices.get("high_price")
        if high is None or len(high) < 10:
            return pd.Series(dtype=float)
        window = high.iloc[-10:]
        rising = (window.diff().iloc[1:] > 0).astype(float)
        return rising.mean()


class BollingerPosition(Factor):
    name = "bollinger_position"
    description = "布林带位置：(收盘价 - 下轨) / (上轨 - 下轨)，值越高越靠近上轨"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 20:
            return pd.Series(dtype=float)
        window = close.iloc[-20:]
        ma = window.mean()
        std = window.std()
        upper = ma + 2 * std
        lower = ma - 2 * std
        band = upper - lower
        return (close.iloc[-1] - lower) / band.where(band > 0, other=np.nan)
