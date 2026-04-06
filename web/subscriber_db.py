"""
User / subscriber database operations.
All queries use parameterized SQL. UUIDs for all IDs.
"""

import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Optional

from config.settings import DB_PATH
from web.auth import generate_api_key, hash_password

logger = logging.getLogger(__name__)


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_user(row: sqlite3.Row) -> dict:
    """Convert a database row to a user dict."""
    return {
        "id": row["id"],
        "email": row["email"],
        "password_hash": row["password_hash"],
        "discord_id": row["discord_id"],
        "stripe_customer_id": row["stripe_customer_id"],
        "tier": row["tier"],
        "api_key_hash": row["api_key_hash"],
        "api_key_prefix": row["api_key_prefix"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ── CRUD operations ─────────────────────────────────────────────────────


def create_user(email: str, password: str) -> dict:
    """
    Create a new user with hashed password.
    Returns the created user dict.
    Raises ValueError if the email is already taken.
    """
    user_id = str(uuid.uuid4())
    pw_hash = hash_password(password)
    now = datetime.now(timezone.utc).isoformat()

    conn = _get_conn()
    try:
        conn.execute(
            """INSERT INTO users (id, email, password_hash, tier, created_at, updated_at)
               VALUES (?, ?, ?, 'free', ?, ?)""",
            (user_id, email.lower().strip(), pw_hash, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row)
    except sqlite3.IntegrityError:
        raise ValueError(f"Email already registered: {email}")
    finally:
        conn.close()


def get_user_by_email(email: str) -> Optional[dict]:
    """Look up a user by email address."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email.lower().strip(),),
        ).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: str) -> Optional[dict]:
    """Look up a user by ID."""
    conn = _get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def get_user_by_api_key(api_key_hash: str) -> Optional[dict]:
    """Look up a user by hashed API key."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE api_key_hash = ?",
            (api_key_hash,),
        ).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def update_user_tier(user_id: str, tier: str) -> None:
    """Update a user's subscription tier."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        conn.execute(
            "UPDATE users SET tier = ?, updated_at = ? WHERE id = ?",
            (tier, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()
    logger.info("Updated user %s tier to %s", user_id, tier)


def generate_user_api_key(user_id: str) -> str:
    """
    Generate and store a new API key for the user.
    Replaces any existing key. Returns the raw key (only shown once).
    """
    raw_key, key_hash = generate_api_key()
    prefix = raw_key[:12]  # e.g. "sfm_abcd1234"
    now = datetime.now(timezone.utc).isoformat()

    conn = _get_conn()
    try:
        conn.execute(
            "UPDATE users SET api_key_hash = ?, api_key_prefix = ?, updated_at = ? WHERE id = ?",
            (key_hash, prefix, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()

    logger.info("Generated new API key for user %s (prefix: %s)", user_id, prefix)
    return raw_key


def link_discord(user_id: str, discord_id: str) -> None:
    """Link a Discord account to a user."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        conn.execute(
            "UPDATE users SET discord_id = ?, updated_at = ? WHERE id = ?",
            (discord_id, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()
    logger.info("Linked Discord %s to user %s", discord_id, user_id)


def link_stripe(user_id: str, customer_id: str) -> None:
    """Link a Stripe customer to a user."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        conn.execute(
            "UPDATE users SET stripe_customer_id = ?, updated_at = ? WHERE id = ?",
            (customer_id, now, user_id),
        )
        conn.commit()
    finally:
        conn.close()
    logger.info("Linked Stripe customer %s to user %s", customer_id, user_id)


def delete_user(user_id: str) -> None:
    """Delete a user and all associated sessions."""
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()
    logger.info("Deleted user %s", user_id)
