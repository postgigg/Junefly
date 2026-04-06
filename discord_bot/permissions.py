"""
Discord permission checks and tier resolution.
"""

import logging
import sqlite3

from config.settings import DB_PATH

logger = logging.getLogger(__name__)


async def check_tier(discord_id: int) -> str:
    """Look up a Discord user's subscription tier. Returns 'free' if unknown."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT tier FROM users WHERE discord_id = ?",
            (str(discord_id),),
        ).fetchone()
        conn.close()

        if row:
            return row["tier"]
    except Exception as e:
        logger.error(f"Failed to check tier for Discord user {discord_id}: {e}")

    return "free"
