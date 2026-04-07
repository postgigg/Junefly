"""
Security middleware: rate limiting, security headers, request body size limits.
Simplified for private single-user deployment.
"""

import logging
import time
from collections import defaultdict
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import settings

logger = logging.getLogger(__name__)

MAX_BODY_SIZE = 1 * 1024 * 1024  # 1 MB


class _SlidingWindowCounter:
    """Per-key sliding window rate limiter."""

    def __init__(self) -> None:
        self._requests: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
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
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


_SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "img-src 'self' data:; "
        "font-src 'self' https://fonts.gstatic.com; "
        "object-src 'none'; "
        "base-uri 'self';"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class SecurityMiddleware(BaseHTTPMiddleware):
    """
    Security middleware:
    1. Request body size limit (1 MB)
    2. Flat IP-based rate limiting
    3. Security headers on all responses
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
        ip = _get_client_ip(request)
        allowed, retry_after = _limiter.is_allowed(
            f"ip:{ip}", settings.RATE_LIMIT_PER_MINUTE, 60
        )
        if not allowed:
            logger.warning("Rate limit exceeded for %s", ip)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )

        # 3. Call the actual route handler
        response = await call_next(request)

        # 4. Add security headers
        for header, value in _SECURITY_HEADERS.items():
            response.headers[header] = value

        return response
