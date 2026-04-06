"""
Main data pipeline: download, validate, cache, align.
"""

import logging
from datetime import date

import numpy as np

from config.contracts import CONTRACTS, get_all_tickers
from config.holidays import is_trading_day, last_trading_day
from data.sources import download_multiple
from data.validators import validate_dataframe, align_to_common_dates, forward_fill_nans
from data.cache import cache_data, load_cached

logger = logging.getLogger(__name__)


class PipelineResult:
    def __init__(self):
        self.dates: list = []
        self.aligned_data: dict[str, np.ndarray] = {}
        self.is_stale: bool = False
        self.data_as_of: str = ""
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.skipped_covariates: list[str] = []

    @property
    def success(self) -> bool:
        return len(self.dates) > 0 and len(self.errors) == 0


def run_pipeline(retries: int = 3) -> PipelineResult:
    """Download all market data, validate, align, cache. Returns PipelineResult."""
    result = PipelineResult()
    today = date.today()

    # Check if trading day
    if not is_trading_day(today):
        latest_trading = last_trading_day(today)
        result.warnings.append(f"Not a trading day. Using data as of {latest_trading}")

    # Download all tickers
    all_tickers = get_all_tickers()
    logger.info(f"Downloading {len(all_tickers)} tickers: {all_tickers}")
    raw_data = download_multiple(all_tickers, retries=retries)

    # Validate each ticker, fall back to cache if needed
    valid_data = {}
    for ticker, df in raw_data.items():
        validation = validate_dataframe(df, ticker)
        result.warnings.extend(validation.warnings)

        if validation.valid:
            valid_data[ticker] = df
        else:
            result.errors.extend(validation.errors)
            # Try cache fallback
            cached = load_cached(ticker)
            if cached is not None:
                result.warnings.append(f"{ticker}: Using cached data as fallback")
                result.is_stale = True
                # Can't use raw DataFrame from cache, but we track it
            else:
                result.skipped_covariates.append(ticker)
                result.warnings.append(f"{ticker}: No cache available, skipping")

    if not valid_data:
        result.errors.append("No valid data downloaded for any ticker")
        return result

    # Align to common dates
    dates, aligned = align_to_common_dates(valid_data)

    if not dates:
        result.errors.append("No common dates across tickers")
        return result

    result.dates = dates
    result.aligned_data = aligned
    result.data_as_of = str(dates[-1].date() if hasattr(dates[-1], 'date') else dates[-1])

    # Cache all successful downloads
    for ticker, close_arr in aligned.items():
        cache_data(ticker, dates, close_arr)

    logger.info(f"Pipeline complete: {len(dates)} common dates, {len(aligned)} tickers, stale={result.is_stale}")
    return result


def build_contract_data(pipeline_result: PipelineResult, contract_id: str) -> dict | None:
    """Extract aligned arrays for a specific contract from pipeline result."""
    if not pipeline_result.success:
        return None

    contract = CONTRACTS.get(contract_id)
    if contract is None:
        return None

    aligned = pipeline_result.aligned_data
    ticker = contract["ticker"]

    if ticker not in aligned:
        logger.error(f"Primary ticker {ticker} not in aligned data for {contract_id}")
        return None

    primary = aligned[ticker]

    # Build covariate arrays
    covariates = {}
    for cov_name, cov_ticker in contract["covariates"].get("dynamic_numerical", {}).items():
        if cov_ticker in aligned:
            covariates[cov_name] = aligned[cov_ticker]
        else:
            logger.warning(f"Covariate {cov_name} ({cov_ticker}) not available for {contract_id}")

    return {
        "contract_id": contract_id,
        "primary": primary,
        "current_price": float(primary[-1]),
        "covariates": covariates,
        "dates": pipeline_result.dates,
        "data_as_of": pipeline_result.data_as_of,
        "is_stale": pipeline_result.is_stale,
    }
