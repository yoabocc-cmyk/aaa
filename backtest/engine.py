"""
Backtest engine with accurate cost model and no look-ahead bias.

Signal generation rule:
  On each trading day T, factor scores are computed using data up to T-1 (close).
  Trades execute at T's open price.
  Positions are rebalanced every `rebalance_days` trading days.

Cost model per trade:
  Buy:  commission (max of bps×amount, MIN_FEE) + slippage
  Sell: commission (max of bps×amount, MIN_FEE) + stamp duty + slippage
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Optional

from data.db import get_conn
from data.calendar import get_trade_dates, get_stock_pool
from factors.base import Factor
from factors.loader import get_liquid_codes
from backtest.metrics import compute_all
from config import (
    DEFAULT_TOP_N,
    DEFAULT_FEE_BPS,
    DEFAULT_STAMP_BPS,
    DEFAULT_SLIPPAGE_BPS,
    MIN_FEE_YUAN,
)


@dataclass
class BacktestConfig:
    start_date: str
    end_date: str
    top_n: int = DEFAULT_TOP_N
    fee_bps: float = DEFAULT_FEE_BPS
    stamp_bps: float = DEFAULT_STAMP_BPS   # sell-side only
    slippage_bps: float = DEFAULT_SLIPPAGE_BPS
    min_fee_yuan: float = MIN_FEE_YUAN
    initial_capital: float = 100_000.0
    rebalance_days: int = 1                # 1 = daily rebalancing


@dataclass
class BacktestResult:
    factor_name: str
    config: BacktestConfig
    nav: pd.Series                          # Daily portfolio value indexed by trade_date
    benchmark_nav: pd.Series               # Equal-weight benchmark
    trade_log: pd.DataFrame                # One row per rebalance: date, holdings, costs
    metrics: dict = field(default_factory=dict)
    benchmark_metrics: dict = field(default_factory=dict)

    def __post_init__(self):
        self.metrics = compute_all(self.nav)
        self.benchmark_metrics = compute_all(self.benchmark_nav)
        self.metrics["excess_return"] = round(
            self.metrics["total_return"] - self.benchmark_metrics["total_return"], 4
        )


def _load_open_prices(trade_dates: list[str], codes: list[str]) -> pd.DataFrame:
    """Load open prices for given dates and codes. Returns DataFrame[date × code]."""
    if not codes or not trade_dates:
        return pd.DataFrame()
    ph = ",".join("?" * len(codes))
    date_ph = ",".join("?" * len(trade_dates))
    with get_conn() as conn:
        df = pd.read_sql_query(
            f"SELECT code, trade_date, open_price FROM daily_prices "
            f"WHERE trade_date IN ({date_ph}) AND code IN ({ph})",
            conn,
            params=trade_dates + codes,
        )
    if df.empty:
        return pd.DataFrame()
    return df.pivot(index="trade_date", columns="code", values="open_price")


def _load_close_prices(start_date: str, end_date: str, codes: list[str]) -> pd.DataFrame:
    if not codes:
        return pd.DataFrame()
    ph = ",".join("?" * len(codes))
    with get_conn() as conn:
        df = pd.read_sql_query(
            f"SELECT code, trade_date, close_price FROM daily_prices "
            f"WHERE trade_date BETWEEN ? AND ? AND code IN ({ph})",
            conn,
            params=[start_date, end_date] + codes,
        )
    if df.empty:
        return pd.DataFrame()
    return df.pivot(index="trade_date", columns="code", values="close_price")


def _trade_cost(amount: float, cfg: BacktestConfig, side: str) -> float:
    """Compute total transaction cost for one side of a trade."""
    commission = max(amount * cfg.fee_bps / 10000, cfg.min_fee_yuan)
    slippage = amount * cfg.slippage_bps / 10000
    stamp = amount * cfg.stamp_bps / 10000 if side == "sell" else 0.0
    return commission + slippage + stamp


def run_backtest(factor: Factor, cfg: BacktestConfig) -> BacktestResult:
    """
    Run a full backtest for one factor over cfg.start_date → cfg.end_date.
    Returns a BacktestResult with nav, benchmark, trade log, and metrics.
    """
    trade_dates = get_trade_dates(cfg.start_date, cfg.end_date)
    if len(trade_dates) < 10:
        raise ValueError(f"Too few trading days: {len(trade_dates)}")

    capital = cfg.initial_capital
    holdings: dict[str, float] = {}   # code → shares held
    cash = capital

    nav_records = []
    bench_records = []
    trade_log_rows = []
    _last_known_price: dict[str, float] = {}   # carry-forward for suspended stocks

    # Benchmark: equal-weight buy on first day, hold forever
    bench_cash = capital
    bench_holdings: dict[str, float] = {}
    bench_initialized = False
    _bench_last_px: dict[str, float] = {}

    # Track rebalance schedule
    rebalance_counter = 0

    for i, date in enumerate(trade_dates):
        # ── 1. Get open prices for today ──────────────────────────────────────
        open_px = _load_open_prices([date], list(set(list(holdings.keys()) + ["dummy"])))
        open_px_row = open_px.loc[date] if date in open_px.index else pd.Series(dtype=float)

        # ── 2. Mark-to-market current portfolio at open ───────────────────────
        portfolio_value = cash
        for code, shares in holdings.items():
            px = open_px_row.get(code, np.nan)
            if not np.isnan(px):
                portfolio_value += shares * px

        # ── 3. Rebalance if it's a rebalance day ─────────────────────────────
        if rebalance_counter % cfg.rebalance_days == 0:
            # Signal: factor scores computed on PREVIOUS day's data (T-1 close)
            prev_date = trade_dates[i - 1] if i > 0 else date
            scores = factor.compute(prev_date)

            # Liquid filter (already applied inside factor.compute via loader)
            if len(scores) >= cfg.top_n:
                new_holdings = set(scores.nlargest(cfg.top_n).index.tolist())
            else:
                new_holdings = set(scores.index.tolist())

            # All codes we need open prices for
            all_codes = set(holdings.keys()) | new_holdings
            if all_codes:
                open_df = _load_open_prices([date], list(all_codes))
                open_row = open_df.loc[date] if date in open_df.index else pd.Series(dtype=float)
            else:
                open_row = pd.Series(dtype=float)

            # Sell positions not in new_holdings
            sell_codes = set(holdings.keys()) - new_holdings
            for code in list(sell_codes):
                shares = holdings[code]
                px = open_row.get(code, np.nan)
                if np.isnan(px) or px <= 0:
                    # No price data (suspended): keep position, don't sell
                    new_holdings.add(code)
                    continue
                holdings.pop(code)
                proceeds = shares * px
                cost = _trade_cost(proceeds, cfg, "sell")
                cash += proceeds - cost

            # Buy new positions
            buy_codes = new_holdings - set(holdings.keys())
            if buy_codes:
                alloc_per_stock = cash / len(buy_codes) if buy_codes else 0
                for code in buy_codes:
                    px = open_row.get(code, np.nan)
                    if np.isnan(px) or px <= 0:
                        continue
                    spend = alloc_per_stock
                    cost = _trade_cost(spend, cfg, "buy")
                    net_spend = spend - cost
                    shares = net_spend / px
                    holdings[code] = holdings.get(code, 0) + shares
                    cash -= spend

            # ── Benchmark: equal-weight ALL liquid stocks, bought once on day 1 ──
            if not bench_initialized:
                all_liquid = get_liquid_codes(date)
                if all_liquid:
                    bench_open = _load_open_prices([date], all_liquid)
                    bench_open_row = bench_open.loc[date] if date in bench_open.index else pd.Series(dtype=float)
                    valid_bench = [c for c in all_liquid if bench_open_row.get(c, np.nan) == bench_open_row.get(c, np.nan)]
                    if valid_bench:
                        alloc = bench_cash / len(valid_bench)
                        for code in valid_bench:
                            px = bench_open_row[code]
                            if px > 0:
                                bench_holdings[code] = alloc / px
                        bench_cash = 0.0
                        bench_initialized = True

            trade_log_rows.append({
                "date": date,
                "holdings": list(holdings.keys()),
                "n_positions": len(holdings),
                "portfolio_value": portfolio_value,
            })

        rebalance_counter += 1

        # ── 4. End-of-day NAV: mark at close prices ───────────────────────────
        if holdings:
            close_codes = list(holdings.keys())
            with get_conn() as conn:
                rows = conn.execute(
                    f"SELECT code, close_price FROM daily_prices "
                    f"WHERE trade_date=? AND code IN ({','.join('?'*len(close_codes))})",
                    [date] + close_codes,
                ).fetchall()
            close_px = {r[0]: r[1] for r in rows}
            # Use last known price for suspended stocks (don't zero them out)
            eod_value = cash + sum(
                holdings[c] * close_px[c] for c in holdings if c in close_px
            ) + sum(
                holdings[c] * _last_known_price.get(c, 0) for c in holdings if c not in close_px
            )
            _last_known_price.update(close_px)
        else:
            eod_value = cash

        nav_records.append((date, eod_value))

        # Benchmark EOD
        if bench_holdings:
            with get_conn() as conn:
                bc = list(bench_holdings.keys())
                rows = conn.execute(
                    f"SELECT code, close_price FROM daily_prices "
                    f"WHERE trade_date=? AND code IN ({','.join('?'*len(bc))})",
                    [date] + bc,
                ).fetchall()
            close_px_b = {r[0]: r[1] for r in rows}
            _bench_last_px.update(close_px_b)
            bench_value = bench_cash + sum(
                bench_holdings[c] * _bench_last_px.get(c, 0) for c in bench_holdings
            )
        else:
            bench_value = capital
        bench_records.append((date, bench_value))

    nav = pd.Series(
        [v for _, v in nav_records],
        index=[d for d, _ in nav_records],
        name=factor.name,
    )
    benchmark_nav = pd.Series(
        [v for _, v in bench_records],
        index=[d for d, _ in bench_records],
        name="benchmark",
    )
    trade_log = pd.DataFrame(trade_log_rows)

    return BacktestResult(
        factor_name=factor.name,
        config=cfg,
        nav=nav,
        benchmark_nav=benchmark_nav,
        trade_log=trade_log,
    )


def run_all_factors(cfg: BacktestConfig, factors=None) -> pd.DataFrame:
    """
    Run backtest for every factor and return a summary DataFrame ranked by
    annualized_return (descending).
    """
    from factors.registry import ALL_FACTORS
    if factors is None:
        factors = ALL_FACTORS

    rows = []
    for factor in factors:
        print(f"  Backtesting {factor.name}...", end=" ", flush=True)
        try:
            result = run_backtest(factor, cfg)
            row = {"factor": factor.name, "description": factor.description}
            row.update(result.metrics)
            rows.append(row)
            print(f"ann={result.metrics['annualized_return']:.1%}  "
                  f"excess={result.metrics['excess_return']:.1%}  "
                  f"mdd={result.metrics['max_drawdown']:.1%}  "
                  f"sharpe={result.metrics['sharpe']:.2f}")
        except Exception as e:
            print(f"FAILED: {e}")

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("annualized_return", ascending=False).reset_index(drop=True)
    return df
