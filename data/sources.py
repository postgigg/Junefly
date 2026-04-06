"""
Market data source wrapper. Currently yfinance with retry + caching.
"""

import logging
import time

import yfinance as yf
import pandas as pd

logger = logging.getLogger(__name__)


def download_ticker(
    ticker: str,
    period: str = "2y",
    interval: str = "1d",
    retries: int = 3,
    backoff_base: float = 2.0,
) -> pd.DataFrame:
    """Download ticker data from yfinance with exponential backoff retry."""
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            df = yf.download(ticker, period=period, interval=interval, progress=False)
            if df is not None and not df.empty:
                logger.info(f"Downloaded {ticker}: {len(df)} rows")
                return df
            logger.warning(f"Empty result for {ticker} (attempt {attempt}/{retries})")
        except Exception as e:
            last_error = e
            logger.warning(f"Download failed for {ticker} (attempt {attempt}/{retries}): {e}")

        if attempt < retries:
            wait = backoff_base ** attempt
            logger.info(f"Retrying {ticker} in {wait:.0f}s...")
            time.sleep(wait)

    logger.error(f"All {retries} download attempts failed for {ticker}: {last_error}")
    return pd.DataFrame()


def download_multiple(
    tickers: list[str],
    period: str = "2y",
    interval: str = "1d",
    retries: int = 3,
) -> dict[str, pd.DataFrame]:
    """Download multiple tickers. Returns dict of ticker -> DataFrame."""
    results = {}
    for ticker in tickers:
        results[ticker] = download_ticker(ticker, period=period, interval=interval, retries=retries)
    return results
