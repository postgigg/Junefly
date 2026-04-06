-- SignalFM database schema (SQLite)

-- Signals: each pipeline run generates one row per contract
CREATE TABLE IF NOT EXISTS signals (
    id TEXT PRIMARY KEY,
    contract TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    data_as_of TEXT NOT NULL,
    is_stale BOOLEAN DEFAULT FALSE,
    point_forecasts TEXT,       -- JSON: {horizon: value}
    quantile_forecasts TEXT,    -- JSON: {horizon: [[mean, q10..q90], ...]}
    probabilities TEXT,         -- JSON: {horizon: {level: prob}}
    covariates_snapshot TEXT,   -- JSON: {name: value}
    confidence TEXT,            -- JSON: {horizon: "HIGH"/"MEDIUM"/"LOW"}
    current_price REAL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_signals_contract ON signals(contract);
CREATE INDEX IF NOT EXISTS idx_signals_generated ON signals(generated_at);

-- Predictions: individual probability predictions for accuracy tracking
CREATE TABLE IF NOT EXISTS predictions (
    id TEXT PRIMARY KEY,
    signal_id TEXT REFERENCES signals(id),
    contract TEXT NOT NULL,
    level REAL NOT NULL,
    horizon_days INTEGER NOT NULL,
    predicted_prob_above REAL NOT NULL,
    target_trading_date TEXT NOT NULL,
    settlement_status TEXT DEFAULT 'PENDING',  -- PENDING, SETTLED, UNRESOLVED
    actual_outcome TEXT,                        -- ABOVE, BELOW, NULL
    actual_price REAL,
    brier_score REAL,
    settled_at TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_predictions_status ON predictions(settlement_status);
CREATE INDEX IF NOT EXISTS idx_predictions_target ON predictions(target_trading_date);
CREATE INDEX IF NOT EXISTS idx_predictions_contract ON predictions(contract);

-- Users
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    discord_id TEXT,
    stripe_customer_id TEXT,
    tier TEXT DEFAULT 'free',
    api_key_hash TEXT UNIQUE,
    api_key_prefix TEXT,         -- first 8 chars for identification
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_api_key ON users(api_key_hash);
CREATE INDEX IF NOT EXISTS idx_users_stripe ON users(stripe_customer_id);

-- Processed webhooks (idempotency)
CREATE TABLE IF NOT EXISTS processed_webhooks (
    event_id TEXT PRIMARY KEY,
    event_type TEXT,
    processed_at TEXT DEFAULT (datetime('now'))
);

-- Sessions (for web auth)
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    csrf_token TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- Pipeline runs (for monitoring)
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT DEFAULT 'RUNNING',  -- RUNNING, SUCCESS, FAILED
    contracts_processed INTEGER DEFAULT 0,
    errors TEXT,                     -- JSON array of error strings
    warnings TEXT,                   -- JSON array of warning strings
    duration_seconds REAL
);
