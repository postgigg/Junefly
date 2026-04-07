"""
API v1 endpoints: signals, accuracy, health, pipeline trigger.
All return JSON. No authentication required.
"""

import logging
import threading

from fastapi import APIRouter, HTTPException

from config.contracts import CONTRACTS
from signals.accuracy_tracker import get_accuracy_stats, reconcile_predictions
from signals.formatter import format_signal_for_api
from signals.signal_store import get_latest_signal_per_contract, get_latest_signals

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["api"])

# Track pipeline status
_pipeline_lock = threading.Lock()
_pipeline_status = {"running": False, "last_error": None, "last_result": None}


@router.get("/signals")
async def list_signals():
    """List latest signals (one per contract). Full data, no restrictions."""
    all_signals = get_latest_signal_per_contract()
    signals_list = list(all_signals.values())
    formatted = [format_signal_for_api(s) for s in signals_list]
    return {"signals": formatted, "count": len(formatted)}


@router.get("/signals/{contract}")
async def get_contract_signals(contract: str, limit: int = 10):
    """Get signals for a specific contract."""
    limit = max(1, min(limit, 50))
    signals = get_latest_signals(contract=contract, limit=limit)
    if not signals:
        raise HTTPException(status_code=404, detail=f"No signals found for {contract}")
    formatted = [format_signal_for_api(s) for s in signals]
    return {"contract": contract, "signals": formatted, "count": len(formatted)}


@router.get("/accuracy")
async def accuracy_stats():
    """Public accuracy statistics. Reconciles pending predictions first."""
    try:
        ticker_map = {cid: c["ticker"] for cid, c in CONTRACTS.items()}
        reconcile_predictions(ticker_map)
    except Exception as e:
        logger.warning("Reconciliation failed: %s", e)
    return get_accuracy_stats()


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "junefly", "version": "1.0.0"}


def _run_pipeline_thread():
    """Run the signal pipeline in a background thread."""
    try:
        from signals.daily_runner import run
        _pipeline_status["last_error"] = None
        run(force=True)
        _pipeline_status["last_result"] = "success"
        logger.info("Pipeline run completed successfully")
    except Exception as e:
        _pipeline_status["last_error"] = str(e)
        _pipeline_status["last_result"] = "failed"
        logger.exception("Pipeline run failed: %s", e)
    finally:
        _pipeline_status["running"] = False


@router.post("/run-pipeline")
async def run_pipeline():
    """Trigger signal generation. Runs in background, returns immediately."""
    with _pipeline_lock:
        if _pipeline_status["running"]:
            return {"status": "already_running", "message": "Pipeline is already running."}
        _pipeline_status["running"] = True

    thread = threading.Thread(target=_run_pipeline_thread, daemon=True)
    thread.start()

    return {"status": "started", "message": "Pipeline started. Signals will appear shortly."}


@router.get("/pipeline-status")
async def pipeline_status():
    """Check if the pipeline is currently running."""
    return {
        "running": _pipeline_status["running"],
        "last_result": _pipeline_status["last_result"],
        "last_error": _pipeline_status["last_error"],
    }
