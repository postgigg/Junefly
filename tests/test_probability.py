"""
Tests for probability engine: degenerate quantiles, tail extrapolation, monotonicity.
"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from model.probability_engine import (
    prob_above_level,
    compute_probabilities_for_contract,
    _is_degenerate,
    _student_t_tail_prob,
)
from config.constants import MIN_PROB, MAX_PROB


def _make_quantile_row(q10=60, q90=80):
    """Build a fake quantile row [mean, q10, q20, ..., q90]."""
    q_vals = np.linspace(q10, q90, 9)
    mean = q_vals.mean()
    return np.concatenate([[mean], q_vals])


# ── Degenerate quantile detection ─────────────────────────────────────────

def test_degenerate_all_equal():
    assert _is_degenerate(np.full(9, 70.0))

def test_not_degenerate():
    assert not _is_degenerate(np.linspace(60, 80, 9))


# ── Basic probability ────────────────────────────────────────────────────

def test_prob_above_below_range():
    q_row = _make_quantile_row(60, 80)
    prob = prob_above_level(55.0, q_row, current_price=70.0)
    assert prob > 0.9  # well below range, high prob above

def test_prob_above_above_range():
    q_row = _make_quantile_row(60, 80)
    prob = prob_above_level(85.0, q_row, current_price=70.0)
    assert prob < 0.1  # well above range, low prob above

def test_prob_above_midrange():
    q_row = _make_quantile_row(60, 80)
    prob = prob_above_level(70.0, q_row, current_price=70.0)
    assert 0.3 < prob < 0.7  # middle should be around 50%

def test_prob_bounds():
    q_row = _make_quantile_row(60, 80)
    for level in [40, 50, 60, 70, 80, 90, 100]:
        prob = prob_above_level(float(level), q_row, current_price=70.0)
        assert MIN_PROB <= prob <= MAX_PROB


# ── Degenerate fallback ──────────────────────────────────────────────────

def test_degenerate_returns_midrange():
    q_row = np.concatenate([[70.0], np.full(9, 70.0)])
    prob = prob_above_level(70.0, q_row, current_price=70.0)
    assert 0.3 < prob < 0.7  # should default to ~0.5

def test_degenerate_with_history():
    q_row = np.concatenate([[70.0], np.full(9, 70.0)])
    prices = np.random.randn(100).cumsum() + 70
    prob = prob_above_level(68.0, q_row, current_price=70.0, historical_prices=prices)
    assert MIN_PROB <= prob <= MAX_PROB


# ── Tail extrapolation ────────────────────────────────────────────────────

def test_tail_prob_far_below():
    q_vals = np.linspace(60, 80, 9)
    prob = _student_t_tail_prob(40.0, q_vals, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    assert prob > 0.9

def test_tail_prob_far_above():
    q_vals = np.linspace(60, 80, 9)
    prob = _student_t_tail_prob(100.0, q_vals, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    assert prob < 0.1


# ── Monotonicity across levels ────────────────────────────────────────────

def test_monotonicity():
    q_row = _make_quantile_row(60, 80)
    levels = [62, 64, 66, 68, 70, 72, 74, 76, 78]
    probs = compute_probabilities_for_contract(
        levels=levels,
        quantile_forecast=np.stack([q_row] * 5),  # 5 horizons
        horizons=[1, 2, 3, 4, 5],
        current_price=70.0,
    )
    for h, h_probs in probs.items():
        sorted_levels = sorted(h_probs.keys())
        prob_values = [h_probs[l] for l in sorted_levels]
        # P(above) should decrease as level increases
        for i in range(len(prob_values) - 1):
            assert prob_values[i] >= prob_values[i + 1], \
                f"Non-monotonic at horizon {h}: P(>{sorted_levels[i]})={prob_values[i]} > P(>{sorted_levels[i+1]})={prob_values[i+1]}"


# ── Quantile crossing (unsorted input) ───────────────────────────────────

def test_crossing_quantiles_handled():
    # Deliberately unsorted quantiles
    q_vals = np.array([70, 75, 65, 72, 68, 78, 63, 80, 60])
    q_row = np.concatenate([[70.0], q_vals])
    # Should not raise, prob should be valid
    prob = prob_above_level(70.0, q_row, current_price=70.0)
    assert MIN_PROB <= prob <= MAX_PROB
