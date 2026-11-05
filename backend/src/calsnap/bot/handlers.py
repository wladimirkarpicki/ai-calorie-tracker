"""Хендлеры бота (aiogram 3.x): онбординг, фото, день, меню, лимит.

Полный сценарий описан в docs/05. Фото-задача уходит в worker через
Redis (arq), ответ модели возвращается callback-обновлением сообщения.
"""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardMarkup, KeyboardButton

from calsnap.bot import i18n
from calsnap.bot.config import Settings
from calsnap.core.limits import is_exhausted

logger = logging.getLogger(__name__)

GOALS = ("weight_loss", "maintain", "mass")
ACTIVITIES = ("sedentary", "light", "moderate", "high")


def main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    t = lambda key: i18n.t(lang, key)  # noqa: E731
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t("menu_today")), KeyboardButton(text=t("menu_stats"))],
            [KeyboardButton(text=t("menu_profile")), KeyboardButton(text=t("menu_tariff"))],
        ],
        resize_keyboard=True,
    )


def build_router(settings: Settings, queue, repo) -> Router:
    """queue: arq-клиент (enqueue задачи), repo: репозиторий пользователей."""
    router = Router(name="calsnap")

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        await state.clear()
        lang = repo.lang_of(message.from_user.id)
        await message.answer(
            i18n.t(lang, "onboarding_goal"),
            reply_markup=goal_keyboard(lang),
        )

    @router.message(Command("privacy"))
    async def cmd_privacy(message: Message) -> None:
        lang = repo.lang_of(message.from_user.id)
        await message.answer(i18n.t(lang, "privacy_note"))

    @router.message(Command("paysupport"))
    async def cmd_paysupport(message: Message) -> None:
        await message.answer("support: @calsnap_support_bot")

    @router.message(Command("delete_me"))
    async def cmd_delete_me(message: Message) -> None:
        repo.request_delete(message.from_user.id)
        await message.answer("Аккаунт и данные будут удалены в течение 24 часов.")

    @router.message(F.photo)
    async def handle_photo(message: Message, state: FSMContext) -> None:
        user_id = message.from_user.id
        lang = repo.lang_of(user_id)
        quota = repo.quota_of(user_id)
        if is_exhausted(quota):
            await message.answer(
                i18n.fmt(lang, "limit_reached", limit=settings.free_daily_limit),
                reply_markup=paywall_keyboard(lang),
            )
            return
        photo = message.photo[-1]
        await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_PHOTO)
        progress_msg = await message.answer(i18n.t(lang, "photo_progress"))
        repo.consume_quota(user_id)
        await queue.enqueue_job(
            "analyze_photo",
            user_id=user_id,
            chat_id=message.chat.id,
            message_id=progress_msg.message_id,
            file_id=photo.file_id,
            lang=lang,
        )

    @router.message(Command("menu"))
    @router.message(F.text.in_(i18n_texts(("menu_today",))))
    async def cmd_today(message: Message) -> None:
        user_id = message.from_user.id
        lang = repo.lang_of(user_id)
        await message.answer(repo.render_today(user_id, lang),
                             reply_markup=main_keyboard(lang))

    @router.callback_query(F.data == "meal:done")
    async def meal_done(call: CallbackQuery, state: FSMContext) -> None:
        await call.answer()
        repo.confirm_last_meal(call.from_user.id)
        lang = repo.lang_of(call.from_user.id)
        await call.message.answer(repo.render_today(call.from_user.id, lang))

    @router.callback_query(F.data == "meal:half")
    async def meal_half(call: CallbackQuery) -> None:
        repo.scale_last_meal(call.from_user.id, 0.5)
        lang = repo.lang_of(call.from_user.id)
        await call.message.edit_text(repo.render_pending_meal(call.from_user.id, lang))

    return router


def i18n_texts(keys) -> set[str]:
    texts: set[str] = set()
    for catalog in (i18n.RU, i18n.EN):
        for key in keys:
            if key in catalog:
                texts.add(catalog[key])
    return texts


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
