"""
Local SQLite cache for market data. Used as fallback when yfinance is down.
"""

import json
import logging
import sqlite3
from datetime import datetime

import numpy as np

from config.settings import DB_PATH

logger = logging.getLogger(__name__)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS data_cache (
    ticker TEXT NOT NULL,
    cached_at TEXT NOT NULL,
    dates_json TEXT NOT NULL,
    close_json TEXT NOT NULL,
    PRIMARY KEY (ticker)
)
"""


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(_CREATE_TABLE)
    return conn


def cache_data(ticker: str, dates: list, close: np.ndarray):
    """Store ticker data in cache, overwriting any previous entry."""
    try:
        conn = _get_conn()
        dates_str = json.dumps([d.isoformat() if hasattr(d, 'isoformat') else str(d) for d in dates])
        close_str = json.dumps(close.tolist())
        conn.execute(
            "INSERT OR REPLACE INTO data_cache (ticker, cached_at, dates_json, close_json) VALUES (?, ?, ?, ?)",
            (ticker, datetime.utcnow().isoformat(), dates_str, close_str),
        )
        conn.commit()
        conn.close()
        logger.info(f"Cached {len(close)} rows for {ticker}")
    except Exception as e:
        logger.error(f"Failed to cache {ticker}: {e}")


def load_cached(ticker: str) -> tuple[list[str], np.ndarray] | None:
    """Load cached data for a ticker. Returns (dates, close_array) or None."""
    try:
        conn = _get_conn()
        row = conn.execute(
            "SELECT cached_at, dates_json, close_json FROM data_cache WHERE ticker = ?",
            (ticker,),
        ).fetchone()
        conn.close()

        if row is None:
            return None

        cached_at, dates_str, close_str = row
        dates = json.loads(dates_str)
        close = np.array(json.loads(close_str))
        logger.info(f"Loaded cache for {ticker} (cached at {cached_at}, {len(close)} rows)")
        return dates, close
    except Exception as e:
        logger.error(f"Failed to load cache for {ticker}: {e}")
        return None


def get_cache_age_hours(ticker: str) -> float | None:
    """Return hours since data was cached, or None if not cached."""
    try:
        conn = _get_conn()
        row = conn.execute(
            "SELECT cached_at FROM data_cache WHERE ticker = ?", (ticker,),
        ).fetchone()
        conn.close()
        if row is None:
            return None
        cached_at = datetime.fromisoformat(row[0])
        return (datetime.utcnow() - cached_at).total_seconds() / 3600
    except Exception:
        return None
