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

import base64
import logging
import re

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel

from calsnap.api.deps import repository_dependency
from calsnap.bot.webappauth import InitDataError, check_webapp_signature
from calsnap.core.limits import is_exhausted
from calsnap.core.norm import ACTIVITY, GOAL_FACTOR
from calsnap.db.repository import Repository
from calsnap.payments.cryptomus import CryptomusError
from calsnap.vision.chain import VisionUnavailableError
from calsnap.vision.google import load_key
from calsnap.vision.http import default_client


logger = logging.getLogger(__name__)

MAX_PHOTO_B64 = 8 * 1024 * 1024
NO_KEY_DETAIL = "recognition needs GAISK (a Google AI Studio API key)"


def _has_recognition_key(settings) -> bool:
    return bool(settings.google_ai_studio_key or load_key())


PROFILE_CHOICES = {
    "sex": ("male", "female"),
    "activity": tuple(ACTIVITY),
    "goal": tuple(GOAL_FACTOR),
}
PROFILE_RANGES = {
    "birth_year": (1925, 2015),
    "height_cm": (80, 250),
    "weight_kg": (30, 300),
}


def _clean_profile(payload: dict) -> dict:
    """Только известные поля в допустимых пределах (как в core.norm)."""
    clean: dict = {}
    for key, choices in PROFILE_CHOICES.items():
        if key in payload:
            if payload[key] not in choices:
                raise ValueError(key)
            clean[key] = payload[key]
    for key, (low, high) in PROFILE_RANGES.items():
        if key in payload:
            value = float(payload[key])
            if not low <= value <= high:
                raise ValueError(key)
            clean[key] = value if key == "weight_kg" else int(value)
    return clean


