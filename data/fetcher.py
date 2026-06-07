"""
Data fetching via akshare.
All prices are fetched as 后复权 (hfq) to ensure a continuous price series.
"""

import time
from typing import Optional
import akshare as ak
import pandas as pd
from datetime import date, datetime

from config import AKSHARE_REQUEST_DELAY, DATA_START_DATE
from data.db import get_conn

# ---------------------------------------------------------------------------
# Trade calendar
# ---------------------------------------------------------------------------

def fetch_trade_calendar() -> int:
    df = ak.tool_trade_date_hist_sina()
    df.columns = ["trade_date"]
    df["trade_date"] = df["trade_date"].astype(str).str.replace("-", "")
    df["is_open"] = 1
    rows = df[["trade_date", "is_open"]].values.tolist()
    with get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO trade_calendar(trade_date, is_open) VALUES (?, ?)", rows
        )
    print(f"  Trade calendar: {len(rows)} days loaded")
    return len(rows)


# ---------------------------------------------------------------------------
# Stock list (including delisted for survivorship-bias correction)
# ---------------------------------------------------------------------------

def _normalize_code(raw: str) -> str:
    return str(raw).strip().zfill(6)


def fetch_stock_list() -> pd.DataFrame:
    # --- Currently listed: use East Money API (more reliable SSL) ---
    df_live = pd.DataFrame(columns=["code", "name"])
    try:
        raw = ak.stock_zh_a_spot_em()
        # Columns: 代码, 名称, ...
        df_live = raw[["代码", "名称"]].copy()
        df_live.columns = ["code", "name"]
        df_live["code"] = df_live["code"].apply(_normalize_code)
    except Exception as e:
        print(f"  East Money spot fetch failed, trying fallback: {e}")
        try:
            raw = ak.stock_info_a_code_name()
            df_live = raw.copy()
            df_live.columns = ["code", "name"]
            df_live["code"] = df_live["code"].apply(_normalize_code)
        except Exception as e2:
            print(f"  Fallback also failed: {e2}")
    df_live["delist_date"] = None

    # --- SH delisted ---
    df_sh = pd.DataFrame(columns=["code", "name", "delist_date"])
    try:
        raw = ak.stock_info_sh_delist()
        code_col = next(c for c in raw.columns if "代码" in c)
        name_col = next(c for c in raw.columns if "简称" in c or "名称" in c)
        date_col = next((c for c in raw.columns if "退市" in c or "暂停" in c), None)
        df_sh = raw[[code_col, name_col]].copy()
        df_sh.columns = ["code", "name"]
        df_sh["delist_date"] = raw[date_col].astype(str).str.replace("-", "") if date_col else None
        df_sh["code"] = df_sh["code"].apply(_normalize_code)
    except Exception as e:
        print(f"  SH delist fetch skipped: {e}")

    # --- SZ delisted ---
    df_sz = pd.DataFrame(columns=["code", "name", "delist_date"])
    try:
        raw = ak.stock_info_sz_delist()
        code_col = next(c for c in raw.columns if "代码" in c)
        name_col = next(c for c in raw.columns if "简称" in c or "名称" in c)
        date_col = next((c for c in raw.columns if "退市" in c), None)
        df_sz = raw[[code_col, name_col]].copy()
        df_sz.columns = ["code", "name"]
        df_sz["delist_date"] = raw[date_col].astype(str).str.replace("-", "") if date_col else None
        df_sz["code"] = df_sz["code"].apply(_normalize_code)
    except Exception as e:
        print(f"  SZ delist fetch skipped: {e}")

    df_all = pd.concat([df_live, df_sh, df_sz], ignore_index=True)
    df_all = df_all.drop_duplicates(subset=["code"], keep="first")
    df_all["market"] = df_all["code"].apply(
        lambda x: "SH" if x.startswith("6") else ("BJ" if x.startswith("8") or x.startswith("4") else "SZ")
    )
    df_all["list_date"] = None  # Will be filled from price data
    df_all["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_conn() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO stocks(code, name, market, list_date, delist_date, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            df_all[["code", "name", "market", "list_date", "delist_date", "updated_at"]].values.tolist(),
        )

    n_delist = len(df_sh) + len(df_sz)
    print(f"  Stocks: {len(df_all)} total ({len(df_live)} listed, {n_delist} delisted)")
    return df_all


# ---------------------------------------------------------------------------
# Price data  (Sina source — more reliable than East Money on some networks)
# ---------------------------------------------------------------------------

