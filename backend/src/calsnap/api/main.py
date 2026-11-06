"""ASGI-точка входа для uvicorn: calsnap.api.main:app.

Собирает приложение из окружения (DATABASE_URL, BOT_TOKEN и ключи
платежей), чтобы docker-compose мог запускать как `uvicorn
calsnap.api.main:app`.
"""

from __future__ import annotations

import os

from calsnap.api.bff import create_app
from calsnap.bot.config import load_settings
from calsnap.db.session import make_engine, make_session_factory


def build_app():
    settings = load_settings()
    engine = make_engine(settings.database_url)
    factory = make_session_factory(engine)
    app = create_app(settings, factory)

    @app.on_event("startup")
    async def _init_db() -> None:
        from calsnap.db.session import init_db

        await init_db(engine)

    return app


app = build_app()
