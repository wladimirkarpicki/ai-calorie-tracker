"""Хендлеры бота (aiogram 3.x): онбординг, фото, день, меню, лимит.

Сценарии описаны в docs/05. Фото-задача уходит в worker через Redis
(arq). Доступ к БД идёт через repo_factory (контекст-менеджер на запрос).
"""

from __future__ import annotations

import asyncio
import io
import logging

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from calsnap.bot import i18n
from calsnap.bot.config import Settings
from calsnap.bot.format import render_profile, render_stats
from calsnap.bot.product_card import localized, portion_keyboard, product_card
from calsnap.core.barcode import BarcodeLookup, suggested_grams
from calsnap.core.barcode_image import decode_barcode
from calsnap.core.digest import DigestError
from calsnap.core.limits import is_exhausted

logger = logging.getLogger(__name__)

GOALS = ("weight_loss", "maintain", "mass")
ACTIVITIES = ("sedentary", "light", "moderate", "high")


def main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=i18n.t(lang, "menu_today")),
             KeyboardButton(text=i18n.t(lang, "menu_stats"))],
            [KeyboardButton(text=i18n.t(lang, "menu_week")),
             KeyboardButton(text=i18n.t(lang, "menu_weight"))],
            [KeyboardButton(text=i18n.t(lang, "menu_profile")),
             KeyboardButton(text=i18n.t(lang, "menu_tariff"))],
            [KeyboardButton(text=i18n.t(lang, "menu_export")),
             KeyboardButton(text=i18n.t(lang, "menu_repeat"))],
        ],
        resize_keyboard=True,
    )


def goal_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=i18n.t(lang, "onboarding_goal_loss")),
             KeyboardButton(text=i18n.t(lang, "onboarding_goal_keep"))],
            [KeyboardButton(text=i18n.t(lang, "onboarding_goal_mass"))],
            [KeyboardButton(text=i18n.t(lang, "onboarding_skip"))],
        ],
        resize_keyboard=True,
    )


def paywall_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=i18n.t(lang, "pro_month")),
             KeyboardButton(text=i18n.t(lang, "pro_year"))],
            [KeyboardButton(text=i18n.t(lang, "not_now"))],
        ],
        resize_keyboard=True,
    )


def i18n_texts(keys) -> set[str]:
    texts: set[str] = set()
    for catalog in (i18n.RU, i18n.EN):
        for key in keys:
            if key in catalog:
                texts.add(catalog[key])
    return texts


def _repeat_button_text(lang: str, item) -> str:
    """Кнопка повтора: название, калории, локальная дата приёма."""
    kcal_word = "ккал" if i18n.normalize(lang) == "ru" else "kcal"
    title = item.title if len(item.title) <= 40 else item.title[:39] + "..."
    return f"{title}, {item.kcal_mid} {kcal_word} ({item.day})"


def privacy_text(settings: Settings, lang: str) -> str:
    """Текст /privacy: полная политика только после публикации (152-ФЗ).

    Публикация включается явно (PRIVACY_PUBLISHED=1) и требует заполненного
    оператора (PRIVACY_OPERATOR): без него текст остаётся черновиком с
    пустыми полями, а /privacy отдаёт короткую заметку. Механика BLK-9.
    """
    if not (settings.privacy_published and settings.privacy_operator):
        return i18n.t(lang, "privacy_not_published")
    unknown = ("не заполнено" if i18n.normalize(lang) == "ru"
               else "not filled in")
    return i18n.fmt(
        lang, "privacy_full",
        operator=settings.privacy_operator,
        contact=settings.privacy_contact or unknown,
        location=settings.privacy_location or unknown,
        providers=settings.privacy_providers or unknown,
        transborder=settings.privacy_transborder or unknown,
    )


async def _barcode_from_photo(message: Message, file_id: str) -> str | None:
    """Скачиваем снимок и ищем на нём штрихкод; сбой не мешает разбору еды."""
    try:
        file = await message.bot.get_file(file_id)
        buffer = io.BytesIO()
        await message.bot.download_file(file.file_path, buffer)
    except Exception as exc:
        logger.warning("photo download for barcode failed: %s", exc)
        return None
    return await asyncio.to_thread(decode_barcode, buffer.getvalue())


