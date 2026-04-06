"""
HTML page routes: landing, dashboard, accuracy, pricing, auth pages, etc.
All routes render Jinja2 templates.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from config import settings
from config.constants import TIERS
from signals.accuracy_tracker import get_accuracy_stats
from signals.formatter import format_signal_for_web
from signals.signal_store import get_latest_signal_per_contract
from web.auth import (
    create_session,
    delete_session,
    get_current_user,
    require_auth,
    verify_password,
)
from web.subscriber_db import create_user, get_user_by_email

logger = logging.getLogger(__name__)

router = APIRouter(tags=["pages"])


def _templates():
    """Lazy import to avoid circular dependency at module level."""
    from web.app import templates
    return templates


# ── Helper ───────────────────────────────────────────────────────────────


def _render(
    template_name: str,
    request: Request,
    context: dict | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """Render a Jinja2 template with common context."""
    ctx = {
        "settings": settings,
        "tiers": TIERS,
        "base_url": settings.BASE_URL,
    }
    if context:
        ctx.update(context)
    return _templates().TemplateResponse(
        request, template_name, context=ctx, status_code=status_code
    )


# ── Public pages ─────────────────────────────────────────────────────────


@router.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    """Landing / home page."""
    user = await get_current_user(request)
    return _render("landing.html", request, {"user": user})


@router.get("/accuracy", response_class=HTMLResponse)
async def accuracy_page(request: Request):
    """Public accuracy stats page."""
    user = await get_current_user(request)
    stats = get_accuracy_stats()
    return _render("accuracy.html", request, {"user": user, "stats": stats})


@router.get("/pricing", response_class=HTMLResponse)
async def pricing_page(request: Request):
    """Pricing / plans page."""
    user = await get_current_user(request)
    return _render("pricing.html", request, {
        "user": user,
        "stripe_publishable_key": settings.STRIPE_PUBLISHABLE_KEY,
    })


@router.get("/api-docs", response_class=HTMLResponse)
async def api_docs_page(request: Request):
    """Public API documentation page."""
    user = await get_current_user(request)
    return _render("api_docs.html", request, {"user": user})


@router.get("/help", response_class=HTMLResponse)
async def help_page(request: Request):
    """Help / FAQ page."""
    user = await get_current_user(request)
    return _render("help.html", request, {"user": user})


# ── Auth-protected pages ────────────────────────────────────────────────


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Dashboard: shows all signals (auth required)."""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    all_signals = get_latest_signal_per_contract()
    tier = user.get("tier", "free")
    tier_config = TIERS.get(tier, TIERS["free"])

    # Apply tier limits
    signal_items = list(all_signals.values())
    if tier_config.get("signal_limit") is not None:
        signal_items = signal_items[: tier_config["signal_limit"]]

    formatted = [format_signal_for_web(s) for s in signal_items]

    return _render("dashboard.html", request, {
        "user": user,
        "signals": formatted,
        "tier_config": tier_config,
    })


@router.get("/account", response_class=HTMLResponse)
async def account_page(request: Request):
    """Account settings page (auth required)."""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    tier_config = TIERS.get(user.get("tier", "free"), TIERS["free"])
    return _render("account.html", request, {
        "user": user,
        "tier_config": tier_config,
    })


# ── Login / Signup / Logout ─────────────────────────────────────────────


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render login form."""
    user = await get_current_user(request)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return _render("login.html", request)


@router.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    """
    Authenticate user, create session, set cookie, redirect to dashboard.
    """
    user = get_user_by_email(email)

    if not user or not verify_password(password, user["password_hash"]):
        return _render("login.html", request, {
            "error": "Invalid email or password.",
        }, status_code=401)

    session_id, csrf_token = create_session(user["id"])

    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(
        key="signalfm_session",
        value=session_id,
        httponly=True,
        secure=settings.ENV == "production",
        samesite="lax",
        max_age=settings.JWT_EXPIRY_HOURS * 3600,
    )
    response.set_cookie(
        key="signalfm_csrf",
        value=csrf_token,
        httponly=False,  # JS needs to read this for AJAX
        secure=settings.ENV == "production",
        samesite="lax",
        max_age=settings.JWT_EXPIRY_HOURS * 3600,
    )

    return response


@router.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    """Render signup form."""
    user = await get_current_user(request)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return _render("signup.html", request)


@router.post("/signup")
async def signup_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    password_confirm: str = Form(...),
):
    """Create a new user and redirect to login."""
    # Basic validation
    if password != password_confirm:
        return _render("signup.html", request, {
            "error": "Passwords do not match.",
        }, status_code=400)

    if len(password) < 8:
        return _render("signup.html", request, {
            "error": "Password must be at least 8 characters.",
        }, status_code=400)

    try:
        create_user(email, password)
    except ValueError:
        return _render("signup.html", request, {
            "error": "An account with that email already exists.",
        }, status_code=409)

    return RedirectResponse(url="/login?registered=1", status_code=302)


@router.post("/logout")
async def logout(request: Request):
    """Clear session cookie and redirect to home."""
    session_id = request.cookies.get("signalfm_session")
    if session_id:
        delete_session(session_id)

    response = RedirectResponse(url="/", status_code=302)
    response.delete_cookie("signalfm_session")
    response.delete_cookie("signalfm_csrf")
    return response
