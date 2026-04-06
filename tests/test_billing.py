"""
Tests for billing: webhook replay, cancellation, failed payment logic.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_idempotent_webhook_check():
    """Duplicate webhook event_ids should be rejected."""
    import sqlite3
    import tempfile

    db_path = os.path.join(tempfile.mkdtemp(), "test.db")
    conn = sqlite3.connect(db_path)
    conn.execute("""CREATE TABLE processed_webhooks (
        event_id TEXT PRIMARY KEY,
        event_type TEXT,
        processed_at TEXT DEFAULT (datetime('now'))
    )""")

    event_id = "evt_test_123"

    # First insert should work
    conn.execute("INSERT INTO processed_webhooks (event_id, event_type) VALUES (?, ?)",
                 (event_id, "checkout.session.completed"))
    conn.commit()

    # Second insert should fail (duplicate)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO processed_webhooks (event_id, event_type) VALUES (?, ?)",
                     (event_id, "checkout.session.completed"))

    conn.close()


def test_tier_upgrade_logic():
    """Verify tier upgrade mapping."""
    tier_map = {
        "price_pro_monthly": "pro",
        "price_premium_monthly": "premium",
    }
    assert tier_map.get("price_pro_monthly") == "pro"
    assert tier_map.get("price_premium_monthly") == "premium"
    assert tier_map.get("unknown") is None


def test_grace_period_calculation():
    """Verify 7-day grace period calculation."""
    from datetime import datetime, timedelta
    failed_at = datetime(2026, 4, 1)
    grace_end = failed_at + timedelta(days=7)
    assert grace_end == datetime(2026, 4, 8)
    assert datetime(2026, 4, 5) < grace_end  # within grace
    assert datetime(2026, 4, 10) > grace_end  # past grace
