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

# ── Pipeline ─────────────────────────────────────────────────────────────
DATA_DOWNLOAD_RETRIES = int(_optional("DATA_DOWNLOAD_RETRIES", "3"))
DATA_DOWNLOAD_TIMEOUT = int(_optional("DATA_DOWNLOAD_TIMEOUT", "30"))
PIPELINE_LOCK_PATH = _optional("PIPELINE_LOCK_PATH", "/tmp/signalfm_pipeline.lock")
PIPELINE_SCHEDULE_HOUR = int(_optional("PIPELINE_SCHEDULE_HOUR", "17"))  # 5 PM ET
PIPELINE_SCHEDULE_MINUTE = int(_optional("PIPELINE_SCHEDULE_MINUTE", "30"))
PIPELINE_TIMEZONE = _optional("PIPELINE_TIMEZONE", "America/New_York")

# ── Rate Limits ──────────────────────────────────────────────────────────
RATE_LIMIT_PER_MINUTE = int(_optional("RATE_LIMIT_PER_MINUTE", "120"))

# ── Monitoring ───────────────────────────────────────────────────────────
HEALTHCHECK_PING_URL = _optional("HEALTHCHECK_PING_URL", "")
