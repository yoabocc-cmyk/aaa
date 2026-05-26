"""
Composite factors that combine signals from multiple categories.
These tend to be more robust than single-signal factors.
"""

import pandas as pd
from factors.base import Factor


class BreakoutWithVolume(Factor):
    """
    20日突破强度 × 成交量确认。
    价格突破但无量配合往往是假突破；有量才可信。
    """
    name = "breakout_with_volume"
    description = "20日突破强度 × 量比（价格突破+放量双重确认）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        vol = matrices.get("volume")
        if close is None or vol is None or len(close) < 20:
            return pd.Series(dtype=float)

        window_c = close.iloc[-20:]
        high_20 = window_c.max()
        low_20 = window_c.min()
        rng = high_20 - low_20
        breakout = (close.iloc[-1] - low_20) / rng.where(rng > 0)

        avg5_vol = vol.iloc[-6:-1].mean()
        vol_ratio = vol.iloc[-1] / avg5_vol.where(avg5_vol > 0)

        common = breakout.index.intersection(vol_ratio.index)
        return (self.rank_normalize(breakout[common]) + self.rank_normalize(vol_ratio[common])) / 2


class TrendMomentum(Factor):
    """
    均线多头排列 × 20日收益率。
    趋势确立（均线排列好）+ 近期动量共同验证。
    """
    name = "trend_momentum"
    description = "均线多头排列 × 20日收益率综合得分"
    lookback = 30

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 21:
            return pd.Series(dtype=float)

        ma5 = close.iloc[-5:].mean()
        ma10 = close.iloc[-10:].mean()
        ma20 = close.iloc[-20:].mean()
        alignment = (ma5 > ma10).astype(float) + (ma10 > ma20).astype(float)

        ret20 = close.iloc[-1] / close.iloc[-21] - 1

        common = alignment.index.intersection(ret20.index)
        return (self.rank_normalize(alignment[common]) + self.rank_normalize(ret20[common])) / 2


class MomentumQuality(Factor):
    """
    20日收益率 × 波动率收缩。
    上涨过程中波动率收窄说明上涨质量高（持续稳定而非剧烈拉升）。
    """
    name = "momentum_quality"
    description = "20日动量 × 波动率收缩（高质量稳定上涨）"
    lookback = 30

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        if close is None or len(close) < 25:
            return pd.Series(dtype=float)

        ret20 = close.iloc[-1] / close.iloc[-21] - 1
        ret_daily = close.pct_change(fill_method=None)
        vol5 = ret_daily.iloc[-5:].std()
        vol20 = ret_daily.iloc[-20:].std()
        vol_contraction = -(vol5 / vol20.where(vol20 > 0))

        common = ret20.index.intersection(vol_contraction.index)
        return (self.rank_normalize(ret20[common]) + self.rank_normalize(vol_contraction[common])) / 2
