"""
One-time full initialization script.
Run: python init_db.py

Step 1: Create schema
Step 2: Load trade calendar
Step 3: Load stock list (including delisted)
Step 4: Fetch all price history from 2015 — takes 3-6 hours
"""

import sys
from data.db import init_schema
from data.fetcher import fetch_trade_calendar, fetch_stock_list, batch_fetch_all_prices
from config import DATA_START_DATE


def main():
    print("=" * 50)
    print("Quant DB Full Initialization")
    print("=" * 50)

    print("\n[1/4] Schema")
    init_schema()

    print("\n[2/4] Trade calendar")
    fetch_trade_calendar()

    print("\n[3/4] Stock list (current + delisted)")
    fetch_stock_list()

    print(f"\n[4/4] Price history from {DATA_START_DATE}")
    print("  This will take several hours. Progress is logged every 100 stocks.")
    print("  Safe to Ctrl-C and resume — data already fetched is preserved.")
    try:
        batch_fetch_all_prices(start_date=DATA_START_DATE)
    except KeyboardInterrupt:
        print("\nInterrupted. Re-run to resume from where akshare left off.")
        sys.exit(0)

    print("\nInitialization complete.")


if __name__ == "__main__":
    main()
