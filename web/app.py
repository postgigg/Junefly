"""
FastAPI application entry point.
Mounts static files, includes API and page routers, configures
Jinja2 templates and security middleware.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from signals.signal_store import init_db
from web.api_routes import router as api_router
from web.middleware import SecurityMiddleware
from web.page_routes import router as page_router

logger = logging.getLogger(__name__)

# ── Paths ────────────────────────────────────────────────────────────────

_WEB_DIR = os.path.dirname(os.path.abspath(__file__))
_TEMPLATE_DIR = os.path.join(_WEB_DIR, "templates")
_STATIC_DIR = os.path.join(_WEB_DIR, "static")

# ── Jinja2 templates ────────────────────────────────────────────────────

templates = Jinja2Templates(directory=_TEMPLATE_DIR)
# Jinja2Templates from Starlette autoescapes .html/.xml by default


# ── Lifespan ─────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("SignalFM starting up -- initializing database")
    init_db()
    yield
    logger.info("SignalFM shutting down")


# ── App factory ──────────────────────────────────────────────────────────


def create_app() -> FastAPI:
    """Build and return the configured FastAPI application."""
    app = FastAPI(
        title="SignalFM",
        description="AI-powered futures probability signals",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS -- allow Chrome extension and local dashboard origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    # Security middleware (rate limiting, headers, body limit)
    app.add_middleware(SecurityMiddleware)

    # Mount static files
    os.makedirs(_STATIC_DIR, exist_ok=True)
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    # Include routers
    app.include_router(api_router)
    app.include_router(page_router)

    return app


app = create_app()