def _code_to_sina_symbol(code: str) -> Optional[str]:
    """Convert bare code to Sina symbol format (e.g. '600519' → 'sh600519')."""
    c = code.strip()
    if c.startswith("6"):
        return f"sh{c}"
    if c.startswith("0") or c.startswith("3") or c.startswith("2"):
        return f"sz{c}"
    # BJ stocks (8xxxxx / 4xxxxx) not supported by this API
    return None


def fetch_stock_prices(
    code: str,
    start_date: str = DATA_START_DATE,
    end_date: Optional[str] = None,
    adjust: str = "hfq",
) -> Optional[pd.DataFrame]:
    if end_date is None:
        end_date = date.today().strftime("%Y%m%d")
    symbol = _code_to_sina_symbol(code)
    if symbol is None:
        return None
    try:
        df = ak.stock_zh_a_daily(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            adjust=adjust,
        )
        if df is None or df.empty:
            return None
        df = df.rename(columns={
            "date": "trade_date",
            "open": "open_price",
            "close": "close_price",
            "high": "high_price",
            "low": "low_price",
            "volume": "volume",
            "amount": "amount",
            "turnover": "turnover_rate",
        })
        df["code"] = code
        df["trade_date"] = df["trade_date"].astype(str).str.replace("-", "")
        df["turnover_rate"] = df["turnover_rate"] * 100  # decimal → percent
        # Compute pct_change from adjusted close prices
        df["pct_change"] = df["close_price"].pct_change() * 100
        keep = ["code", "trade_date", "open_price", "close_price", "high_price",
                "low_price", "volume", "amount", "turnover_rate", "pct_change"]
        return df[[c for c in keep if c in df.columns]]
    except Exception:
        return None


def _upsert_prices(df: pd.DataFrame):
    cols = ["code", "trade_date", "open_price", "close_price", "high_price",
            "low_price", "volume", "amount", "turnover_rate", "pct_change"]
    rows = df[[c for c in cols if c in df.columns]].values.tolist()
    with get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO daily_prices "
            "(code, trade_date, open_price, close_price, high_price, low_price, "
            " volume, amount, turnover_rate, pct_change) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )


def batch_fetch_all_prices(start_date: str = DATA_START_DATE):
    """Full initialization: pull entire price history for all stocks.
    Expected runtime: 3-6 hours depending on network.
    """
    with get_conn() as conn:
        codes = [r[0] for r in conn.execute("SELECT code FROM stocks").fetchall()]

    total = len(codes)
    success, failed = 0, []

    for i, code in enumerate(codes):
        df = fetch_stock_prices(code, start_date=start_date)
        if df is not None and not df.empty:
            _upsert_prices(df)
            # Backfill list_date from first price record
            min_date = df["trade_date"].min()
            with get_conn() as conn:
                conn.execute(
                    "UPDATE stocks SET list_date = ? WHERE code = ? AND (list_date IS NULL OR list_date > ?)",
                    (min_date, code, min_date),
                )
            success += 1
        else:
            failed.append(code)

        if (i + 1) % 100 == 0:
            pct = (i + 1) / total * 100
            print(f"  [{pct:.1f}%] {i+1}/{total}  success={success}  failed={len(failed)}")

        time.sleep(AKSHARE_REQUEST_DELAY)

    print(f"\nBatch complete: {success}/{total} OK, {len(failed)} failed")
    if failed:
        with open("failed_codes.txt", "w") as f:
            f.write("\n".join(failed))
        print("  Failed codes saved to failed_codes.txt")


def incremental_update():
    """Pull latest trading day data for all still-listed stocks."""
    from data.calendar import get_last_trade_date

    last_date = get_last_trade_date()
    if not last_date:
        print("No trade date in calendar — run fetch_trade_calendar first")
        return

    with get_conn() as conn:
        # Stocks that are listed and missing data for last_date
        codes = [
            r[0]
            for r in conn.execute(
                "SELECT s.code FROM stocks s "
                "WHERE s.delist_date IS NULL "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM daily_prices p "
                "  WHERE p.code = s.code AND p.trade_date = ?"
                ")",
                (last_date,),
            ).fetchall()
        ]

    if not codes:
        print(f"Already up-to-date for {last_date}")
        return

    print(f"Updating {len(codes)} stocks for {last_date}")
    updated = 0
    for i, code in enumerate(codes):
        df = fetch_stock_prices(code, start_date=last_date, end_date=last_date)
        if df is not None and not df.empty:
            _upsert_prices(df)
            updated += 1
        if (i + 1) % 200 == 0:
            print(f"  {i+1}/{len(codes)} processed")
        time.sleep(AKSHARE_REQUEST_DELAY)

    print(f"Incremental update done: {updated}/{len(codes)} records inserted for {last_date}")
