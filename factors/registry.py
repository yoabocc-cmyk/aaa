from factors.momentum import Return5D, Return20D, Breakout20D, RSI14, MACDHistogram, PriceMA20Ratio
from factors.volume import VolumeRatio5, AmountAcceleration, VolumePriceCorr, TurnoverRateMA20, VolumeBreakout
from factors.volatility import Volatility20D, ATR14Ratio, VolatilityContraction
from factors.ma import MAAlignment, MASlope20, GoldenCross, HigherHighs, BollingerPosition
from factors.composite import BreakoutWithVolume, TrendMomentum, MomentumQuality

ALL_FACTORS = [
    # Momentum
    Return5D(),
    Return20D(),
    Breakout20D(),
    RSI14(),
    MACDHistogram(),
    PriceMA20Ratio(),
    # Volume
    VolumeRatio5(),
    AmountAcceleration(),
    VolumePriceCorr(),
    TurnoverRateMA20(),
    VolumeBreakout(),
    # Volatility
    Volatility20D(),
    ATR14Ratio(),
    VolatilityContraction(),
    # Moving average / trend
    MAAlignment(),
    MASlope20(),
    GoldenCross(),
    HigherHighs(),
    BollingerPosition(),
    # Composite
    BreakoutWithVolume(),
    TrendMomentum(),
    MomentumQuality(),
]

FACTOR_MAP = {f.name: f for f in ALL_FACTORS}
