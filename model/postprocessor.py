"""
Post-processing: sanity checks, clipping, confidence assessment.
"""

import logging

import numpy as np

from config.contracts import CONTRACTS
from config.constants import (
    ASSET_CLASS_BOUNDS,
    CONFIDENCE_HIGH_MAX_SPREAD_PCT,
    CONFIDENCE_MEDIUM_MAX_SPREAD_PCT,
)

logger = logging.getLogger(__name__)


def clip_forecasts(
    point_forecast: np.ndarray,
    quantile_forecast: np.ndarray,
    contract_id: str,
    current_price: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Apply sanity clipping to forecasts:
    - Non-negative for non-negative assets
    - Cap daily moves at plausible bounds per asset class
    """
    contract = CONTRACTS[contract_id]

    # Clip negative for non-negative assets
    if not contract["can_be_negative"]:
        point_forecast = np.maximum(point_forecast, 0.0)
        quantile_forecast = np.maximum(quantile_forecast, 0.0)

    # Cap extreme moves
    max_pct = contract.get("max_daily_move_pct", ASSET_CLASS_BOUNDS.get(contract["asset_class"], 15.0))
    max_move = current_price * (max_pct / 100.0)

    for h in range(len(point_forecast)):
        # Allow cumulative moves up to sqrt(h+1) * max_daily
        cumulative_factor = np.sqrt(h + 1)
        h_max_move = max_move * cumulative_factor
        low_bound = current_price - h_max_move
        high_bound = current_price + h_max_move

        if not contract["can_be_negative"]:
            low_bound = max(0, low_bound)

        point_forecast[h] = np.clip(point_forecast[h], low_bound, high_bound)
        quantile_forecast[h] = np.clip(quantile_forecast[h], low_bound, high_bound)

    return point_forecast, quantile_forecast


def assess_confidence(
    quantile_forecast: np.ndarray,
    horizon_idx: int,
    current_price: float,
) -> str:
    """
    Assess forecast confidence based on quantile spread.
    Returns: "HIGH", "MEDIUM", or "LOW"
    """
    if horizon_idx >= quantile_forecast.shape[0]:
        return "LOW"

    q_row = quantile_forecast[horizon_idx]
    q10 = q_row[1]   # index 1 = 10th percentile
    q90 = q_row[-1]   # index -1 = 90th percentile

    if current_price < 1e-6:
        return "LOW"

    spread_pct = abs(q90 - q10) / current_price * 100

    if spread_pct < CONFIDENCE_HIGH_MAX_SPREAD_PCT:
        return "HIGH"
    elif spread_pct < CONFIDENCE_MEDIUM_MAX_SPREAD_PCT:
        return "MEDIUM"
    else:
        return "LOW"


def validate_forecast_output(
    point: np.ndarray,
    quantile: np.ndarray,
) -> tuple[bool, list[str]]:
    """Check forecast output for NaN, Inf, and other issues."""
    issues = []

    if np.isnan(point).any():
        issues.append("NaN in point forecast")
    if np.isinf(point).any():
        issues.append("Inf in point forecast")
    if np.isnan(quantile).any():
        issues.append("NaN in quantile forecast")
    if np.isinf(quantile).any():
        issues.append("Inf in quantile forecast")

    return len(issues) == 0, issues
