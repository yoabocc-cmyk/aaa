import sqlite3
from contextlib import contextmanager
from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS stocks (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    market      TEXT,         -- SH / SZ / BJ
    list_date   TEXT,         -- YYYYMMDD, derived from first price record
    delist_date TEXT,         -- YYYYMMDD, NULL if still listed
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS daily_prices (
    code          TEXT NOT NULL,
    trade_date    TEXT NOT NULL,  -- YYYYMMDD
    open_price    REAL,
    close_price   REAL,
    high_price    REAL,
    low_price     REAL,
    volume        REAL,           -- 成交量（手）
    amount        REAL,           -- 成交额（元）
    turnover_rate REAL,           -- 换手率（%）
    pct_change    REAL,           -- 涨跌幅（%）
    PRIMARY KEY (code, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_dp_date ON daily_prices(trade_date);
CREATE INDEX IF NOT EXISTS idx_dp_code ON daily_prices(code);

CREATE TABLE IF NOT EXISTS trade_calendar (
    trade_date TEXT PRIMARY KEY,
    is_open    INTEGER NOT NULL   -- 1 = trading day
);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-65536")  # 64MB cache
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
    print(f"Schema initialized: {DB_PATH}")
