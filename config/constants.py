"""
Global constants: price bounds, timeouts, thresholds.
"""

# ── Quantile levels from TimesFM ─────────────────────────────────────────
QUANTILE_LEVELS = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]

# ── Price bounds per asset class (max single-day % move) ─────────────────
ASSET_CLASS_BOUNDS = {
    "commodity": 15.0,
    "equity_index": 10.0,
    "equity": 25.0,
    "crypto": 50.0,
}

# ── Pipeline thresholds ──────────────────────────────────────────────────
MAX_NAN_FRACTION = 0.10       # Drop covariate if >10% NaN
MAX_SINGLE_DAY_JUMP = 0.50   # Flag if single-day price change > 50%
STALE_THRESHOLD_HOURS = 24    # Flag data as stale after 24 hours
INFERENCE_TIMEOUT_SECONDS = 600  # 10 minutes

# ── Probability engine ───────────────────────────────────────────────────
MIN_PROB = 0.02               # Never return exactly 0%
MAX_PROB = 0.98               # Never return exactly 100%
DENOMINATOR_THRESHOLD = 0.001 # Minimum denominator for interpolation
DEGENERATE_QUANTILE_TOL = 0.01  # Quantile collapse detection

# ── Confidence thresholds ────────────────────────────────────────────────
CONFIDENCE_HIGH_MAX_SPREAD_PCT = 3.0    # q90-q10 spread < 3% of price
CONFIDENCE_MEDIUM_MAX_SPREAD_PCT = 8.0  # q90-q10 spread < 8% of price
# Above 8% = LOW confidence

# ── Accuracy tracking ───────────────────────────────────────────────────
MIN_PREDICTIONS_FOR_DISPLAY = 100   # Min settled predictions before showing stats
RECONCILIATION_RETRY_DAYS = 3      # Retry fetching actual prices for N days
BRIER_SCORE_NAIVE_BASELINE = 0.25  # Brier score of always predicting 50%

# ── Subscription tiers ──────────────────────────────────────────────────
TIERS = {
    "free": {
        "name": "Free",
        "signal_limit": 3,
        "api_access": False,
        "pdf_reports": False,
        "discord_alerts": False,
        "all_horizons": False,
        "price_monthly": 0,
    },
    "pro": {
        "name": "Pro",
        "signal_limit": None,  # unlimited
        "api_access": False,
        "pdf_reports": False,
        "discord_alerts": True,
        "all_horizons": True,
        "price_monthly": 29,
    },
    "premium": {
        "name": "Premium",
        "signal_limit": None,
        "api_access": True,
        "pdf_reports": True,
        "discord_alerts": True,
        "all_horizons": True,
        "price_monthly": 79,
    },
}

# ── Rate limiting windows ───────────────────────────────────────────────
RATE_LIMIT_WINDOW_SECONDS = 60
LOGIN_RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes

# ── Session/auth ─────────────────────────────────────────────────────────
SESSION_COOKIE_NAME = "signalfm_session"
CSRF_COOKIE_NAME = "signalfm_csrf"
API_KEY_PREFIX = "sfm_"

# ── Payment grace period ─────────────────────────────────────────────────
PAYMENT_GRACE_PERIOD_DAYS = 7
