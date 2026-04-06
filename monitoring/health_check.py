"""
Health check endpoint logic and external ping.
"""

import logging
import sqlite3
from datetime import datetime, timedelta

from config.settings import DB_PATH, HEALTHCHECK_PING_URL
from config.constants import STALE_THRESHOLD_HOURS

logger = logging.getLogger(__name__)


def check_health() -> dict:
    """Run all health checks. Returns status dict for /health endpoint."""
    status = {
        "status": "healthy",
        "checks": {},
        "timestamp": datetime.utcnow().isoformat(),
    }

    # DB writable
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("SELECT 1")
        conn.close()
        status["checks"]["database"] = "ok"
    except Exception as e:
        status["checks"]["database"] = f"error: {e}"
        status["status"] = "unhealthy"

    # Last signal age
    try:
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT MAX(generated_at) FROM signals").fetchone()
        conn.close()
        if row and row[0]:
            last_gen = datetime.fromisoformat(row[0])
            age_hours = (datetime.utcnow() - last_gen).total_seconds() / 3600
            status["checks"]["last_signal_age_hours"] = round(age_hours, 1)
            if age_hours > STALE_THRESHOLD_HOURS:
                status["checks"]["signals"] = f"stale ({age_hours:.1f}h old)"
                status["status"] = "degraded"
            else:
                status["checks"]["signals"] = "fresh"
        else:
            status["checks"]["signals"] = "no signals yet"
    except Exception as e:
        status["checks"]["signals"] = f"error: {e}"

    # Model loaded
    try:
        from model.forecaster import _model
        status["checks"]["model"] = "loaded" if _model is not None else "not loaded"
    except Exception:
        status["checks"]["model"] = "not loaded"

    return status


def ping_external():
    """Ping external health monitoring (Healthchecks.io)."""
    if not HEALTHCHECK_PING_URL:
        return

    try:
        import urllib.request
        urllib.request.urlopen(HEALTHCHECK_PING_URL, timeout=10)
        logger.info("External health ping sent")
    except Exception as e:
        logger.error(f"External health ping failed: {e}")
