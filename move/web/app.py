"""FastAPI application factory.

Started by uvicorn with: uvicorn move.web.app:create_app --factory
"""

import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from move import __version__
from move.config import get_settings
from move.web.routes import health, home
from move.web.templating import STATIC_DIR


def create_app() -> FastAPI:
    """Build the Move web application with all its routes."""
    logging.basicConfig(level=get_settings().log_level)
    app = FastAPI(title="Move", version=__version__)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(health.router)
    app.include_router(home.router)
    return app
