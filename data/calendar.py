from datetime import date
from typing import Optional
from data.db import get_conn


def get_last_trade_date() -> Optional[str]:
    today = date.today().strftime("%Y%m%d")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT trade_date FROM trade_calendar "
            "WHERE trade_date <= ? AND is_open = 1 "
            "ORDER BY trade_date DESC LIMIT 1",
            (today,),
        ).fetchone()
    return row[0] if row else None


def get_trade_dates(start_date: str, end_date: str) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT trade_date FROM trade_calendar "
            "WHERE trade_date BETWEEN ? AND ? AND is_open = 1 "
            "ORDER BY trade_date",
            (start_date, end_date),
        ).fetchall()
    return [r[0] for r in rows]


def get_prev_trade_date(trade_date: str, n: int = 1) -> Optional[str]:
    """Return the n-th trading day before trade_date."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT trade_date FROM trade_calendar "
            "WHERE trade_date < ? AND is_open = 1 "
            "ORDER BY trade_date DESC LIMIT 1 OFFSET ?",
            (trade_date, n - 1),
        ).fetchone()
    return row[0] if row else None


def get_stock_pool(trade_date: str) -> list[str]:
    """Stocks that were listed (and not yet delisted) on trade_date.
    Addresses survivorship bias: only includes stocks valid at that point in time.
    """
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT code FROM stocks "
            "WHERE (list_date IS NULL OR list_date <= ?) "
            "AND (delist_date IS NULL OR delist_date > ?)",
            (trade_date, trade_date),
        ).fetchall()
    return [r[0] for r in rows]