def _lookup_product(lookup, barcode: str):
    try:
        product = lookup.lookup(barcode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if product is None:
        raise HTTPException(status_code=404, detail="product not found")
    return product


def _provider_error(exc: Exception) -> str:
    """Причина отказа провайдера: в лог подробно, в ответ только статус."""
    attempts = getattr(exc, "attempts", None)
    last = str(attempts[-1] if attempts else exc)
    safe = re.sub(r"key=[^&\s'\"]+", "key=***", last)
    logger.warning("recognition failed: %s", safe[:500])
    code = re.search(r"HTTP Error (\d{3})", safe)
    if code:
        return f"recognition failed: Google AI Studio answered {code[1]}"
    return "recognition failed, try again"


class AuthUser(BaseModel):
    id: int
    lang: str = "ru"


async def _require_quota(repo: Repository, user_id: int) -> None:
    """Дневная квота распознаваний перед любым платным контуром.

    Аудит H-1: эндпоинты Mini App не проверяли лимит - free-тариф
    обходился, vision-цепочка и barcode-лукапы тратились без предела
    (docs/23). 429 + понятный код для LimitBadge во фронте.
    """
    quota = await repo.quota_of(user_id)
    if is_exhausted(quota):
        raise HTTPException(status_code=429,
                            detail="daily quota exceeded") from None


def _digest_dict(digest) -> dict:
    return {
        "dish": digest.dish,
        "total_grams": digest.total_grams,
        "confidence": digest.confidence,
        "items": [{"name": i.name, "grams": i.grams,
                   "confidence": i.confidence, "hidden": i.hidden}
                  for i in digest.items],
        "alcohol_grams": digest.alcohol_grams,
        "range_pct": digest.range_pct,
        "portion_note": digest.portion_note,
    }


def require_user(x_telegram_init_data: str = Header(default=""),
                 settings=None) -> AuthUser:
    if not x_telegram_init_data:
        raise HTTPException(status_code=401, detail="init data missing")
    try:
        # initData Mini App подписывает ПОЛЬЗОВАТЕЛЬСКИЙ бот (BLK-7):
        # верифицируем по user_bot_token, а не по инфраструктурному.
        data = check_webapp_signature(settings.user_bot_token
                                      or settings.bot_token,
                                      x_telegram_init_data)
        user = data.get("user")
        return AuthUser(id=int(user["id"]),
                        lang=user.get("language_code", "ru"))
    except (InitDataError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401,
                            detail="invalid init data") from None


def create_app(settings, session_factory, norms=None) -> FastAPI:
    app = FastAPI(title="CalSnap Mini App BFF", version="0.1.0")
    get_repo = repository_dependency(session_factory)

    def auth(user: str = Header(default="",
                                alias="X-Telegram-Init-Data")) -> AuthUser:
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
        try:
            clean = _clean_profile(payload)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400,
                                detail="invalid profile value") from None
        return await repo.update_profile_and_norm(user.id, clean, norms)

    @app.get("/api/quota")
    async def quota(user: AuthUser = Depends(auth),
                    repo: Repository = Depends(get_repo)) -> dict:
        return await repo.quota_payload(user.id)

    @app.get("/api/export")
    async def export(fmt: str = "json",
                     user: AuthUser = Depends(auth),
                     repo: Repository = Depends(get_repo)) -> Response:
        """152-ФЗ ст. 20: субъект забирает свои данные из Mini App.

        fmt=json - полный архив (профиль, приёмы с составом, вес);
        fmt=csv - плоский дневник для Excel. Тот же доступ, что у
        команды /export в боте, поэтому выгрузка не может разойтись
        между каналами.
        """
        from calsnap.core.export import (
            build_export_json,
            build_meals_csv,
            export_filename,
        )

        if fmt == "csv":
            items = await repo.export_items(user.id)
            # BOM: Excel на Windows иначе читает UTF-8 CSV как cp1252
            content = "\ufeff" + build_meals_csv(items)
            media = "text/csv; charset=utf-8"
        elif fmt == "json":
            content = build_export_json(
                await repo.export_data(user.id, user.lang))
            media = "application/json; charset=utf-8"
        else:
            raise HTTPException(status_code=400,
                                detail="fmt must be json|csv")
        return Response(
            content=content, media_type=media,
            headers={"Content-Disposition":
                     f'attachment; filename="{export_filename(fmt)}"'})

    @app.get("/api/advice")
    async def advice(user: AuthUser = Depends(auth),
                     repo: Repository = Depends(get_repo)) -> dict:
        return await repo.advice_payload(user.id, user.lang)

    @app.get("/api/weekly")
    async def weekly(user: AuthUser = Depends(auth),
                     repo: Repository = Depends(get_repo)) -> dict:
        return await repo.weekly_payload(user.id, user.lang)

    @app.get("/api/weight/trend")
    async def weight_trend(user: AuthUser = Depends(auth),
                          repo: Repository = Depends(get_repo)) -> dict:
        return await repo.weight_trend_payload(user.id, user.lang)

    @app.post("/api/weight")
    async def add_weight(payload: dict,
                        user: AuthUser = Depends(auth),
                        repo: Repository = Depends(get_repo)) -> dict:
        kg = payload.get("kg")
        if kg is None:
            raise HTTPException(status_code=400, detail="kg is required")
        try:
            kg = float(kg)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400,
                                detail="kg must be a number") from None
        if not (30 <= kg <= 300):
            raise HTTPException(status_code=400,
                                detail="kg must be within 30..300")
        await repo.add_weight(user.id, kg)
        await repo.session.commit()
        return await repo.weight_trend_payload(user.id, user.lang)

    @app.post("/api/payments/ton")
    async def create_ton_invoice(payload: dict,
                                 user: AuthUser = Depends(auth),
                                 repo: Repository = Depends(get_repo)) -> dict:
        """Создание TON-инвойса: memo, jetton-кошелёк, сумма в USDT."""
        from calsnap.payments.base import PlanKind
        from calsnap.payments.service import default_service

        plan_raw = str(payload.get("plan", "pro_month"))
        plan = PlanKind.PRO_YEAR if plan_raw == "pro_year" else PlanKind.PRO_MONTH
        service = default_service(repo)
        if "ton" not in service.rails:
            raise HTTPException(status_code=409,
                                detail="TON rail is not configured") from None
        payment, invoice = await service.create_payment(
            user.id, plan, "ton", "CalSnap Pro " + plan_raw)
        await repo.session.commit()
        data = invoice.payload or {}
        return {
            "reference": payment.id,
            "memo": data.get("memo"),
            "master": data.get("master"),
            "wallet": data.get("wallet"),
            "amount_usd": data.get("amount_usd"),
            "amount_units": data.get("amount_units"),
            "decimals": data.get("decimals"),
            "jetton_gas": data.get("jetton_gas"),
            "expires_in": 1800,
        }

    @app.post("/api/payments/ton/verify")
    async def verify_ton_invoice(payload: dict,
                                 user: AuthUser = Depends(auth),
                                 repo: Repository = Depends(get_repo)) -> dict:
        """Фронт сообщает об оплате: проверяем цепочку и выдаём Pro."""
        from calsnap.payments.service import default_service

        reference = str(payload.get("reference", ""))
        if not reference:
            raise HTTPException(status_code=400, detail="reference is required")
        service = default_service(repo)
        if "ton" not in service.rails:
            # Флаг TON_ENABLE выключен (решение 2026-11-12): эндпоинт
            # не выполняет никаких действий.
            raise HTTPException(status_code=409,
                                detail="TON rail is not configured") from None
        outcome = await service.verify_ton_payment(reference)
        await repo.session.commit()
        accepted = outcome in ("paid", "pending", "duplicate")
        return {"reference": reference, "outcome": outcome,
                "status": "accepted" if accepted else "conflict"}

    @app.get("/api/features")
    async def features() -> dict:
        """Что доступно в этой сборке: веб-интерфейс не обещает лишнего."""
        return {"recognition": _has_recognition_key(settings)}

    @app.post("/api/meals/photo")
    async def meal_from_photo(payload: dict,
                              user: AuthUser = Depends(auth),
                              repo: Repository = Depends(get_repo)) -> dict:
        """Фото (base64 JPEG/PNG) -> та же цепочка, что у бота -> дневник."""
        await _require_quota(repo, user.id)
        if not _has_recognition_key(settings):
            raise HTTPException(status_code=503, detail=NO_KEY_DETAIL)
        encoded = payload.get("image_b64")
        if not isinstance(encoded, str) or not encoded:
            raise HTTPException(status_code=400, detail="image_b64 is required")
        if len(encoded) > MAX_PHOTO_B64:
            raise HTTPException(status_code=413, detail="photo is too large")

        from calsnap.core.digest import DigestError
        from calsnap.vision.prompt import load_system_prompt
        from calsnap.worker import _analyze_with_fallback, compress_jpeg

        try:
            image = compress_jpeg(base64.b64decode(encoded, validate=True))
        except Exception:
            raise HTTPException(status_code=400,
                                detail="not a readable image") from None
        try:
            result = await _analyze_with_fallback(
                image_bytes=image,
                system_prompt=load_system_prompt(user.lang),
                settings=settings,
                http_client=default_client(),
            )
        except DigestError as exc:
            raise HTTPException(status_code=422,
                                detail=f"cannot read the photo: {exc.code}") from None
        except Exception as exc:
            raise HTTPException(status_code=502,
                                detail=_provider_error(exc)) from exc
        meal_id = await repo.save_meal_from_digest(
            user.id, result.digest, result.model,
            drop_photo_immediately=True)
        await repo.session.commit()
        return {"meal_id": meal_id, "digest": _digest_dict(result.digest)}

    @app.delete("/api/meals/{meal_id}")
    async def meal_delete(meal_id: int,
                          user: AuthUser = Depends(auth),
                          repo: Repository = Depends(get_repo)) -> dict:
        """Удаление приёма из дневника (только своего)."""
        await repo.delete_meal(user.id, meal_id)
        await repo.session.commit()
        return await repo.today_payload(user.id, user.lang)

    @app.post("/api/meals/barcode")
    async def meal_from_barcode(payload: dict,
                                user: AuthUser = Depends(auth),
                                repo: Repository = Depends(get_repo)) -> dict:
        """Штрихкод -> продукт -> приём. Без LLM, точные КБЖУ."""
        from calsnap.bot.meal_handlers import _save_product_meal
        from calsnap.core.barcode import BarcodeLookup, suggested_grams

        await _require_quota(repo, user.id)
        barcode = str(payload.get("barcode", ""))
        grams = payload.get("grams")
        product = _lookup_product(BarcodeLookup(), barcode)
        try:
            grams = float(grams) if grams else suggested_grams(product)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400,
                                detail="grams must be a number") from None
        meal_id = await _save_product_meal(repo, user.id, product, grams)
        await repo.session.commit()
        return {"meal_id": meal_id, "name": product.name,
                "grams": grams, "source": product.source}

    @app.post("/api/meals/text")
    async def meal_from_text(payload: dict,
                             user: AuthUser = Depends(auth),
                             repo: Repository = Depends(get_repo)) -> dict:
        """Текст -> дигест (цепочка vision) -> превью без записи."""
        from calsnap.vision.text import parse_text_meal

        await _require_quota(repo, user.id)
        text = str(payload.get("text", ""))
        try:
            digest = await parse_text_meal(
                text=text,
                lang=user.lang,
                api_key=settings.google_ai_studio_key,
            )
        except Exception as exc:
            if not _has_recognition_key(settings):
                raise HTTPException(status_code=503,
                                    detail=NO_KEY_DETAIL) from exc
            if isinstance(exc, VisionUnavailableError):
                raise HTTPException(status_code=502,
                                    detail=_provider_error(exc)) from exc
            raise HTTPException(status_code=422,
                                detail="cannot parse text, try rephrasing") from exc
        return {"digest": _digest_dict(digest)}

    @app.post("/api/meals/text/save")
    async def meal_from_text_save(payload: dict,
                                  user: AuthUser = Depends(auth),
                                  repo: Repository = Depends(get_repo)) -> dict:
        """Текст -> дигест -> запись приёма."""
        from calsnap.vision.text import parse_text_meal

        await _require_quota(repo, user.id)
        text = str(payload.get("text", ""))
        try:
            digest = await parse_text_meal(
                text=text,
                lang=user.lang,
                api_key=settings.google_ai_studio_key,
            )
        except Exception as exc:
            if not _has_recognition_key(settings):
                raise HTTPException(status_code=503,
                                    detail=NO_KEY_DETAIL) from exc
            if isinstance(exc, VisionUnavailableError):
                raise HTTPException(status_code=502,
                                    detail=_provider_error(exc)) from exc
            raise HTTPException(status_code=422,
                                detail="cannot parse text, try rephrasing") from exc
        meal_id = await repo.save_meal_from_digest(
            user.id, digest, "text-chain", source_override="text")
        await repo.session.commit()
        return {"meal_id": meal_id, "dish": digest.dish}

    @app.post("/api/meals/barcode/save")
    async def meal_from_barcode_save(payload: dict,
                                      user: AuthUser = Depends(auth),
                                      repo: Repository = Depends(get_repo)) -> dict:
        """Штрихкод -> продукт -> запись приёма."""
        from calsnap.bot.meal_handlers import _save_product_meal
        from calsnap.core.barcode import BarcodeLookup

        await _require_quota(repo, user.id)
        barcode = str(payload.get("barcode", ""))
        grams = payload.get("grams") or 100
        product = _lookup_product(BarcodeLookup(), barcode)
        try:
            grams = float(grams)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400,
                                detail="grams must be a number") from None
        meal_id = await _save_product_meal(repo, user.id, product, grams)
        await repo.session.commit()
        return {"meal_id": meal_id, "name": product.name,
                "grams": grams, "source": product.source}

    @app.get("/api/meals/recent")
    async def meals_recent(limit: int = 5,
                           user: AuthUser = Depends(auth),
                           repo: Repository = Depends(get_repo)) -> dict:
        """Последние приёмы для повтора: тот же источник, что у бота.

        Mini App не строит свою историю: список приходит из
        repo.recent_meals, поэтому бот и приложение не разойдутся.
        """
        if not 1 <= limit <= 20:
            raise HTTPException(status_code=400,
                                detail="limit must be 1..20") from None
        from dataclasses import asdict

        meals = await repo.recent_meals(user.id, limit)
        return {"meals": [asdict(m) for m in meals]}

    @app.post("/api/meals/repeat")
    async def meal_repeat(payload: dict,
                          user: AuthUser = Depends(auth),
                          repo: Repository = Depends(get_repo)) -> dict:
        """Повтор приёма из истории: состав и КБЖУ копируются в сегодня.

        Дневная квота проверяется как для любого приёма: лимит - это
        число приёмов за день (см. consume_quota). Чужой или удалённый
        приём даёт 404.
        """
        from calsnap.core.digest import DigestError

        await _require_quota(repo, user.id)
        meal_id = payload.get("meal_id")
        try:
            meal_id = int(meal_id)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400,
                                detail="meal_id is required") from None
        try:
            new_id = await repo.repeat_meal(user.id, meal_id)
        except DigestError:
            raise HTTPException(status_code=404,
                                detail="meal not found") from None
        await repo.session.commit()
        return {"meal_id": new_id,
                "today": await repo.today_payload(user.id, user.lang)}

    @app.post("/webhook/cryptomus")
    async def cryptomus_webhook(request: Request,
                                repo: Repository = Depends(get_repo)) -> dict:
        """Вебхук Cryptomus: проверка подписи, идемпотентная выдача Pro.

        Решение 2026-11-12 (карточка t_83271a77, Q5(a)): рейл по
        умолчанию выключен. Без CRYPTOMUS_ENABLE=1 эндпоинт не делает
        ничего: тело даже не читается.
        """
        from calsnap.payments.service import default_service

        service = default_service(repo)
        rail = service.rails.get("crypto")
        if rail is None:
            raise HTTPException(
                status_code=409,
                detail="cryptomus rail is not configured") from None
        body = await request.body()
        headers = {k.lower(): v for k, v in request.headers.items()}
        try:
            event = rail.verify_webhook(body, headers)
        except CryptomusError:
            raise HTTPException(status_code=403,
                                detail="bad signature") from None
        result = await service.apply_event(event)
        return {"result": result, "reference": event.reference}

    return app
