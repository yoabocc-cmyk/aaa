"""
Performance metrics for backtest results.
All functions accept a pd.Series of daily portfolio values (nav).
"""

import numpy as np
import pandas as pd


def total_return(nav: pd.Series) -> float:
    return nav.iloc[-1] / nav.iloc[0] - 1


def annualized_return(nav: pd.Series) -> float:
    n_days = len(nav)
    if n_days < 2:
        return 0.0
    return (nav.iloc[-1] / nav.iloc[0]) ** (252 / n_days) - 1


def max_drawdown(nav: pd.Series) -> float:
    """Maximum peak-to-trough drawdown (positive number, e.g. 0.25 = 25%)."""
    rolling_max = nav.cummax()
    drawdown = (nav - rolling_max) / rolling_max
    return float(-drawdown.min())


def sharpe_ratio(nav: pd.Series, risk_free: float = 0.02) -> float:
    """Annualized Sharpe ratio. risk_free is annual rate (e.g. 0.02 = 2%)."""
    daily_ret = nav.pct_change().dropna()
    if daily_ret.std() == 0:
        return 0.0
    excess = daily_ret - risk_free / 252
    return float(excess.mean() / excess.std() * np.sqrt(252))


def win_rate(trade_returns: pd.Series) -> float:
    """Fraction of trades with positive return."""
    if len(trade_returns) == 0:
        return 0.0
    return float((trade_returns > 0).mean())


def compute_all(nav: pd.Series, trade_returns: pd.Series = None) -> dict:
    return {
        "total_return":      round(total_return(nav), 4),
        "annualized_return": round(annualized_return(nav), 4),
        "max_drawdown":      round(max_drawdown(nav), 4),
        "sharpe":            round(sharpe_ratio(nav), 3),
        "win_rate":          round(win_rate(trade_returns) if trade_returns is not None else float("nan"), 3),
        "n_days":            len(nav),
    }
