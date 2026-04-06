"""
Alerting via Discord webhook for ops notifications.
"""

import json
import logging
import re
import urllib.request

from config.settings import DISCORD_OPS_CHANNEL_ID, DISCORD_BOT_TOKEN

logger = logging.getLogger(__name__)

# Patterns to redact from alert messages
REDACT_PATTERNS = [
    re.compile(r'sfm_[a-f0-9\-]{36}'),      # API keys
    re.compile(r'sk_[a-zA-Z0-9_]+'),          # Stripe keys
    re.compile(r'whsec_[a-zA-Z0-9_]+'),       # Stripe webhook secrets
    re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'),  # Emails
    re.compile(r'\b\d{13,16}\b'),             # Card-like numbers
]


def _redact(text: str) -> str:
    """Remove secrets and PII from alert text."""
    for pattern in REDACT_PATTERNS:
        text = pattern.sub('[REDACTED]', text)
    return text


def send_alert(title: str, message: str, level: str = "warning"):
    """Send an alert to the ops Discord channel via webhook.
    level: 'info', 'warning', 'error', 'critical'
    """
    message = _redact(message)
    title = _redact(title)

    color_map = {
        "info": 0x2962FF,
        "warning": 0xFF9800,
        "error": 0xEF5350,
        "critical": 0xD32F2F,
    }

    logger.log(
        logging.CRITICAL if level == "critical" else logging.ERROR if level == "error" else logging.WARNING,
        f"ALERT [{level.upper()}] {title}: {message}"
    )

    # If Discord bot token available, try to send via bot
    # Otherwise just log
    if not DISCORD_OPS_CHANNEL_ID or not DISCORD_BOT_TOKEN:
        return

    # Use Discord webhook format via bot API
    try:
        url = f"https://discord.com/api/v10/channels/{DISCORD_OPS_CHANNEL_ID}/messages"
        payload = {
            "embeds": [{
                "title": f"[{level.upper()}] {title}",
                "description": message[:4000],
                "color": color_map.get(level, 0xFF9800),
            }]
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bot {DISCORD_BOT_TOKEN}",
                "Content-Type": "application/json",
            },
        )
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        logger.error(f"Failed to send Discord alert: {e}")
