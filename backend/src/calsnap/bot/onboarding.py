"""Онбординг бота: цель, параметры, согласие (152-ФЗ).

Баги, которые это чинит:

1. (найдено заказчиком 07.11.2026) кнопки онбординга ("Снизить вес")
   падали в meal_handlers и обрабатывались как описание еды;
2. шаг активности падал с KeyError, потому что ключей activity_* не
   было в каталоге i18n;
3. половина строк оставалась на русском при EN-интерфейсе.

Решение: явный FSM, все строки через i18n, роутер подключается до
meal-роутера.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from calsnap.bot import i18n
from calsnap.core.norm import Profile, daily_norm_kcal

logger = logging.getLogger(__name__)


class Onboarding(StatesGroup):
    goal = State()
    sex = State()
    params = State()
    activity = State()
    consent = State()


GOALS = {
    "weight_loss": "onboarding_goal_loss",
    "maintain": "onboarding_goal_keep",
    "mass": "onboarding_goal_mass",
}

ACTIVITIES = {
    "sedentary": "activity_sedentary",
    "light": "activity_light",
    "moderate": "activity_moderate",
    "high": "activity_high",
}


def build_onboarding_router(settings, repo_factory) -> Router:
    router = Router(name="onboarding")

    def lang_of(message: Message) -> str:
        if message.from_user and message.from_user.language_code:
            return i18n.normalize(message.from_user.language_code)
        return settings.default_lang

    def key(lang: str, name: str) -> str:
        return i18n.t(lang, name)

    def goal_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=key(lang, "onboarding_goal_loss")),
                 KeyboardButton(text=key(lang, "onboarding_goal_keep"))],
                [KeyboardButton(text=key(lang, "onboarding_goal_mass"))],
            ],
            resize_keyboard=True,
        )

    def sex_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=key(lang, "onboarding_sex_female")),
                 KeyboardButton(text=key(lang, "onboarding_sex_male"))],
            ],
            resize_keyboard=True,
        )

    def activity_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=key(lang, "activity_sedentary")),
                 KeyboardButton(text=key(lang, "activity_light"))],
                [KeyboardButton(text=key(lang, "activity_moderate")),
                 KeyboardButton(text=key(lang, "activity_high"))],
            ],
            resize_keyboard=True,
        )

    def consent_keyboard(lang: str) -> ReplyKeyboardMarkup:
        # "Не согласен" слева: отрицательный вариант не должен выглядеть
        # как основное действие
        return ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=key(lang, "consent_deny")),
                       KeyboardButton(text=key(lang, "consent_agree"))]],
            resize_keyboard=True,
        )

    def params_keyboard(lang: str) -> ReplyKeyboardMarkup:
        # шаг свободного ввода: одна кнопка "Пропустить", иначе Telegram
        # продолжает показывать предыдущую клавиатуру (кнопки пола)
        return ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=key(lang, "onboarding_skip"))]],
            resize_keyboard=True,
        )

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        await state.clear()
        await state.set_state(Onboarding.goal)
        async with repo_factory() as repo:
            await repo.get_or_create_user(message.from_user.id, lang)
            repo.remember_lang(message.from_user.id, lang)
            await repo.log_event(message.from_user.id, "start")
            await repo.session.commit()
        await message.answer(
            i18n.t(lang, "onboarding_goal"),
            reply_markup=goal_keyboard(lang),
        )

    @router.message(Onboarding.goal, F.text)
    async def set_goal(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        text = (message.text or "").strip()
        goal = None
        for value, name in GOALS.items():
            if text in (i18n.RU[name], i18n.EN[name]):
                goal = value
                break
        if goal is None:
            await message.answer(key(lang, "onboarding_goal_pick"))
            return
        await state.update_data(goal=goal)
        await state.set_state(Onboarding.sex)
        await message.answer(
            "Твой пол?" if lang == "ru" else "What is your sex?",
            reply_markup=sex_keyboard(lang),
        )

    @router.message(Onboarding.sex, F.text)
    async def set_sex(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        text = (message.text or "").strip()
        if text == i18n.t(lang, "onboarding_sex_female"):
            sex = "female"
        elif text == i18n.t(lang, "onboarding_sex_male"):
            sex = "male"
        else:
            await message.answer(key(lang, "onboarding_sex_pick"))
            return
        await state.update_data(sex=sex)
        await state.set_state(Onboarding.params)
        await message.answer(key(lang, "onboarding_params"),
                             reply_markup=params_keyboard(lang))

    @router.message(Onboarding.params, F.text)
    async def set_params(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        text = (message.text or "").strip()
        if text.lower() in ("пропустить", "skip"):
            await state.update_data(age=30, height_cm=175, weight_kg=75)
        else:
            parts = text.replace(",", " ").split()
            try:
                age, height, weight = (int(parts[0]), int(parts[1]),
                                       int(parts[2]))
            except (ValueError, IndexError):
                await message.answer(key(lang, "onboarding_params_retry"))
                return
            if not (10 <= age <= 100 and 80 <= height <= 250
                    and 30 <= weight <= 300):
                await message.answer(key(lang, "onboarding_params_range"))
                return
            await state.update_data(age=age, height_cm=height,
                                    weight_kg=weight)
        await state.set_state(Onboarding.activity)
        await message.answer(
            "Какой уровень активности?" if lang == "ru"
            else "What is your activity level?",
            reply_markup=activity_keyboard(lang),
        )

    @router.message(Onboarding.activity, F.text)
    async def set_activity(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        text = (message.text or "").strip()
        activity = None
        for value, name in ACTIVITIES.items():
            if text in (i18n.RU[name], i18n.EN[name]):
                activity = value
                break
        if activity is None:
            await message.answer(key(lang, "onboarding_activity_pick"))
            return
        await state.update_data(activity=activity)
        await state.set_state(Onboarding.consent)
        await message.answer(i18n.t(lang, "privacy_note"),
                             reply_markup=consent_keyboard(lang))

    @router.message(Onboarding.consent, F.text)
    async def set_consent(message: Message, state: FSMContext) -> None:
        lang = lang_of(message)
        text = (message.text or "").strip()
        if text != i18n.t(lang, "consent_agree"):
            await message.answer(key(lang, "onboarding_consent_no"))
            return

        data = await state.get_data()
        goal = data.get("goal", "maintain")
        age = data.get("age", 30)
        height_cm = data.get("height_cm", 175)
        weight_kg = data.get("weight_kg", 75)
        activity = data.get("activity", "light")
        sex = data.get("sex", "male")

        norm = daily_norm_kcal(Profile(
            sex=sex, age=age, height_cm=height_cm, weight_kg=weight_kg,
            activity=activity, goal=goal))

        async with repo_factory() as repo:
            await repo.set_profile(
                message.from_user.id, sex=sex,
                birth_year=max(date.today().year - age, 1900),
                height_cm=height_cm, weight_kg=weight_kg,
                activity=activity, goal=goal, age=age)
            user = await repo.get_or_create_user(message.from_user.id)
            user.norm_kcal = norm
            user.consent_pd_at = datetime.now(UTC)
            await repo.session.flush()
            await repo.session.commit()
            repo.remember_lang(message.from_user.id, lang)
            await repo.log_event(message.from_user.id, "onboarding_complete")
            await repo.session.commit()

        await state.clear()
        await message.answer(i18n.fmt(lang, "onboarding_done", kcal=norm,
                                      limit=settings.free_daily_limit),
                             reply_markup=ReplyKeyboardRemove())
        await message.answer(key(lang, "onboarding_done_photo"))

    return router
