"""
Tests for API routes: rate limiting, auth, tier-based access.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config.constants import TIERS


def test_tier_signal_limits():
    """Free tier should have signal limit, paid tiers unlimited."""
    assert TIERS["free"]["signal_limit"] == 3
    assert TIERS["pro"]["signal_limit"] is None
    assert TIERS["premium"]["signal_limit"] is None


def test_tier_api_access():
    """Only premium tier has API access."""
    assert not TIERS["free"]["api_access"]
    assert not TIERS["pro"]["api_access"]
    assert TIERS["premium"]["api_access"]


def test_tier_pricing():
    """Verify tier pricing."""
    assert TIERS["free"]["price_monthly"] == 0
    assert TIERS["pro"]["price_monthly"] == 29
    assert TIERS["premium"]["price_monthly"] == 79


def test_api_key_prefix():
    """API keys should start with sfm_ prefix."""
    from config.constants import API_KEY_PREFIX
    assert API_KEY_PREFIX == "sfm_"


def test_rate_limits_escalate():
    """Higher tiers should have higher rate limits."""
    from config.settings import RATE_LIMIT_UNAUTH, RATE_LIMIT_FREE, RATE_LIMIT_PRO, RATE_LIMIT_PREMIUM
    assert RATE_LIMIT_UNAUTH < RATE_LIMIT_FREE
    assert RATE_LIMIT_FREE < RATE_LIMIT_PRO
    assert RATE_LIMIT_PRO < RATE_LIMIT_PREMIUM
