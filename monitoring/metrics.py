"""
Simple metrics tracking: pipeline latency, error rates, cache hit rates.
Stores in SQLite for dashboard display.
"""

import logging
import sqlite3
from datetime import datetime

from config.settings import DB_PATH

logger = logging.getLogger(__name__)


def get_pipeline_stats(days: int = 7) -> dict:
    """Get pipeline run statistics for the last N days."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

        cutoff = datetime.utcnow().isoformat()

        rows = conn.execute(
            """SELECT status, COUNT(*) as count, AVG(duration_seconds) as avg_duration,
                      MAX(duration_seconds) as max_duration
               FROM pipeline_runs
               WHERE started_at > datetime('now', ?)
               GROUP BY status""",
            (f"-{days} days",),
        ).fetchall()

        stats = {
            "period_days": days,
            "runs": {},
            "total_runs": 0,
        }
        for row in rows:
            stats["runs"][row["status"]] = {
                "count": row["count"],
                "avg_duration_s": round(row["avg_duration"], 1) if row["avg_duration"] else 0,
                "max_duration_s": round(row["max_duration"], 1) if row["max_duration"] else 0,
            }
            stats["total_runs"] += row["count"]

        # Recent errors
        errors = conn.execute(
            """SELECT started_at, errors FROM pipeline_runs
               WHERE status = 'FAILED' AND started_at > datetime('now', ?)
               ORDER BY started_at DESC LIMIT 5""",
            (f"-{days} days",),
        ).fetchall()
        stats["recent_errors"] = [{"at": r["started_at"], "errors": r["errors"]} for r in errors]

        conn.close()
        return stats
    except Exception as e:
        logger.error(f"Failed to get pipeline stats: {e}")
        return {}
