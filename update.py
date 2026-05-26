"""
Daily update script — run every morning before market open.
Fetches the previous trading day's price data for all active stocks.

Crontab example (runs at 08:15 every weekday):
    15 8 * * 1-5 cd /path/to/project && python update.py >> logs/update.log 2>&1
"""

from data.fetcher import incremental_update

if __name__ == "__main__":
    incremental_update()
