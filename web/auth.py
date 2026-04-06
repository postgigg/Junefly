"""
Authentication utilities: password hashing, JWT tokens, API keys,
session management, CSRF protection, and Discord OAuth helpers.
"""

import hashlib
import logging
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, Header, HTTPException, Request

from config import settings
from config.constants import (
    API_KEY_PREFIX,
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
)

logger = logging.getLogger(__name__)

_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
)


# ── Password hashing ────────────────────────────────────────────────────


def hash_password(password: str) -> str:
    """Hash a plaintext password with argon2id."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an argon2id hash."""
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


# ── JWT tokens ───────────────────────────────────────────────────────────


def create_jwt(user_id: str, email: str, tier: str = "free") -> str:
    """Create a signed JWT token for API/session authentication."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "tier": tier,
        "iat": now,
        "exp": now + timedelta(hours=settings.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_jwt(token: str) -> Optional[dict]:
    """Decode and validate a JWT token. Returns payload dict or None."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload
    except jwt.ExpiredSignatureError:
        logger.debug("JWT expired")
        return None
    except jwt.InvalidTokenError as exc:
        logger.debug("Invalid JWT: %s", exc)
        return None


# ── API key management ───────────────────────────────────────────────────


def generate_api_key() -> tuple[str, str]:
    """
    Generate a new API key.
    Returns (raw_key, sha256_hash) -- store only the hash.
    """
    raw = f"{API_KEY_PREFIX}{uuid.uuid4().hex}"
    key_hash = hashlib.sha256(raw.encode()).hexdigest()
    return raw, key_hash


def hash_api_key(raw_key: str) -> str:
    """Hash a raw API key with SHA-256 for lookup."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


# ── Session management ───────────────────────────────────────────────────


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_session(user_id: str) -> tuple[str, str]:
    """
    Create a new session row.
    Returns (session_id, csrf_token).
    """
    session_id = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRY_HOURS)).isoformat()

    conn = _get_conn()
    try:
        conn.execute(
            "INSERT INTO sessions (id, user_id, csrf_token, expires_at) VALUES (?, ?, ?, ?)",
            (session_id, user_id, csrf_token, expires_at),
        )
        conn.commit()
    finally:
        conn.close()

    return session_id, csrf_token


def validate_session(session_id: str) -> Optional[dict]:
    """
    Look up a session by ID. Returns {user_id, csrf_token} if valid
    and not expired, else None.
    """
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT user_id, csrf_token, expires_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    expires_at = datetime.fromisoformat(row["expires_at"])
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        delete_session(session_id)
        return None

    return {"user_id": row["user_id"], "csrf_token": row["csrf_token"]}


def delete_session(session_id: str) -> None:
    """Remove a session from the database."""
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()
    finally:
        conn.close()


# ── CSRF tokens ──────────────────────────────────────────────────────────


def generate_csrf_token() -> str:
    """Generate a random CSRF token."""
    return secrets.token_urlsafe(32)


def validate_csrf_token(session_csrf: str, submitted_csrf: str) -> bool:
    """Constant-time comparison of CSRF tokens."""
    return secrets.compare_digest(session_csrf, submitted_csrf)


# ── FastAPI dependency: get current user ─────────────────────────────────


async def get_current_user(
    request: Request,
) -> Optional[dict]:
    """
    Resolve the current user from either:
      1. X-Api-Key header (API key auth), or
      2. Session cookie (web auth).

    Returns a user dict or None if unauthenticated.
    """
    # --- API key auth ---
    x_api_key = request.headers.get("x-api-key")
    if x_api_key and isinstance(x_api_key, str):
        key_hash = hash_api_key(x_api_key)
        from web.subscriber_db import get_user_by_api_key

        user = get_user_by_api_key(key_hash)
        if user:
            return user
        return None

    # --- Session / JWT cookie auth ---
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        session = validate_session(session_id)
        if session:
            from web.subscriber_db import get_user_by_id

            user = get_user_by_id(session["user_id"])
            if user:
                user["_csrf_token"] = session["csrf_token"]
                return user
            return None

    return None


async def require_auth(
    request: Request,
) -> dict:
    """
    Same as get_current_user but raises 401 if not authenticated.
    Use as a FastAPI dependency for protected routes.
    """
    user = await get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


# ── Discord OAuth helpers (stubs) ────────────────────────────────────────

DISCORD_AUTHORIZE_URL = "https://discord.com/api/oauth2/authorize"
DISCORD_TOKEN_URL = "https://discord.com/api/oauth2/token"
DISCORD_API_BASE = "https://discord.com/api/v10"


def get_discord_oauth_url(state: str) -> str:
    """Build a Discord OAuth2 authorization URL."""
    params = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "redirect_uri": f"{settings.BASE_URL}/auth/discord/callback",
        "response_type": "code",
        "scope": "identify",
        "state": state,
    }
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{DISCORD_AUTHORIZE_URL}?{qs}"


async def exchange_discord_code(code: str) -> Optional[dict]:
    """
    Exchange a Discord OAuth2 authorization code for user info.
    Returns {"id": discord_id, "username": ...} or None on failure.

    Stub: actual implementation requires httpx / aiohttp call to
    DISCORD_TOKEN_URL, then a GET to /users/@me.
    """
    # TODO: implement actual HTTP calls
    logger.warning("Discord OAuth exchange not yet implemented")
    return None
