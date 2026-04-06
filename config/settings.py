"""
Application settings. All configuration loaded from environment variables
with sensible defaults. Fails fast on missing required values.
"""

import os
import sys


def _require(key: str) -> str:
    val = os.environ.get(key)
    if not val:
        print(f"FATAL: Required environment variable {key} is not set.", file=sys.stderr)
        sys.exit(1)
    return val


def _optional(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


# ── Core ─────────────────────────────────────────────────────────────────
ENV = _optional("SIGNALFM_ENV", "development")
DEBUG = ENV == "development"
SECRET_KEY = _optional("SECRET_KEY", "change-me-in-production")
BASE_URL = _optional("BASE_URL", "http://localhost:8000")

# ── Database ─────────────────────────────────────────────────────────────
DB_PATH = _optional("DB_PATH", "timesfm-signals/db/signalfm.db")

# ── Model ────────────────────────────────────────────────────────────────
MODEL_ID = _optional("MODEL_ID", "google/timesfm-2.5-200m-pytorch")
MODEL_MAX_CONTEXT = int(_optional("MODEL_MAX_CONTEXT", "1024"))
MODEL_MAX_HORIZON = int(_optional("MODEL_MAX_HORIZON", "256"))
MODEL_DEVICE = _optional("MODEL_DEVICE", "auto")  # auto, cpu, cuda

# ── Stripe ───────────────────────────────────────────────────────────────
STRIPE_SECRET_KEY = _optional("STRIPE_SECRET_KEY", "")
STRIPE_PUBLISHABLE_KEY = _optional("STRIPE_PUBLISHABLE_KEY", "")
STRIPE_WEBHOOK_SECRET = _optional("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRO_PRICE_ID = _optional("STRIPE_PRO_PRICE_ID", "")
STRIPE_PREMIUM_PRICE_ID = _optional("STRIPE_PREMIUM_PRICE_ID", "")

# ── Discord ──────────────────────────────────────────────────────────────
DISCORD_BOT_TOKEN = _optional("DISCORD_BOT_TOKEN", "")
DISCORD_SIGNALS_CHANNEL_ID = _optional("DISCORD_SIGNALS_CHANNEL_ID", "")
DISCORD_OPS_CHANNEL_ID = _optional("DISCORD_OPS_CHANNEL_ID", "")
DISCORD_CLIENT_ID = _optional("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = _optional("DISCORD_CLIENT_SECRET", "")

# ── JWT ──────────────────────────────────────────────────────────────────
JWT_SECRET = _optional("JWT_SECRET", SECRET_KEY)
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = int(_optional("JWT_EXPIRY_HOURS", "24"))

# ── Pipeline ─────────────────────────────────────────────────────────────
DATA_DOWNLOAD_RETRIES = int(_optional("DATA_DOWNLOAD_RETRIES", "3"))
DATA_DOWNLOAD_TIMEOUT = int(_optional("DATA_DOWNLOAD_TIMEOUT", "30"))
PIPELINE_LOCK_PATH = _optional("PIPELINE_LOCK_PATH", "/tmp/signalfm_pipeline.lock")
PIPELINE_SCHEDULE_HOUR = int(_optional("PIPELINE_SCHEDULE_HOUR", "17"))  # 5 PM ET
PIPELINE_SCHEDULE_MINUTE = int(_optional("PIPELINE_SCHEDULE_MINUTE", "30"))
PIPELINE_TIMEZONE = _optional("PIPELINE_TIMEZONE", "America/New_York")

# ── Rate Limits (requests per minute) ────────────────────────────────────
RATE_LIMIT_UNAUTH = int(_optional("RATE_LIMIT_UNAUTH", "30"))
RATE_LIMIT_FREE = int(_optional("RATE_LIMIT_FREE", "60"))
RATE_LIMIT_PRO = int(_optional("RATE_LIMIT_PRO", "300"))
RATE_LIMIT_PREMIUM = int(_optional("RATE_LIMIT_PREMIUM", "600"))
RATE_LIMIT_LOGIN = int(_optional("RATE_LIMIT_LOGIN", "5"))

# ── Monitoring ───────────────────────────────────────────────────────────
HEALTHCHECK_PING_URL = _optional("HEALTHCHECK_PING_URL", "")

# ── Tiers ────────────────────────────────────────────────────────────────
FREE_SIGNAL_LIMIT = int(_optional("FREE_SIGNAL_LIMIT", "3"))


def validate_production():
    """Call on startup in production to ensure all required secrets are set."""
    if ENV != "production":
        return
    required = [
        "SECRET_KEY", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
        "DISCORD_BOT_TOKEN", "JWT_SECRET",
    ]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        print(f"FATAL: Missing required production env vars: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)
