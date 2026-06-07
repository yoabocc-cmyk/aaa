"""
Walk-forward validation framework.

For each rolling window:
  - Train period: 24 months  → rank all factors by annualized_return
  - Validate period: 6 months → record actual performance of the top-ranked factor
  - Step forward: 6 months

This prevents overfitting: factors selected on training data are tested on
truly unseen data across multiple market regimes.
"""

import pandas as pd
from dateutil.relativedelta import relativedelta
from datetime import datetime

from backtest.engine import BacktestConfig, run_backtest, run_all_factors
from config import TRAIN_MONTHS, VALIDATE_MONTHS, STEP_MONTHS
from factors.registry import ALL_FACTORS


def _add_months(date_str: str, months: int) -> str:
    dt = datetime.strptime(date_str, "%Y%m%d") + relativedelta(months=months)
    return dt.strftime("%Y%m%d")


def run_walkforward(
    full_start: str,
    full_end: str,
    top_n: int = 5,
    base_cfg_kwargs: dict = None,
) -> dict:
    """
    Run walk-forward validation across the full date range.

    Returns:
        {
          "windows": list of per-window results,
          "factor_scores": DataFrame — aggregate score per factor across all windows,
          "best_factor":   name of the factor with highest mean validate annualized_return,
        }
    """
    if base_cfg_kwargs is None:
        base_cfg_kwargs = {}

    windows = []
    cursor = full_start

    while True:
        train_end = _add_months(cursor, TRAIN_MONTHS)
        validate_end = _add_months(train_end, VALIDATE_MONTHS)

        if validate_end > full_end:
            break

        print(f"\n── Window: train {cursor}→{train_end}  validate {train_end}→{validate_end}")

        # ── Train: rank all factors ──────────────────────────────────────────
        train_cfg = BacktestConfig(
            start_date=cursor, end_date=train_end, top_n=top_n, **base_cfg_kwargs
        )
        train_results = run_all_factors(train_cfg)
        if train_results.empty:
            cursor = _add_months(cursor, STEP_MONTHS)
            continue

        # Pick best factor from training window
        best_factor_name = train_results.iloc[0]["factor"]
        best_factor = next((f for f in ALL_FACTORS if f.name == best_factor_name), None)
        if best_factor is None:
            cursor = _add_months(cursor, STEP_MONTHS)
            continue

        # ── Validate: run best factor on unseen data ─────────────────────────
        val_cfg = BacktestConfig(
            start_date=train_end, end_date=validate_end, top_n=top_n, **base_cfg_kwargs
        )
        val_result = run_backtest(best_factor, val_cfg)

        windows.append({
            "train_start": cursor,
            "train_end": train_end,
            "validate_start": train_end,
            "validate_end": validate_end,
            "best_factor": best_factor_name,
            "train_ann_return": train_results.iloc[0]["annualized_return"],
            "validate_ann_return": val_result.metrics["annualized_return"],
            "validate_excess": val_result.metrics["excess_return"],
            "validate_max_dd": val_result.metrics["max_drawdown"],
            "validate_sharpe": val_result.metrics["sharpe"],
            "all_train_results": train_results,
        })

        print(f"  Best factor: {best_factor_name}")
        print(f"  Train ann={train_results.iloc[0]['annualized_return']:.1%}  "
              f"Validate ann={val_result.metrics['annualized_return']:.1%}  "
              f"excess={val_result.metrics['excess_return']:.1%}")

        cursor = _add_months(cursor, STEP_MONTHS)

    if not windows:
        return {"windows": [], "factor_scores": pd.DataFrame(), "best_factor": None}

    # Aggregate factor scores across all validate windows
    all_train = pd.concat(
        [w["all_train_results"].assign(window=w["train_start"]) for w in windows],
        ignore_index=True,
    )
    factor_scores = (
        all_train.groupby("factor")["annualized_return"]
        .mean()
        .sort_values(ascending=False)
        .reset_index()
        .rename(columns={"annualized_return": "mean_train_return"})
    )

    # Best factor = highest mean validate return
    validate_summary = pd.DataFrame(
        [{"factor": w["best_factor"], "validate_ann_return": w["validate_ann_return"]} for w in windows]
    )
    best = validate_summary.groupby("factor")["validate_ann_return"].mean().idxmax()

    return {
        "windows": windows,
        "factor_scores": factor_scores,
        "best_factor": best,
        "windows_df": pd.DataFrame([
            {k: v for k, v in w.items() if k != "all_train_results"}
            for w in windows
        ]),
    }
