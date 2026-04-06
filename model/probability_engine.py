"""
Convert quantile forecasts to probabilities for prediction market contracts.

Handles: interpolation, tail extrapolation, degenerate quantiles,
monotonicity enforcement, division by near-zero.
"""

import logging

import numpy as np
from scipy import stats
from sklearn.isotonic import IsotonicRegression

from config.constants import (
    QUANTILE_LEVELS,
    MIN_PROB,
    MAX_PROB,
    DENOMINATOR_THRESHOLD,
    DEGENERATE_QUANTILE_TOL,
)

logger = logging.getLogger(__name__)


def _quantile_values_from_forecast(quantile_row: np.ndarray) -> np.ndarray:
    """Extract the 9 quantile values (q10..q90) from a forecast row.
    TimesFM returns [mean, q10, q20, ..., q90] -- we skip the mean.
    """
    return quantile_row[1:]  # indices 1-9 = q10 through q90


def _is_degenerate(q_vals: np.ndarray) -> bool:
    """Check if quantiles are collapsed (all nearly equal)."""
    return np.allclose(q_vals[0], q_vals[-1], atol=DEGENERATE_QUANTILE_TOL)


def _estimate_historical_vol(prices: np.ndarray, window: int = 30) -> float:
    """Estimate annualized volatility from recent prices."""
    if len(prices) < 10:
        return 0.02  # fallback 2% daily vol
    returns = np.diff(prices[-window:]) / prices[-window:-1]
    return float(np.std(returns))


def _normal_prob_above(level: float, mean: float, std: float) -> float:
    """P(X > level) using normal distribution."""
    if std < 1e-10:
        return 1.0 if mean > level else 0.0
    return float(1.0 - stats.norm.cdf(level, loc=mean, scale=std))


def _student_t_tail_prob(level: float, q_vals: np.ndarray, quantile_levels: list[float]) -> float:
    """Extrapolate probability for levels outside the quantile range using Student-t."""
    median = q_vals[4]  # q50
    iqr = q_vals[6] - q_vals[2]  # q70 - q30

    if iqr < 1e-10:
        return MAX_PROB if level < median else MIN_PROB

    # Fit scale from IQR (for t with df=5)
    df = 5.0
    t_iqr = stats.t.ppf(0.70, df) - stats.t.ppf(0.30, df)
    scale = iqr / t_iqr

    prob_above = 1.0 - stats.t.cdf((level - median) / scale, df)
    return float(np.clip(prob_above, MIN_PROB, MAX_PROB))


def prob_above_level(
    level: float,
    quantile_row: np.ndarray,
    current_price: float,
    historical_prices: np.ndarray | None = None,
) -> float:
    """
    Estimate P(price > level) from quantile forecast.

    Args:
        level: The price threshold
        quantile_row: Single horizon row from TimesFM quantile output [mean, q10..q90]
        current_price: Current asset price (for relative threshold)
        historical_prices: For historical vol fallback

    Returns:
        Probability in [MIN_PROB, MAX_PROB]
    """
    q_vals = _quantile_values_from_forecast(quantile_row)

    # Handle degenerate quantiles -> fallback to normal distribution
    if _is_degenerate(q_vals):
        logger.warning("Degenerate quantiles detected, using historical vol fallback")
        if historical_prices is not None:
            vol = _estimate_historical_vol(historical_prices)
            mean_forecast = float(q_vals[4])  # median
            return np.clip(
                _normal_prob_above(level, mean_forecast, vol * current_price),
                MIN_PROB, MAX_PROB,
            )
        return 0.5  # no info

    # Enforce monotonicity on quantile values
    q_vals = np.sort(q_vals)

    # Level below all quantiles -> tail extrapolation (high prob above)
    if level <= q_vals[0]:
        return _student_t_tail_prob(level, q_vals, QUANTILE_LEVELS)

    # Level above all quantiles -> tail extrapolation (low prob above)
    if level >= q_vals[-1]:
        return _student_t_tail_prob(level, q_vals, QUANTILE_LEVELS)

    # Interpolate between quantiles
    for j in range(len(q_vals) - 1):
        if q_vals[j] <= level <= q_vals[j + 1]:
            denom = q_vals[j + 1] - q_vals[j]
            rel_threshold = max(DENOMINATOR_THRESHOLD, abs(current_price) * 1e-5)
            if denom < rel_threshold:
                frac = 0.5
            else:
                frac = (level - q_vals[j]) / denom
            q_low = QUANTILE_LEVELS[j]
            q_high = QUANTILE_LEVELS[j + 1]
            prob_below = q_low + frac * (q_high - q_low)
            return float(np.clip(1.0 - prob_below, MIN_PROB, MAX_PROB))

    return 0.5  # shouldn't reach here


def compute_probabilities_for_contract(
    levels: list[float],
    quantile_forecast: np.ndarray,
    horizons: list[int],
    current_price: float,
    historical_prices: np.ndarray | None = None,
) -> dict:
    """
    Compute P(above level) for all levels x horizons.

    Returns:
        {
            horizon: {
                level: prob_above,
                ...
            },
            ...
        }
    """
    result = {}
    for h in horizons:
        h_idx = h - 1  # horizon 1 = index 0
        if h_idx >= quantile_forecast.shape[0]:
            logger.warning(f"Horizon {h} exceeds forecast length {quantile_forecast.shape[0]}")
            continue

        q_row = quantile_forecast[h_idx]
        probs = {}
        for level in sorted(levels):
            probs[level] = prob_above_level(level, q_row, current_price, historical_prices)

        # Enforce monotonicity across levels: P(above L1) >= P(above L2) if L1 < L2
        sorted_levels = sorted(probs.keys())
        prob_values = [probs[l] for l in sorted_levels]

        # Isotonic regression (decreasing) to enforce monotonicity
        if len(prob_values) > 1:
            ir = IsotonicRegression(increasing=False, y_min=MIN_PROB, y_max=MAX_PROB)
            mono_probs = ir.fit_transform(range(len(prob_values)), prob_values)
            for i, level in enumerate(sorted_levels):
                probs[level] = float(mono_probs[i])

        result[h] = probs

    return result
