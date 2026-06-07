"""
Price data loader for factor computation.
Loads data once from SQLite and pivots to wide-format matrices
(rows=trade_date, columns=code) for vectorized factor calculation.
"""

import pandas as pd
from data.db import get_conn
from config import MIN_AMOUNT_THRESHOLD


def load_price_matrices(end_date: str, lookback: int, codes: list = None) -> dict:
    """
    Load `lookback` trading days of price data ending at end_date (inclusive).

    Returns:
        dict[field_name] -> DataFrame(index=trade_date str, columns=code str)
        Empty dict if no data found.
    """
    with get_conn() as conn:
        row = conn.execute(
            "SELECT trade_date FROM trade_calendar "
            "WHERE trade_date <= ? AND is_open = 1 "
            "ORDER BY trade_date DESC LIMIT 1 OFFSET ?",
            (end_date, lookback - 1),
        ).fetchone()
        if not row:
            return {}
        start_date = row[0]

        if codes:
            ph = ",".join("?" * len(codes))
            sql = (
                "SELECT code, trade_date, open_price, close_price, high_price, "
                "low_price, volume, amount, turnover_rate "
                f"FROM daily_prices WHERE trade_date BETWEEN ? AND ? AND code IN ({ph})"
            )
            params = [start_date, end_date] + list(codes)
        else:
            sql = (
                "SELECT code, trade_date, open_price, close_price, high_price, "
                "low_price, volume, amount, turnover_rate "
                "FROM daily_prices WHERE trade_date BETWEEN ? AND ?"
            )
            params = [start_date, end_date]

        df = pd.read_sql_query(sql, conn, params=params)

    if df.empty:
        return {}

    fields = ["open_price", "close_price", "high_price", "low_price", "volume", "amount", "turnover_rate"]
    return {f: df.pivot(index="trade_date", columns="code", values=f) for f in fields}


def get_liquid_codes(end_date: str, lookback: int = 20, min_amount: float = MIN_AMOUNT_THRESHOLD) -> list:
    """
    Return codes with avg daily amount >= min_amount over the last `lookback` trading days.
    Also requires data on at least half the days (guards against newly-listed stocks).
    """
    with get_conn() as conn:
        row = conn.execute(
            "SELECT trade_date FROM trade_calendar "
            "WHERE trade_date <= ? AND is_open = 1 "
            "ORDER BY trade_date DESC LIMIT 1 OFFSET ?",
            (end_date, lookback - 1),
        ).fetchone()
        if not row:
            return []
        start_date = row[0]

        rows = conn.execute(
            "SELECT code FROM daily_prices "
            "WHERE trade_date BETWEEN ? AND ? "
            "GROUP BY code "
            "HAVING AVG(amount) >= ? AND COUNT(*) >= ?",
            (start_date, end_date, min_amount, lookback // 2),
        ).fetchall()

    return [r[0] for r in rows]
