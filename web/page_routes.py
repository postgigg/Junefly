"""
HTML page routes: landing, dashboard, accuracy, api-docs, help.
All routes render Jinja2 templates. No authentication required.
"""

import logging
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from config import settings
from config.contracts import CONTRACTS, get_contract_ids
from signals.accuracy_tracker import get_accuracy_stats, reconcile_predictions
from signals.formatter import format_signal_for_web
from signals.signal_store import get_latest_signal_per_contract

logger = logging.getLogger(__name__)

router = APIRouter(tags=["pages"])


def _templates():
    """Lazy import to avoid circular dependency at module level."""
    from web.app import templates
    return templates


def _render(
    template_name: str,
    request: Request,
    context: dict | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """Render a Jinja2 template with common context."""
    ctx = {"base_url": settings.BASE_URL}
    if context:
        ctx.update(context)
    return _templates().TemplateResponse(
        request, template_name, context=ctx, status_code=status_code
    )


# ── Public pages ─────────────────────────────────────────────────────────


@router.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    """Landing / home page — self-contained template."""
    return _templates().TemplateResponse(request, "landing.html")


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Dashboard: shows all signals, no restrictions."""
    all_signals = get_latest_signal_per_contract()
    signal_items = list(all_signals.values())
    formatted = [format_signal_for_web(s) for s in signal_items]

    # Compute freshness
    now = datetime.now(timezone.utc)
    data_fresh = False
    updated_ago = "never"
    stale_warning = False
    stale_data_as_of = ""

    if signal_items:
        latest_gen = max(s["generated_at"] for s in signal_items)
        try:
            gen_dt = datetime.fromisoformat(latest_gen)
            if gen_dt.tzinfo is None:
                gen_dt = gen_dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            gen_dt = now

        delta = now - gen_dt
        hours = delta.total_seconds() / 3600
        data_fresh = hours < 24
        stale_warning = not data_fresh

        if stale_warning:
            stale_data_as_of = signal_items[0].get("data_as_of", "unknown")

        if hours < 1:
            minutes = int(delta.total_seconds() / 60)
            updated_ago = f"{minutes} min ago"
        elif hours < 24:
            updated_ago = f"{int(hours)} hours ago"
        else:
            updated_ago = f"{int(hours / 24)} days ago"

    # Next update time (next occurrence of PIPELINE_SCHEDULE at ET)
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(settings.PIPELINE_TIMEZONE)
    except Exception:
        tz = timezone(timedelta(hours=-4))  # fallback EDT

    et_now = now.astimezone(tz)
    schedule_time = time(settings.PIPELINE_SCHEDULE_HOUR, settings.PIPELINE_SCHEDULE_MINUTE)
    next_update = et_now.replace(
        hour=schedule_time.hour, minute=schedule_time.minute, second=0, microsecond=0
    )
    if next_update <= et_now:
        next_update += timedelta(days=1)
    # Skip weekends
    while next_update.weekday() >= 5:
        next_update += timedelta(days=1)
    next_update_iso = next_update.isoformat()

    # Market open check (weekday, 9:30-16:00 ET)
    market_open = (
        et_now.weekday() < 5
        and time(9, 30) <= et_now.time() <= time(16, 0)
    )

    # Accuracy stats
    accuracy_stats = get_accuracy_stats()

    return _render("dashboard.html", request, {
        "signals": formatted,
        "data_fresh": data_fresh,
        "updated_ago": updated_ago,
        "next_update_iso": next_update_iso,
        "market_open": market_open,
        "stale_warning": stale_warning,
        "stale_data_as_of": stale_data_as_of,
        "contract_ids": get_contract_ids(),
        "accuracy_stats": accuracy_stats,
    })


@router.get("/accuracy", response_class=HTMLResponse)
async def accuracy_page(request: Request):
    """Public accuracy stats page. Reconciles pending predictions first."""
    try:
        ticker_map = {cid: c["ticker"] for cid, c in CONTRACTS.items()}
        reconcile_predictions(ticker_map)
    except Exception as e:
        logger.warning("Reconciliation failed: %s", e)
    stats = get_accuracy_stats()
    return _render("accuracy.html", request, {"stats": stats})


@router.get("/api-docs", response_class=HTMLResponse)
async def api_docs_page(request: Request):
    """API documentation page."""
    return _render("api_docs.html", request)


@router.get("/help", response_class=HTMLResponse)
async def help_page(request: Request):
    """Help / FAQ page."""
    return _render("help.html", request)
