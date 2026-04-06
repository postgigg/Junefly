# Multi-stage build for SignalFM
FROM python:3.11-slim AS base

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Initialize database
RUN python -c "from signals.signal_store import init_db; init_db()"

EXPOSE 8000

# ── Web server ────────────────────────────────────────────────────────────
FROM base AS web
CMD ["uvicorn", "web.app:app", "--host", "0.0.0.0", "--port", "8000"]

# ── Discord bot ───────────────────────────────────────────────────────────
FROM base AS bot
CMD ["python", "-m", "discord_bot.bot"]

# ── Pipeline scheduler ────────────────────────────────────────────────────
FROM base AS scheduler
COPY deploy/crontab /etc/cron.d/signalfm
RUN chmod 0644 /etc/cron.d/signalfm && crontab /etc/cron.d/signalfm
RUN apt-get update && apt-get install -y cron && rm -rf /var/lib/apt/lists/*
CMD ["cron", "-f"]
