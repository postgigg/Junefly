"""
API v1 endpoints: signals, accuracy, health.
All return JSON. Tier-based access limits are enforced.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from config import settings
from config.constants import TIERS
from signals.accuracy_tracker import get_accuracy_stats
from signals.formatter import format_signal_for_api
from signals.signal_store import get_latest_signal_per_contract, get_latest_signals
from web.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["api"])


# ── GET /api/v1/signals ──────────────────────────────────────────────────


@router.get("/signals")
async def list_signals(request: Request):
    """
    List latest signals (one per contract).

    - Authenticated users with paid tiers see all contracts.
    - Authenticated free users see top N signals (FREE_SIGNAL_LIMIT).
    - Unauthenticated users see top N signals with limited fields.
    """
    user = await get_current_user(request)
    tier = user["tier"] if user else "free"
    limit = settings.FREE_SIGNAL_LIMIT

    all_signals = get_latest_signal_per_contract()
    signals_list = list(all_signals.values())

    # Tier-based access: free users only see a limited set
    tier_config = TIERS.get(tier, TIERS["free"])
    if tier_config.get("signal_limit") is not None:
        signals_list = signals_list[: tier_config["signal_limit"]]

    formatted = [format_signal_for_api(s, tier=tier) for s in signals_list]

    return {
        "signals": formatted,
        "count": len(formatted),
        "tier": tier,
        "limited": tier_config.get("signal_limit") is not None,
    }


# ── GET /api/v1/signals/{contract} ──────────────────────────────────────


@router.get("/signals/{contract}")
async def get_contract_signals(
    contract: str,
    request: Request,
    limit: int = 10,
):
    """
    Get signals for a specific contract.

    Auth required for full data; free tier gets limited fields.
    """
    user = await get_current_user(request)
    tier = user["tier"] if user else "free"

    # Free / unauth users can only query if this contract is in the top N
    tier_config = TIERS.get(tier, TIERS["free"])
    if tier_config.get("signal_limit") is not None:
        all_signals = get_latest_signal_per_contract()
        allowed_contracts = list(all_signals.keys())[: tier_config["signal_limit"]]
        if contract not in allowed_contracts:
            raise HTTPException(
                status_code=403,
                detail=f"Upgrade required to access {contract}. "
                f"Free tier is limited to {tier_config['signal_limit']} contracts.",
            )

    # Clamp limit
    limit = max(1, min(limit, 50))

    signals = get_latest_signals(contract=contract, limit=limit)
    if not signals:
        raise HTTPException(status_code=404, detail=f"No signals found for {contract}")

    formatted = [format_signal_for_api(s, tier=tier) for s in signals]

    return {
        "contract": contract,
        "signals": formatted,
        "count": len(formatted),
        "tier": tier,
    }


# ── GET /api/v1/accuracy ────────────────────────────────────────────────


@router.get("/accuracy")
async def accuracy_stats():
    """
    Public accuracy statistics. No authentication required.
    Returns Brier scores, calibration data, and per-contract breakdowns.
    """
    stats = get_accuracy_stats()
    return stats


# ── GET /api/v1/health ───────────────────────────────────────────────────


@router.get("/health")
async def health_check():
    """
    Health check endpoint. Returns basic service status.
    """
    return {
        "status": "ok",
        "service": "signalfm-api",
        "version": "1.0.0",
    }
