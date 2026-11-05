"""ARQ worker: задача анализа фото.

Получает file_id, скачивает фото через bot API, сжимает до 1280px,
вызывает цепочку vision (docs/15), валидирует дигест (core.digest),
уточняет КБЖУ по базе, сохраняет черновик приёма и редактирует
прогресс-сообщение карточкой блюда.
"""

from __future__ import annotations

import io
import json
import logging
from datetime import timedelta

from aiogram import Bot

from calsnap.core.digest import DigestError, parse_digest
from calsnap.vision.chain import VisionUnavailableError, analyze_image
from calsnap.vision.prompt import load_system_prompt

logger = logging.getLogger(__name__)

PHOTO_TTL_HOURS = 24


class WorkerSettings:
    """Конфиг worker-а: ключ API, цепочка моделей, лимиты."""


async def analyze_photo(ctx, user_id: int, chat_id: int, message_id: int,
                        file_id: str, lang: str) -> dict:
    settings = ctx["settings"]
    bot: Bot = ctx["bot"]
    system_prompt = load_system_prompt(lang)
    file = await bot.get_file(file_id)
    buffer = io.BytesIO()
    await bot.download_file(file.file_path, buffer)
    image_bytes = buffer.getvalue()
    try:
        result = analyze_image(
            image_bytes=image_bytes,
            system_prompt=system_prompt,
            client=ctx["http_client"],
            api_key=settings.openrouter_api_key,
            chain=settings.vision_chain,
        )
    except (VisionUnavailableError, DigestError) as exc:
        logger.warning("vision failed for user %s: %s", user_id, exc)
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=lang_text(lang, "photo_unavailable"),
        )
        return {"status": "failed", "reason": str(exc)}
    repo = ctx["repo"]
    meal_id = repo.save_meal_from_digest(
        user_id=user_id,
        digest=result.digest,
        model=result.model,
        photo_file_id=file_id,
        photo_ttl_hours=PHOTO_TTL_HOURS,
    )
    from calsnap.bot.format import render_meal_card
    text = render_meal_card(result.digest, repo.digest_macros(meal_id), lang)
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    return {"status": "ok", "meal_id": meal_id, "model": result.model,
            "kcal": [result.digest.dish]}


def lang_text(lang: str, key: str) -> str:
    from calsnap.bot import i18n
    return i18n.t(lang, key)
