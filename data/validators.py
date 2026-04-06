"""
Data validation: schema checks, NaN detection, staleness, jump detection.
"""

import logging
from datetime import date, datetime

import numpy as np
import pandas as pd

from config.constants import MAX_NAN_FRACTION, MAX_SINGLE_DAY_JUMP
from config.holidays import is_trading_day, last_trading_day

logger = logging.getLogger(__name__)


class ValidationResult:
    def __init__(self, valid: bool = True, warnings: list[str] = None, errors: list[str] = None):
        self.valid = valid
        self.warnings = warnings or []
        self.errors = errors or []


def validate_dataframe(df: pd.DataFrame, ticker: str) -> ValidationResult:
    """Run all validation checks on a downloaded DataFrame."""
    result = ValidationResult()

    # Check not empty
    if df is None or df.empty:
        result.valid = False
        result.errors.append(f"{ticker}: DataFrame is empty")
        return result

    # Check expected columns
    if "Close" not in df.columns:
        result.valid = False
        result.errors.append(f"{ticker}: Missing 'Close' column")
        return result

    close = df["Close"].values.flatten()

    # Check minimum length
    if len(close) < 30:
        result.valid = False
        result.errors.append(f"{ticker}: Only {len(close)} rows, need at least 30")
        return result

    # Check NaN fraction
    nan_count = int(np.isnan(close).sum())
    nan_frac = nan_count / len(close)
    if nan_frac > MAX_NAN_FRACTION:
        result.valid = False
        result.errors.append(f"{ticker}: {nan_frac:.1%} NaN values ({nan_count}/{len(close)}), exceeds {MAX_NAN_FRACTION:.0%} threshold")
        return result
    elif nan_count > 0:
        result.warnings.append(f"{ticker}: {nan_count} NaN values will be forward-filled")

    # Check staleness (latest date vs last trading day)
    today = date.today()
    expected_latest = last_trading_day(today)
    actual_latest = df.index[-1].date() if hasattr(df.index[-1], 'date') else df.index[-1]
    if actual_latest < expected_latest:
        days_behind = (expected_latest - actual_latest).days
        if days_behind > 3:
            result.warnings.append(f"{ticker}: Data is {days_behind} days behind (latest: {actual_latest})")
        else:
            result.warnings.append(f"{ticker}: Slightly stale (latest: {actual_latest}, expected: {expected_latest})")

    # Check for extreme single-day jumps
    valid_close = close[~np.isnan(close)]
    if len(valid_close) > 1:
        daily_returns = np.abs(np.diff(valid_close) / valid_close[:-1])
        extreme_jumps = np.where(daily_returns > MAX_SINGLE_DAY_JUMP)[0]
        if len(extreme_jumps) > 0:
            result.warnings.append(f"{ticker}: {len(extreme_jumps)} extreme daily moves detected (>{MAX_SINGLE_DAY_JUMP:.0%})")

    return result


def forward_fill_nans(arr: np.ndarray) -> np.ndarray:
    """Forward-fill NaN values in a 1D array."""
    out = arr.copy()
    for i in range(1, len(out)):
        if np.isnan(out[i]):
            out[i] = out[i - 1]
    # If first value is NaN, back-fill from first valid
    if np.isnan(out[0]):
        first_valid = np.where(~np.isnan(out))[0]
        if len(first_valid) > 0:
            out[:first_valid[0]] = out[first_valid[0]]
    return out


def align_to_common_dates(dataframes: dict[str, pd.DataFrame]) -> tuple[list, dict[str, np.ndarray]]:
    """Align multiple DataFrames to common trading dates, return (dates, {ticker: close_array})."""
    if not dataframes:
        return [], {}

    # Find common dates
    common = None
    for ticker, df in dataframes.items():
        if df.empty:
            continue
        dates = set(df.index)
        common = dates if common is None else common & dates

    if not common:
        return [], {}

    common = sorted(common)

    aligned = {}
    for ticker, df in dataframes.items():
        if df.empty:
            continue
        close = df.loc[common, "Close"].values.flatten()
        close = forward_fill_nans(close)
        aligned[ticker] = close

    return common, aligned
