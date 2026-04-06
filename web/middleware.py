"""
Security middleware: rate limiting, security headers, CSRF validation,
and request body size limits.
"""

import logging
import time
from collections import defaultdict
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import settings
from config.constants import (
    LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    RATE_LIMIT_WINDOW_SECONDS,
    SESSION_COOKIE_NAME,
)
from web.auth import hash_api_key, validate_csrf_token, validate_session

logger = logging.getLogger(__name__)

# Maximum request body size: 1 MB
MAX_BODY_SIZE = 1 * 1024 * 1024


# ── Rate limiter (in-memory sliding window) ──────────────────────────────


class _SlidingWindowCounter:
    """Per-key sliding window rate limiter."""

    def __init__(self) -> None:
        # key -> list of request timestamps
        self._requests: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """
        Check if a request is allowed.
        Returns (allowed, retry_after_seconds).
        """
        now = time.monotonic()
        cutoff = now - window_seconds

        # Prune old entries
        timestamps = self._requests[key]
        self._requests[key] = [t for t in timestamps if t > cutoff]
        timestamps = self._requests[key]

        if len(timestamps) >= limit:
            oldest = timestamps[0]
            retry_after = int(oldest + window_seconds - now) + 1
            return False, max(retry_after, 1)

        timestamps.append(now)
        return True, 0


_limiter = _SlidingWindowCounter()


def _get_client_ip(request: Request) -> str:
    """Extract client IP, respecting X-Forwarded-For behind a reverse proxy."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def _resolve_rate_limit(request: Request) -> tuple[str, int, int]:
    """
    Determine the rate-limit key, request limit, and window for this request.
    Returns (key, limit, window_seconds).
    """
    path = request.url.path

    # Login endpoint gets its own stricter limit
    if path in ("/login", "/api/v1/auth/login"):
        ip = _get_client_ip(request)
        return f"login:{ip}", settings.RATE_LIMIT_LOGIN, LOGIN_RATE_LIMIT_WINDOW_SECONDS

    # API key auth -> per-key limits based on tier
    api_key = request.headers.get("x-api-key")
    if api_key:
        key_hash = hash_api_key(api_key)
        from web.subscriber_db import get_user_by_api_key

        user = get_user_by_api_key(key_hash)
        if user:
            tier = user.get("tier", "free")
            tier_limits = {
                "free": settings.RATE_LIMIT_FREE,
                "pro": settings.RATE_LIMIT_PRO,
                "premium": settings.RATE_LIMIT_PREMIUM,
            }
            limit = tier_limits.get(tier, settings.RATE_LIMIT_FREE)
            return f"apikey:{key_hash[:16]}", limit, RATE_LIMIT_WINDOW_SECONDS

    # Session cookie auth -> treat as free tier (higher limit)
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        session = validate_session(session_id)
        if session:
            ip = _get_client_ip(request)
            return f"session:{ip}", settings.RATE_LIMIT_FREE, RATE_LIMIT_WINDOW_SECONDS

    # Unauthenticated -> per-IP (relaxed in development)
    ip = _get_client_ip(request)
    limit = 600 if settings.DEBUG else settings.RATE_LIMIT_UNAUTH
    return f"ip:{ip}", limit, RATE_LIMIT_WINDOW_SECONDS


# ── Security headers ────────────────────────────────────────────────────

_SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' https://js.stripe.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "img-src 'self' data:; "
        "frame-src https://js.stripe.com; "
        "connect-src 'self' https://api.stripe.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(self)",
}


# ── CSRF validation ─────────────────────────────────────────────────────


def _requires_csrf(request: Request) -> bool:
    """Return True if this request needs CSRF validation."""
    if request.method not in ("POST", "PUT", "DELETE", "PATCH"):
        return False

    # Skip CSRF for API routes that use API key auth
    if request.url.path.startswith("/api/") and request.headers.get("x-api-key"):
        return False

    return True


async def _check_csrf(request: Request) -> bool:
    """Validate CSRF token from form body or header against session."""
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        return False

    session = validate_session(session_id)
    if not session:
        return False

    # Check header first, then form body
    submitted = request.headers.get("x-csrf-token")
    if not submitted:
        # Try to read from form data
        content_type = request.headers.get("content-type", "")
        if "form" in content_type:
            try:
                form = await request.form()
                submitted = form.get("csrf_token")
            except Exception:
                return False

    if not submitted:
        return False

    return validate_csrf_token(session["csrf_token"], submitted)


# ── Combined middleware ──────────────────────────────────────────────────


class SecurityMiddleware(BaseHTTPMiddleware):
    """
    Combined security middleware that applies:
    1. Request body size limit (1 MB)
    2. Rate limiting (sliding window)
    3. CSRF validation on mutating requests
    4. Security headers on all responses
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 1. Body size limit
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body too large. Maximum size is 1 MB."},
            )

        # 2. Rate limiting
        key, limit, window = _resolve_rate_limit(request)
        allowed, retry_after = _limiter.is_allowed(key, limit, window)
        if not allowed:
            logger.warning("Rate limit exceeded for %s", key)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )

        # 3. CSRF validation
        if _requires_csrf(request):
            csrf_ok = await _check_csrf(request)
            if not csrf_ok:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "CSRF validation failed."},
                )

        # 4. Call the actual route handler
        response = await call_next(request)

        # 5. Add security headers
        for header, value in _SECURITY_HEADERS.items():
            response.headers[header] = value

        return response