def build_router(settings: Settings, queue, repo_factory) -> Router:
    """queue: arq-клиент; repo_factory: async context manager -> Repository."""
    router = Router(name="calsnap")

    @router.message(Command("privacy"))
    async def cmd_privacy(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
        await message.answer(privacy_text(settings, lang))

    @router.message(Command("paysupport"))
    async def cmd_paysupport(message: Message) -> None:
        await message.answer("Support: @calsnap_support_bot")

    @router.message(Command("delete_me"))
    async def cmd_delete_me(message: Message) -> None:
        async with repo_factory() as repo:
            await repo.request_delete(message.from_user.id)
            lang = await repo.lang_of(message.from_user.id)
        await message.answer(i18n.t(lang, "account_deleted"))

    @router.message(Command("export"))
    @router.message(F.text.in_(i18n_texts(("menu_export",))))
    async def cmd_export(message: Message) -> None:
        """152-ФЗ ст. 20: субъект забирает свои данные машиночитаемо.

        CSV-дневник уходит документом (одна строка на ингредиент),
        JSON-архив доступен в Mini App (GET /api/export). Удалённые
        приёмы в выгрузку не попадают, платежи остаются учётом.
        """
        from aiogram.types import BufferedInputFile

        from calsnap.core.export import (
            build_meals_csv,
            export_filename,
            export_summary,
        )

        user_id = message.from_user.id
        async with repo_factory() as repo:
            lang = await repo.lang_of(user_id)
            data = await repo.export_data(user_id, lang)
            items = await repo.export_items(user_id)
        summary = export_summary({**data, "items": items})
        # BOM: Excel на Windows без него ломает кириллицу в UTF-8 CSV
        csv_text = "\ufeff" + build_meals_csv(items)
        document = BufferedInputFile(csv_text.encode("utf-8"),
                                     filename=export_filename("csv"))
        await message.answer_document(document, caption=i18n.fmt(
            lang, "export_caption", meals=summary["meals"],
            weights=summary["weights"]))

    @router.message(Command("repeat"))
    @router.message(F.text.in_(i18n_texts(("menu_repeat",))))
    async def cmd_repeat(message: Message) -> None:
        """Повтор приёма из истории: без фото, без LLM, без очереди.

        Повтор еды - самый частый случай дневника. Показываем
        последние приёмы кнопками; выбор копирует состав и КБЖУ
        в текущий момент (photo и model оценка не переносятся).
        """
        user_id = message.from_user.id
        async with repo_factory() as repo:
            lang = await repo.lang_of(user_id)
            recent = await repo.recent_meals(user_id)
        if not recent:
            await message.answer(i18n.t(lang, "repeat_empty"))
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=_repeat_button_text(lang, item),
                                  callback_data=f"repeat:{item.meal_id}")]
            for item in recent
        ])
        await message.answer(i18n.t(lang, "repeat_choose"),
                             reply_markup=keyboard)

    @router.callback_query(F.data.startswith("repeat:"))
    async def repeat_record(call: CallbackQuery) -> None:
        user_id = call.from_user.id
        async with repo_factory() as repo:
            lang = await repo.lang_of(user_id)
        try:
            meal_id = int(call.data.split(":", 1)[1])
        except ValueError:
            await call.answer(i18n.t(lang, "repeat_not_found"),
                              show_alert=True)
            return
        async with repo_factory() as repo:
            lang = await repo.lang_of(user_id)
            quota = await repo.quota_of(user_id)
            if is_exhausted(quota):
                await call.answer(
                    i18n.fmt(lang, "limit_reached",
                             limit=settings.free_daily_limit),
                    show_alert=True)
                return
            try:
                await repo.repeat_meal(user_id, meal_id)
            except DigestError:
                await call.answer(i18n.t(lang, "repeat_not_found"),
                                  show_alert=True)
                return
            await repo.session.commit()
            text = await repo.render_today(user_id, lang, saved=True)
        await call.answer()
        await call.message.edit_reply_markup(None)
        await call.message.answer(text)

    @router.message(F.photo)
    async def handle_photo(message: Message, state: FSMContext) -> None:
        user_id = message.from_user.id
        async with repo_factory() as repo:
            quota = await repo.quota_of(user_id)
            lang = await repo.lang_of(user_id)
        if is_exhausted(quota):
            await message.answer(
                i18n.fmt(lang, "limit_reached", limit=settings.free_daily_limit),
                reply_markup=paywall_keyboard(lang),
            )
            return
        photo = message.photo[-1]
        await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_PHOTO)
        extra = {}
        code = await _barcode_from_photo(message, photo.file_id)
        if code:
            product = await asyncio.to_thread(BarcodeLookup().lookup, code)
            if product:
                product = localized(product, lang)
                await message.answer(
                    product_card(product, suggested_grams(product), lang),
                    reply_markup=portion_keyboard(
                        product.barcode, product.serving_grams, lang))
                return
            # Кода нет в базе: это может быть фото еды, где штрихкод попал
            # в кадр, поэтому снимок всё равно уходит на обычный разбор.
            extra["barcode"] = code
        progress_msg = await message.answer(i18n.t(lang, "photo_progress"))
        await queue.enqueue_job(
            "analyze_photo",
            user_id=user_id,
            chat_id=message.chat.id,
            message_id=progress_msg.message_id,
            file_id=photo.file_id,
            lang=lang,
            **extra,
        )

    @router.message(F.voice)
    async def handle_voice(message: Message) -> None:
        user_id = message.from_user.id
        async with repo_factory() as repo:
            quota = await repo.quota_of(user_id)
            lang = await repo.lang_of(user_id)
        if is_exhausted(quota):
            await message.answer(
                i18n.fmt(lang, "limit_reached", limit=settings.free_daily_limit),
                reply_markup=paywall_keyboard(lang),
            )
            return
        voice = message.voice
        await message.bot.send_chat_action(message.chat.id, ChatAction.RECORD_VOICE)
        progress_msg = await message.answer(
            "Расшифровываю голос и считаю калории."
            if lang == "ru" else
            "Transcribing the voice and counting calories.")
        await queue.enqueue_job(
            "analyze_voice",
            user_id=user_id,
            chat_id=message.chat.id,
            message_id=progress_msg.message_id,
            file_id=voice.file_id,
            lang=lang,
        )

    @router.message(Command("menu"))
    @router.message(F.text.in_(i18n_texts(("menu_today",))))
    async def cmd_today(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            text = await repo.render_today(message.from_user.id, lang)
        await message.answer(text, reply_markup=main_keyboard(lang))

    @router.message(Command("stats"))
    @router.message(F.text.in_(i18n_texts(("menu_stats",))))
    async def cmd_stats(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            payload = await repo.stats_payload(message.from_user.id, "month",
                                               lang)
        await message.answer(render_stats(payload, lang))

    @router.message(Command("profile"))
    @router.message(F.text.in_(i18n_texts(("menu_profile",))))
    async def cmd_profile(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            payload = await repo.profile_payload(message.from_user.id, lang)
        await message.answer(render_profile(payload, lang))

    @router.message(F.text.in_(i18n_texts(("not_now",))))
    async def cmd_not_now(message: Message) -> None:
        """Отказ от Pro: без хендлера "Не сейчас" уходило в разбор еды."""
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
        await message.answer(i18n.t(lang, "not_now_done"),
                             reply_markup=main_keyboard(lang))

    @router.message(Command("week"))
    @router.message(F.text.in_(i18n_texts(("menu_week",))))
    async def cmd_week_btn(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            payload = await repo.weekly_payload(message.from_user.id, lang)
        lines = [
            (f"Средние {int(payload['avg_kcal'])} ккал/день при норме "
             f"{payload['norm_kcal']}" if lang == "ru" else
             f"Average {int(payload['avg_kcal'])} kcal/day vs norm "
             f"{payload['norm_kcal']}"),
            (f"Дней с записями: {payload['days_full']}/{payload['days_total']}, "
             f"в цели: {payload['days_in_goal']}"
             if lang == "ru" else
             f"Logged days: {payload['days_full']}/{payload['days_total']}, "
             f"in goal: {payload['days_in_goal']}"),
            (f"Белок: {payload['avg_protein_g']:g} г в среднем при цели "
             f"{payload['protein_goal_g']:g} г"
             if lang == "ru" else
             f"Protein: {payload['avg_protein_g']:g} g a day vs goal "
             f"{payload['protein_goal_g']:g} g"),
            (f"Лучшая серия: {payload['best_streak']} дн."
             if lang == "ru" else
             f"Best streak, days: {payload['best_streak']}"),
        ]
        for task in payload["tasks"]:
            lines.append(f"- {task['text']}")
        await message.answer("\n".join(lines))

    @router.message(F.text.in_(i18n_texts(("menu_weight",))))
    async def cmd_weight_btn(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            payload = await repo.weight_trend_payload(message.from_user.id,
                                                     lang)
        if payload["points"] < 2:
            hint = ("Запиши вес: /weight 82.5"
                    if lang == "ru" else "Log weight: /weight 82.5")
            await message.answer(hint)
            return
        trend = payload["trend"]
        await message.answer(
            f"Последний вес: {payload['last_kg']:.1f} кг\n"
            f"Тренд: {trend['weekly_change_pct']:+.2f}% за неделю\n"
            f"{payload['adjustment']['reason']}"
            if lang == "ru" else
            f"Last weight: {payload['last_kg']:.1f} kg\n"
            f"Trend: {trend['weekly_change_pct']:+.2f}% this week\n"
            f"{payload['adjustment']['reason']}")

    @router.message(Command("advice"))
    @router.message(F.text.in_(i18n_texts(("menu_advice",))))
    async def cmd_advice(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            payload = await repo.advice_payload(message.from_user.id, lang)
        advice = payload.get("advice") or []
        if not advice:
            await message.answer(
                "Пока нечего советовать: добавь приёмы пищи."
                if lang == "ru" else
                "Nothing to advise yet: log your meals.")
            return
        lines = [item["text"] for item in advice]
        await message.answer("\n".join(f"- {line}" for line in lines))

    @router.callback_query(F.data == "meal:done")
    async def meal_done(call: CallbackQuery) -> None:
        async with repo_factory() as repo:
            await repo.confirm_last_meal(call.from_user.id)
            lang = await repo.lang_of(call.from_user.id)
            text = await repo.render_today(call.from_user.id, lang,
                                           saved=True)
        await call.answer()
        await call.message.answer(text)

    @router.callback_query(F.data == "meal:half")
    async def meal_half(call: CallbackQuery) -> None:
        async with repo_factory() as repo:
            await repo.scale_last_meal(call.from_user.id, 0.5)
            lang = await repo.lang_of(call.from_user.id)
            text = await repo.render_pending_meal(call.from_user.id, lang)
        await call.answer()
        if text:
            await call.message.edit_text(text)

    return router
