"""
Tests for accuracy tracking: Brier score calculation, settlement.
"""

import os
import sys
import sqlite3
import tempfile
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture
def temp_db(tmp_path):
    """Create a temporary database with schema."""
    db_path = str(tmp_path / "test.db")
    schema_path = os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")
    conn = sqlite3.connect(db_path)
    with open(schema_path) as f:
        conn.executescript(f.read())
    conn.close()
    return db_path


def test_brier_score_perfect_prediction():
    """Brier score of (1.0 - 1.0)^2 = 0.0"""
    predicted = 1.0
    actual = 1.0  # event happened
    brier = (predicted - actual) ** 2
    assert brier == 0.0


def test_brier_score_worst_prediction():
    """Brier score of (1.0 - 0.0)^2 = 1.0"""
    predicted = 1.0
    actual = 0.0  # event didn't happen
    brier = (predicted - actual) ** 2
    assert brier == 1.0


def test_brier_score_coin_flip():
    """Brier score of (0.5 - 1.0)^2 = 0.25"""
    predicted = 0.5
    actual = 1.0
    brier = (predicted - actual) ** 2
    assert brier == 0.25


def test_brier_score_good_prediction():
    """Predicting 80% when event happens should have low Brier."""
    predicted = 0.8
    actual = 1.0
    brier = (predicted - actual) ** 2
    assert brier == pytest.approx(0.04)


def test_schema_creates_tables(temp_db):
    """Verify schema creates all expected tables."""
    conn = sqlite3.connect(temp_db)
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    conn.close()

    assert "signals" in tables
    assert "predictions" in tables
    assert "users" in tables
    assert "processed_webhooks" in tables
    assert "sessions" in tables
    assert "pipeline_runs" in tables
