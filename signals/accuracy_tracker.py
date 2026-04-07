"""
Accuracy tracking: log predictions, score against actuals, compute Brier score.
"""

import json
import logging
import sqlite3
import uuid
from datetime import date, datetime

import numpy as np
import yfinance as yf

from config.settings import DB_PATH
from config.constants import RECONCILIATION_RETRY_DAYS
from config.holidays import trading_days_ahead

logger = logging.getLogger(__name__)


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def log_predictions(
    signal_id: str,
    contract: str,
    probabilities: dict,
    data_as_of: str,
):
    """
    Log individual predictions for later accuracy scoring.
    probabilities: {horizon: {level: prob_above}}
    """
    conn = _get_conn()
    count = 0
    for horizon_str, level_probs in probabilities.items():
        horizon = int(horizon_str)
        target_date = trading_days_ahead(date.fromisoformat(data_as_of), horizon)

        for level_str, prob in level_probs.items():
            pred_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO predictions
                   (id, signal_id, contract, level, horizon_days,
                    predicted_prob_above, target_trading_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (pred_id, signal_id, contract, float(level_str), horizon,
                 prob, target_date.isoformat()),
            )
            count += 1

    conn.commit()
    conn.close()
    logger.info(f"Logged {count} predictions for signal {signal_id}")


def reconcile_predictions(ticker_map: dict[str, str]):
    """
    Check PENDING predictions whose target_trading_date has passed.
    Pull actual price, compute Brier score.

    ticker_map: {contract_id: yfinance_ticker}
    """
    conn = _get_conn()
    today = date.today()

    pending = conn.execute(
        "SELECT * FROM predictions WHERE settlement_status = 'PENDING' AND target_trading_date <= ?",
        (today.isoformat(),),
    ).fetchall()

    if not pending:
        logger.info("No pending predictions to reconcile")
        conn.close()
        return

    logger.info(f"Reconciling {len(pending)} pending predictions")

    # Group by contract + target_date to minimize downloads
    targets = {}
    for row in pending:
        key = (row["contract"], row["target_trading_date"])
        if key not in targets:
            targets[key] = []
        targets[key].append(dict(row))

    for (contract, target_date_str), preds in targets.items():
        ticker = ticker_map.get(contract)
        if not ticker:
            continue

        # Download actual price for target date
        actual_price = _get_actual_price(ticker, target_date_str)
        if actual_price is None:
            # Check if we should mark as UNRESOLVED
            target_date = date.fromisoformat(target_date_str)
            days_waiting = (today - target_date).days
            if days_waiting > RECONCILIATION_RETRY_DAYS:
                for pred in preds:
                    conn.execute(
                        "UPDATE predictions SET settlement_status = 'UNRESOLVED' WHERE id = ?",
                        (pred["id"],),
                    )
                logger.warning(f"Marked {len(preds)} predictions as UNRESOLVED for {contract} on {target_date_str}")
            continue

        # Score each prediction
        now = datetime.utcnow().isoformat()
        for pred in preds:
            level = pred["level"]
            predicted_prob = pred["predicted_prob_above"]
            actual_above = 1.0 if actual_price > level else 0.0
            actual_outcome = "ABOVE" if actual_price > level else "BELOW"
            brier = (predicted_prob - actual_above) ** 2

            conn.execute(
                """UPDATE predictions SET
                   settlement_status = 'SETTLED',
                   actual_outcome = ?,
                   actual_price = ?,
                   brier_score = ?,
                   settled_at = ?
                   WHERE id = ?""",
                (actual_outcome, actual_price, brier, now, pred["id"]),
            )

        logger.info(f"Settled {len(preds)} predictions for {contract} on {target_date_str} (actual: ${actual_price:.2f})")

    conn.commit()
    conn.close()


def _get_actual_price(ticker: str, date_str: str) -> float | None:
    """Get actual closing price for a given date."""
    try:
        df = yf.download(ticker, start=date_str, end=date_str, progress=False)
        if df is not None and not df.empty:
            return float(df["Close"].values.flatten()[-1])
    except Exception as e:
        logger.error(f"Failed to get actual price for {ticker} on {date_str}: {e}")
    return None


def get_accuracy_stats() -> dict:
    """Compute overall accuracy statistics."""
    conn = _get_conn()

    # Overall counts
    total = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    settled = conn.execute("SELECT COUNT(*) FROM predictions WHERE settlement_status = 'SETTLED'").fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM predictions WHERE settlement_status = 'PENDING'").fetchone()[0]

    stats = {
        "total_predictions": total,
        "settled": settled,
        "pending": pending,
        "brier_score": None,
        "calibration": {},
        "by_contract": {},
        "by_horizon": {},
        "recent": [],
    }

    # Recent predictions (last 50, including PENDING)
    rows = conn.execute(
        """SELECT contract, level, horizon_days, predicted_prob_above,
                  actual_outcome, actual_price, brier_score, target_trading_date,
                  settlement_status
           FROM predictions
           ORDER BY
             CASE WHEN settlement_status = 'PENDING' THEN 0 ELSE 1 END,
             target_trading_date DESC,
             settled_at DESC
           LIMIT 50"""
    ).fetchall()
    stats["recent"] = [dict(r) for r in rows]

    if settled == 0:
        conn.close()
        return stats

    # Overall Brier score
    row = conn.execute(
        "SELECT AVG(brier_score) FROM predictions WHERE settlement_status = 'SETTLED'"
    ).fetchone()
    stats["brier_score"] = round(row[0], 4) if row[0] else None

    # Calibration buckets (deciles)
    rows = conn.execute(
        """SELECT
            CAST(predicted_prob_above * 10 AS INTEGER) as bucket,
            COUNT(*) as n,
            SUM(CASE WHEN actual_outcome = 'ABOVE' THEN 1 ELSE 0 END) as hits
           FROM predictions WHERE settlement_status = 'SETTLED'
           GROUP BY bucket ORDER BY bucket"""
    ).fetchall()
    for row in rows:
        bucket_label = f"{row[0] * 10}-{(row[0] + 1) * 10}%"
        stats["calibration"][bucket_label] = {
            "count": row["n"],
            "actual_rate": round(row["hits"] / row["n"], 3) if row["n"] > 0 else 0,
        }

    # By contract
    rows = conn.execute(
        """SELECT contract, COUNT(*) as n, AVG(brier_score) as avg_brier
           FROM predictions WHERE settlement_status = 'SETTLED'
           GROUP BY contract"""
    ).fetchall()
    for row in rows:
        stats["by_contract"][row["contract"]] = {
            "count": row["n"],
            "brier_score": round(row["avg_brier"], 4),
        }

    # By horizon
    rows = conn.execute(
        """SELECT horizon_days, COUNT(*) as n, AVG(brier_score) as avg_brier
           FROM predictions WHERE settlement_status = 'SETTLED'
           GROUP BY horizon_days ORDER BY horizon_days"""
    ).fetchall()
    for row in rows:
        stats["by_horizon"][str(row["horizon_days"])] = {
            "count": row["n"],
            "brier_score": round(row["avg_brier"], 4),
        }

    conn.close()
    return stats
