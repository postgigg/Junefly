"""
Main pipeline orchestrator. Run daily after market close.
"""

import json
import logging
import os
import sys
import time
import uuid
from datetime import date, datetime

import numpy as np

# Ensure project root is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config.contracts import CONTRACTS
from config.holidays import is_trading_day
from config.settings import PIPELINE_LOCK_PATH, DB_PATH
from data.pipeline import run_pipeline, build_contract_data
from model.forecaster import load_model, forecast_with_covariates
from model.covariate_builder import build_covariates_for_contract, get_covariate_snapshot
from model.probability_engine import compute_probabilities_for_contract
from model.postprocessor import clip_forecasts, assess_confidence, validate_forecast_output
from signals.signal_store import init_db, store_signal
from signals.accuracy_tracker import log_predictions, reconcile_predictions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def acquire_lock() -> bool:
    """Acquire file-based lock to prevent overlapping runs."""
    try:
        if os.path.exists(PIPELINE_LOCK_PATH):
            # Check if lock is stale (>2 hours old)
            age = time.time() - os.path.getmtime(PIPELINE_LOCK_PATH)
            if age > 7200:
                logger.warning(f"Stale lock detected ({age:.0f}s old), removing")
                os.remove(PIPELINE_LOCK_PATH)
            else:
                logger.error("Pipeline lock held, skipping run")
                return False
        with open(PIPELINE_LOCK_PATH, "w") as f:
            f.write(str(os.getpid()))
        return True
    except Exception as e:
        logger.error(f"Failed to acquire lock: {e}")
        return False


def release_lock():
    """Release the pipeline lock."""
    try:
        if os.path.exists(PIPELINE_LOCK_PATH):
            os.remove(PIPELINE_LOCK_PATH)
    except Exception:
        pass


def run(force: bool = False):
    """Main daily pipeline run. Set force=True to skip trading-day check."""
    run_id = str(uuid.uuid4())
    start_time = time.time()
    logger.info(f"=== Pipeline run {run_id} started ===")

    today = date.today()

    # Initialize DB
    init_db()

    # Check trading day (skip if forced)
    if not force and not is_trading_day(today):
        logger.info(f"{today} is not a trading day, skipping")
        return

    # Acquire lock
    if not acquire_lock():
        return

    try:
        # Step 1: Reconcile yesterday's predictions
        logger.info("Step 1: Reconciling pending predictions...")
        ticker_map = {cid: c["ticker"] for cid, c in CONTRACTS.items()}
        reconcile_predictions(ticker_map)

        # Step 2: Download and validate data
        logger.info("Step 2: Running data pipeline...")
        pipeline_result = run_pipeline()

        if not pipeline_result.success:
            logger.error(f"Pipeline failed: {pipeline_result.errors}")
            _log_pipeline_run(run_id, start_time, "FAILED", 0, pipeline_result.errors, pipeline_result.warnings)
            return

        for w in pipeline_result.warnings:
            logger.warning(f"Pipeline warning: {w}")

        # Step 3: Load model
        logger.info("Step 3: Loading model...")
        load_model()

        # Step 4: Generate signals for each contract
        contracts_processed = 0
        all_errors = list(pipeline_result.errors)

        for contract_id, contract_def in CONTRACTS.items():
            logger.info(f"Step 4: Processing {contract_id}...")

            try:
                # Build contract data
                contract_data = build_contract_data(pipeline_result, contract_id)
                if contract_data is None:
                    logger.warning(f"Skipping {contract_id}: no data available")
                    continue

                current_price = contract_data["current_price"]
                horizons = contract_def["horizons"]
                max_horizon = max(horizons)

                # Build covariates
                dyn_num = build_covariates_for_contract(contract_data, max_horizon)

                # Run inference
                logger.info(f"  Running inference for {contract_id}...")
                point_list, quant_list = forecast_with_covariates(
                    inputs=[contract_data["primary"].tolist()],
                    dynamic_numerical=dyn_num,
                    horizon=max_horizon,
                )

                point = np.array(point_list[0])
                quant = np.array(quant_list[0])

                # Validate
                valid, issues = validate_forecast_output(point, quant)
                if not valid:
                    logger.error(f"  Forecast validation failed for {contract_id}: {issues}")
                    all_errors.extend(issues)
                    continue

                # Post-process
                point, quant = clip_forecasts(point, quant, contract_id, current_price)

                # Compute probabilities
                levels = contract_def["levels"](current_price)
                probabilities = compute_probabilities_for_contract(
                    levels=levels,
                    quantile_forecast=quant,
                    horizons=horizons,
                    current_price=current_price,
                    historical_prices=contract_data["primary"],
                )

                # Assess confidence per horizon
                confidence = {}
                for h in horizons:
                    confidence[str(h)] = assess_confidence(quant, h - 1, current_price)

                # Build point forecast dict
                point_dict = {str(h): float(point[h - 1]) for h in horizons}

                # Build quantile dict
                quant_dict = {}
                for h in horizons:
                    quant_dict[str(h)] = quant[h - 1].tolist()

                # Covariate snapshot
                cov_snapshot = get_covariate_snapshot(contract_data)

                # Store signal
                signal_id = store_signal(
                    contract=contract_id,
                    data_as_of=pipeline_result.data_as_of,
                    is_stale=pipeline_result.is_stale,
                    point_forecasts=point_dict,
                    quantile_forecasts=quant_dict,
                    probabilities={str(k): {str(lv): p for lv, p in v.items()} for k, v in probabilities.items()},
                    covariates_snapshot=cov_snapshot,
                    confidence=confidence,
                    current_price=current_price,
                )

                # Log predictions for accuracy tracking
                log_predictions(
                    signal_id=signal_id,
                    contract=contract_id,
                    probabilities={str(k): {str(lv): p for lv, p in v.items()} for k, v in probabilities.items()},
                    data_as_of=pipeline_result.data_as_of,
                )

                contracts_processed += 1
                logger.info(f"  {contract_id} complete: signal {signal_id}")

            except Exception as e:
                logger.exception(f"Error processing {contract_id}: {e}")
                all_errors.append(f"{contract_id}: {str(e)}")

        # Log pipeline run
        _log_pipeline_run(run_id, start_time, "SUCCESS", contracts_processed, all_errors, pipeline_result.warnings)

        duration = time.time() - start_time
        logger.info(f"=== Pipeline complete: {contracts_processed}/{len(CONTRACTS)} contracts in {duration:.1f}s ===")

    finally:
        release_lock()


def _log_pipeline_run(run_id, start_time, status, contracts, errors, warnings):
    """Log pipeline run to DB."""
    import sqlite3
    try:
        conn = sqlite3.connect(DB_PATH)
        duration = time.time() - start_time
        conn.execute(
            """INSERT INTO pipeline_runs (id, started_at, completed_at, status, contracts_processed, errors, warnings, duration_seconds)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, datetime.utcfromtimestamp(start_time).isoformat(),
             datetime.utcnow().isoformat(), status, contracts,
             json.dumps(errors), json.dumps(warnings), duration),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to log pipeline run: {e}")


if __name__ == "__main__":
    run()
