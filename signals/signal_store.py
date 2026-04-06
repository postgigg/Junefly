"""
Read/write signals to SQLite.
"""

import json
import logging
import sqlite3
import uuid
from datetime import datetime

from config.settings import DB_PATH

logger = logging.getLogger(__name__)


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database from schema."""
    import os
    schema_path = os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")
    conn = _get_conn()
    with open(schema_path) as f:
        conn.executescript(f.read())
    conn.close()
    logger.info("Database initialized")


def store_signal(
    contract: str,
    data_as_of: str,
    is_stale: bool,
    point_forecasts: dict,
    quantile_forecasts: dict,
    probabilities: dict,
    covariates_snapshot: dict,
    confidence: dict,
    current_price: float,
) -> str:
    """Store a signal and return its ID."""
    signal_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    conn = _get_conn()
    conn.execute(
        """INSERT INTO signals
           (id, contract, generated_at, data_as_of, is_stale,
            point_forecasts, quantile_forecasts, probabilities,
            covariates_snapshot, confidence, current_price)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            signal_id, contract, now, data_as_of, is_stale,
            json.dumps(point_forecasts),
            json.dumps(quantile_forecasts, default=_numpy_serializer),
            json.dumps(probabilities),
            json.dumps(covariates_snapshot),
            json.dumps(confidence),
            current_price,
        ),
    )
    conn.commit()
    conn.close()
    logger.info(f"Stored signal {signal_id} for {contract}")
    return signal_id


def _numpy_serializer(obj):
    """JSON serializer for numpy types."""
    import numpy as np
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Not serializable: {type(obj)}")


def get_latest_signals(contract: str = None, limit: int = 20) -> list[dict]:
    """Get latest signals, optionally filtered by contract."""
    conn = _get_conn()
    if contract:
        rows = conn.execute(
            "SELECT * FROM signals WHERE contract = ? ORDER BY generated_at DESC LIMIT ?",
            (contract, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT * FROM signals WHERE id IN (
                SELECT id FROM signals GROUP BY contract
                ORDER BY generated_at DESC
            ) ORDER BY generated_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    conn.close()
    return [_row_to_signal(row) for row in rows]


def get_latest_signal_per_contract() -> dict[str, dict]:
    """Get the most recent signal for each contract."""
    conn = _get_conn()
    rows = conn.execute(
        """SELECT s.* FROM signals s
           INNER JOIN (
               SELECT contract, MAX(generated_at) as max_gen
               FROM signals GROUP BY contract
           ) latest ON s.contract = latest.contract AND s.generated_at = latest.max_gen
           ORDER BY s.contract"""
    ).fetchall()
    conn.close()
    return {row["contract"]: _row_to_signal(row) for row in rows}


def get_signal_by_id(signal_id: str) -> dict | None:
    """Get a signal by ID."""
    conn = _get_conn()
    row = conn.execute("SELECT * FROM signals WHERE id = ?", (signal_id,)).fetchone()
    conn.close()
    return _row_to_signal(row) if row else None


def _row_to_signal(row) -> dict:
    """Convert a DB row to a signal dict."""
    return {
        "id": row["id"],
        "contract": row["contract"],
        "generated_at": row["generated_at"],
        "data_as_of": row["data_as_of"],
        "is_stale": bool(row["is_stale"]),
        "point_forecasts": json.loads(row["point_forecasts"] or "{}"),
        "quantile_forecasts": json.loads(row["quantile_forecasts"] or "{}"),
        "probabilities": json.loads(row["probabilities"] or "{}"),
        "covariates_snapshot": json.loads(row["covariates_snapshot"] or "{}"),
        "confidence": json.loads(row["confidence"] or "{}"),
        "current_price": row["current_price"],
        "created_at": row["created_at"],
    }
