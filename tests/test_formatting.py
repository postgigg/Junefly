"""
Tests for signal formatting: web, API, Discord.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from signals.formatter import format_signal_for_web, format_signal_for_api, format_signal_for_discord


@pytest.fixture
def sample_signal():
    return {
        "id": "test-123",
        "contract": "WTIOIL",
        "generated_at": "2026-04-06T17:30:00",
        "data_as_of": "2026-04-06",
        "is_stale": False,
        "current_price": 67.42,
        "point_forecasts": {"1": 67.85, "5": 68.20},
        "quantile_forecasts": {"1": [67.85, 66.0, 66.5, 67.0, 67.3, 67.8, 68.1, 68.5, 69.0, 69.5]},
        "probabilities": {"1": {"65.0": 0.92, "66.0": 0.85, "67.0": 0.62, "68.0": 0.35, "69.0": 0.15}},
        "covariates_snapshot": {"vix": 23.4, "dxy": 100.1},
        "confidence": {"1": "HIGH", "5": "MEDIUM"},
        "created_at": "2026-04-06T17:30:00",
    }


def test_format_web_has_contract_name(sample_signal):
    result = format_signal_for_web(sample_signal)
    assert result["contract_name"] == "WTI Crude Oil"


def test_format_web_has_horizons(sample_signal):
    result = format_signal_for_web(sample_signal)
    assert len(result["horizons_formatted"]) > 0


def test_format_web_prob_bars(sample_signal):
    result = format_signal_for_web(sample_signal)
    h = result["horizons_formatted"][0]
    assert len(h["bars"]) == 5


def test_format_api_free_tier(sample_signal):
    result = format_signal_for_api(sample_signal, tier="free")
    assert "quantile_forecasts" not in result
    assert "probabilities" in result


def test_format_api_premium_tier(sample_signal):
    result = format_signal_for_api(sample_signal, tier="premium")
    assert "quantile_forecasts" in result
    assert "covariates_snapshot" in result


def test_format_discord(sample_signal):
    result = format_signal_for_discord(sample_signal)
    assert "title" in result
    assert "probability_lines" in result
    assert "WTIOIL" not in result["title"]  # should use readable name
    assert "WTI" in result["title"]


def test_discord_embed_char_limit(sample_signal):
    """Discord embeds have a 6000 char total limit."""
    result = format_signal_for_discord(sample_signal)
    total_chars = len(result.get("title", "")) + len(result.get("description", "")) + len(result.get("probability_lines", ""))
    assert total_chars < 5500
