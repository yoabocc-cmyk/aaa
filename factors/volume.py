import numpy as np
import pandas as pd
from factors.base import Factor


class VolumeRatio5(Factor):
    name = "volume_ratio_5"
    description = "量比：当日成交量 / 近5日均量（>1说明放量）"
    lookback = 10

    def score(self, matrices: dict) -> pd.Series:
        vol = matrices.get("volume")
        if vol is None or len(vol) < 6:
            return pd.Series(dtype=float)
        avg5 = vol.iloc[-6:-1].mean()
        return vol.iloc[-1] / avg5.where(avg5 > 0, other=np.nan)


class AmountAcceleration(Factor):
    name = "amount_acceleration"
    description = "成交额加速度：近5日均额 / 近20日均额（资金关注度提升）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        amount = matrices.get("amount")
        if amount is None or len(amount) < 20:
            return pd.Series(dtype=float)
        ma5 = amount.iloc[-5:].mean()
        ma20 = amount.iloc[-20:].mean()
        return ma5 / ma20.where(ma20 > 0, other=np.nan)


class VolumePriceCorr(Factor):
    name = "volume_price_corr"
    description = "近20日量价相关性（正值说明涨时放量、跌时缩量，健康上涨特征）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        close = matrices.get("close_price")
        vol = matrices.get("volume")
        if close is None or vol is None or len(close) < 20:
            return pd.Series(dtype=float)
        c = close.iloc[-20:]
        v = vol.iloc[-20:]
        return c.corrwith(v)


class TurnoverRateMA20(Factor):
    name = "turnover_rate_ma20"
    description = "20日平均换手率（活跃度）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        tr = matrices.get("turnover_rate")
        if tr is None or len(tr) < 20:
            return pd.Series(dtype=float)
        return tr.iloc[-20:].mean()


class VolumeBreakout(Factor):
    name = "volume_breakout"
    description = "成交量突破：当日量 / 20日最大量（量能是否创近期新高）"
    lookback = 25

    def score(self, matrices: dict) -> pd.Series:
        vol = matrices.get("volume")
        if vol is None or len(vol) < 20:
            return pd.Series(dtype=float)
        max20 = vol.iloc[-20:].max()
        return vol.iloc[-1] / max20.where(max20 > 0, other=np.nan)
