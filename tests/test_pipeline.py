"""
Tests for data pipeline: download mocks, missing data, holidays.
"""

import os
import sys
from datetime import date
from unittest.mock import patch, MagicMock

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.validators import validate_dataframe, forward_fill_nans, align_to_common_dates
from config.holidays import is_trading_day, last_trading_day, next_trading_day


# ── Holiday calendar tests ────────────────────────────────────────────────

def test_weekend_not_trading_day():
    assert not is_trading_day(date(2026, 4, 4))  # Saturday
    assert not is_trading_day(date(2026, 4, 5))  # Sunday

def test_weekday_is_trading_day():
    assert is_trading_day(date(2026, 4, 6))  # Monday

def test_holiday_not_trading_day():
    assert not is_trading_day(date(2026, 1, 1))  # New Year's

def test_last_trading_day_on_weekend():
    assert last_trading_day(date(2026, 4, 5)) == date(2026, 4, 3)  # Friday

def test_next_trading_day():
    assert next_trading_day(date(2026, 4, 3)) == date(2026, 4, 6)  # Skip weekend


# ── Validator tests ───────────────────────────────────────────────────────

def _make_df(n=100, with_nans=False):
    dates = pd.date_range("2025-01-01", periods=n, freq="B")
    prices = np.random.randn(n).cumsum() + 100
    if with_nans:
        prices[10] = np.nan
        prices[20] = np.nan
    df = pd.DataFrame({"Close": prices}, index=dates)
    return df

def test_validate_empty_df():
    result = validate_dataframe(pd.DataFrame(), "TEST")
    assert not result.valid

def test_validate_missing_close_column():
    df = pd.DataFrame({"Open": [1, 2, 3]}, index=pd.date_range("2025-01-01", periods=3))
    result = validate_dataframe(df, "TEST")
    assert not result.valid

def test_validate_too_short():
    df = _make_df(n=10)
    result = validate_dataframe(df, "TEST")
    assert not result.valid

def test_validate_normal_df():
    df = _make_df(n=200)
    result = validate_dataframe(df, "TEST")
    assert result.valid

def test_validate_with_some_nans():
    df = _make_df(n=200, with_nans=True)
    result = validate_dataframe(df, "TEST")
    assert result.valid  # <10% NaN should pass
    assert len(result.warnings) > 0


# ── Forward fill tests ────────────────────────────────────────────────────

def test_forward_fill_basic():
    arr = np.array([1.0, np.nan, 3.0, np.nan, np.nan, 6.0])
    filled = forward_fill_nans(arr)
    np.testing.assert_array_equal(filled, [1.0, 1.0, 3.0, 3.0, 3.0, 6.0])

def test_forward_fill_leading_nan():
    arr = np.array([np.nan, np.nan, 3.0, 4.0])
    filled = forward_fill_nans(arr)
    np.testing.assert_array_equal(filled, [3.0, 3.0, 3.0, 4.0])


# ── Alignment tests ──────────────────────────────────────────────────────

def test_align_common_dates():
    dates1 = pd.date_range("2025-01-01", periods=10, freq="B")
    dates2 = pd.date_range("2025-01-03", periods=10, freq="B")
    df1 = pd.DataFrame({"Close": range(10)}, index=dates1)
    df2 = pd.DataFrame({"Close": range(10)}, index=dates2)
    common, aligned = align_to_common_dates({"A": df1, "B": df2})
    assert len(common) > 0
    assert len(aligned["A"]) == len(aligned["B"])

def test_align_empty_df():
    df1 = _make_df(100)
    common, aligned = align_to_common_dates({"A": df1, "B": pd.DataFrame()})
    assert "A" in aligned
    assert "B" not in aligned
