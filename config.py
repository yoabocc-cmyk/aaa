from pathlib import Path

ROOT = Path(__file__).parent
DB_PATH = ROOT / "quant.db"

# Data settings
DATA_START_DATE = "20150101"       # Full history start
MIN_AMOUNT_THRESHOLD = 1e8         # Liquidity filter: min daily avg amount (1 billion)
AKSHARE_REQUEST_DELAY = 0.3        # Seconds between akshare requests

# Backtest defaults
DEFAULT_TOP_N = 5                  # Number of positions to hold
DEFAULT_FEE_BPS = 3                # Commission in basis points (0.03%)
DEFAULT_STAMP_BPS = 10             # Stamp duty (sell side only, 0.1%)
DEFAULT_SLIPPAGE_BPS = 5           # Slippage in basis points
MIN_FEE_YUAN = 5.0                 # Minimum commission per trade (yuan)

# Walk-forward settings
TRAIN_MONTHS = 24                  # Training window (months)
VALIDATE_MONTHS = 6                # Validation window (months)
STEP_MONTHS = 6                    # Walk-forward step size (months)
