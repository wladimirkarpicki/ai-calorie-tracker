"""BFF для Mini App: FastAPI, авторизация через проверку initData.

Эндпоинты (docs/06, docs/13):
- GET  /api/health
- GET  /api/today       сводка дня и список приёмов
- GET  /api/stats       агрегаты за период (day|week|month)
- GET  /api/profile     профиль и норма
- POST /api/profile     изменение профиля и пересчёт нормы
- POST /api/quota       остаток бесплатного лимита (для LimitBadge)
"""

from __future__ import annotations

import json

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from calsnap.api.deps import repository_dependency
from calsnap.bot.webappauth import InitDataError, check_webapp_signature
from calsnap.db.repository import Repository
from calsnap.payments.cryptomus import CryptomusRail, CryptomusError


class AuthUser(BaseModel):
    id: int
    lang: str = "ru"


def require_user(x_telegram_init_data: str = Header(default=""),
                 settings=None) -> AuthUser:
    if not x_telegram_init_data:
        raise HTTPException(status_code=401, detail="init data missing")
    try:
        data = check_webapp_signature(settings.bot_token, x_telegram_init_data)
        user = data.get("user")
        return AuthUser(id=int(user["id"]),
                        lang=user.get("language_code", "ru"))
    except (InitDataError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="invalid init data")


def create_app(settings, session_factory, norms=None) -> FastAPI:
    app = FastAPI(title="CalSnap Mini App BFF", version="0.1.0")
    get_repo = repository_dependency(session_factory)

    def auth(user: str = Header(default="")) -> AuthUser:
        return require_user(user, settings)

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/today")
    async def today(user: AuthUser = Depends(auth),
                    repo: Repository = Depends(get_repo)) -> dict:
        return await repo.today_payload(user.id, user.lang)

    @app.get("/api/stats")
    async def stats(period: str = "week", user: AuthUser = Depends(auth),
                    repo: Repository = Depends(get_repo)) -> dict:
        if period not in ("day", "week", "month"):
            raise HTTPException(status_code=400, detail="period must be day|week|month")
        return await repo.stats_payload(user.id, period, user.lang)

    @app.get("/api/profile")
    async def profile(user: AuthUser = Depends(auth),
                      repo: Repository = Depends(get_repo)) -> dict:
        return await repo.profile_payload(user.id, user.lang)

    @app.post("/api/profile")
    async def update_profile(payload: dict,
                             user: AuthUser = Depends(auth),
                             repo: Repository = Depends(get_repo)) -> dict:
        return await repo.update_profile_and_norm(user.id, payload, norms)

    @app.get("/api/quota")
    async def quota(user: AuthUser = Depends(auth),
                    repo: Repository = Depends(get_repo)) -> dict:
        return await repo.quota_payload(user.id)

    @app.get("/api/advice")
    async def advice(user: AuthUser = Depends(auth),
                     repo: Repository = Depends(get_repo)) -> dict:
        return await repo.advice_payload(user.id, user.lang)

    @app.post("/webhook/cryptomus")
    async def cryptomus_webhook(request: Request,
                                repo: Repository = Depends(get_repo)) -> dict:
        """Вебхук Cryptomus: проверка подписи, идемпотентная выдача Pro."""
        body = await request.body()
        headers = {k.lower(): v for k, v in request.headers.items()}
        rail = CryptomusRail()
        try:
            event = rail.verify_webhook(body, headers)
        except CryptomusError:
            raise HTTPException(status_code=403, detail="bad signature")
        from calsnap.payments.service import PaymentService
        from calsnap.payments.stars import StarsRail

        service = PaymentService(repo, {"stars": StarsRail(), "crypto": rail})
        result = await service.apply_event(event)
        return {"result": result, "reference": event.reference}

    return app
