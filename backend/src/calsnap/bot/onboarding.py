"""Онбординг бота: цель, параметры, согласие (152-ФЗ).

Баги, которые это чинит (найдено заказчиком 07.11.2026): кнопки
онбординга ("Снизить вес", "Поддержать", "Набрать массу") падали в
meal_handlers и обрабатывались как описание еды ("не разобрал текст").

Решение: явный FSM. Пока пользователь в состоянии онбординга, его
текст перехватывает этот роутер, а meal_handlers не видит сообщение.
Роутер подключается в диспетчере ДО meal-роутера.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from calsnap.bot import i18n
from calsnap.core.norm import Profile, daily_norm_kcal

logger = logging.getLogger(__name__)

GOALS = {
    "weight_loss": ("onboarding_goal_loss", "onboarding_goal_loss"),
    "maintain": ("onboarding_goal_keep", "onboarding_goal_keep"),
    "mass": ("onboarding_goal_mass", "onboarding_goal_mass"),
}

ACTIVITIES = {
    "sedentary": ("activity_sedentary", "activity_sedentary"),
    "light": ("activity_light", "activity_light"),
    "moderate": ("activity_moderate", "activity_moderate"),
    "high": ("activity_high", "activity_high"),
}


class Onboarding(StatesGroup):
    goal = State()
    sex = State()
    params = State()
    activity = State()
    consent = State()


def build_onboarding_router(settings, repo_factory) -> Router:
    router = Router(name="onboarding")

    def goal_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text=i18n.t(lang, "onboarding_goal_loss")),
                 KeyboardButton(text=i18n.t(lang, "onboarding_goal_keep"))],
                [KeyboardButton(text=i18n.t(lang, "onboarding_goal_mass"))],
            ],
            resize_keyboard=True,
        )

    def sex_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="Женский"),
                 KeyboardButton(text="Мужской")],
            ],
            resize_keyboard=True,
        )

    def activity_keyboard(lang: str) -> ReplyKeyboardMarkup:
        rows = [
            [KeyboardButton(text=i18n.t(lang, "activity_sedentary")),
             KeyboardButton(text=i18n.t(lang, "activity_light"))],
            [KeyboardButton(text=i18n.t(lang, "activity_moderate")),
             KeyboardButton(text=i18n.t(lang, "activity_high"))],
        ]
        return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)

    def consent_keyboard(lang: str) -> ReplyKeyboardMarkup:
        return ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="Согласен"),
                       KeyboardButton(text="Не согласен")]],
            resize_keyboard=True,
        )

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        lang = settings.default_lang
        if message.from_user and message.from_user.language_code:
            lang = i18n.normalize(message.from_user.language_code)
        await state.clear()
        await state.set_state(Onboarding.goal)
        async with repo_factory() as repo:
            await repo.get_or_create_user(message.from_user.id, lang)
            repo.remember_lang(message.from_user.id, lang)
            await repo.session.commit()
        await message.answer(
            i18n.t(lang, "onboarding_goal"),
            reply_markup=goal_keyboard(lang),
        )

    @router.message(Onboarding.goal, F.text)
    async def set_goal(message: Message, state: FSMContext) -> None:
        lang = settings.default_lang
        text = (message.text or "").strip()
        goal = None
        for value, (ru_key, en_key) in GOALS.items():
            if text in (i18n.RU[ru_key], i18n.EN[en_key]):
                goal = value
                break
        if goal is None:
            await message.answer(
                "Выбери цель кнопкой ниже."
                if lang == "ru" else "Pick a goal with the button below.")
            return
        await state.update_data(goal=goal)
        await state.set_state(Onboarding.sex)
        await message.answer("Твой пол?", reply_markup=sex_keyboard(lang))

    @router.message(Onboarding.sex, F.text)
    async def set_sex(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip().lower()
        if text in ("женский", "female"):
            sex = "female"
        elif text in ("мужской", "male"):
            sex = "male"
        else:
            await message.answer("Выбери пол кнопкой.")
            return
        await state.update_data(sex=sex)
        await state.set_state(Onboarding.params)
        await message.answer(
            "Напиши: возраст, рост (см) и вес (кг) через пробел.\n"
            "Пример: 30 180 80\n\n"
            "Можно написать «Пропустить» - тогда возьму средние значения.")

    @router.message(Onboarding.params, F.text)
    async def set_params(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if text.lower() in ("пропустить", "skip"):
            await state.update_data(age=30, height_cm=175, weight_kg=75)
        else:
            parts = text.replace(",", " ").split()
            try:
                age, height, weight = (int(parts[0]), int(parts[1]),
                                       int(parts[2]))
            except (ValueError, IndexError):
                await message.answer(
                    "Не разобрал. Напиши три числа: возраст, рост, вес.\n"
                    "Пример: 30 180 80")
                return
            if not (10 <= age <= 100 and 80 <= height <= 250
                    and 30 <= weight <= 300):
                await message.answer(
                    "Проверь числа: возраст 10-100, рост 80-250 см, "
                    "вес 30-300 кг.")
                return
            await state.update_data(age=age, height_cm=height,
                                    weight_kg=weight)
        await state.set_state(Onboarding.activity)
        lang = settings.default_lang
        await message.answer("Какой уровень активности?",
                             reply_markup=activity_keyboard(lang))

    @router.message(Onboarding.activity, F.text)
    async def set_activity(message: Message, state: FSMContext) -> None:
        lang = settings.default_lang
        text = (message.text or "").strip()
        activity = None
        for value, (ru_key, en_key) in ACTIVITIES.items():
            if text in (i18n.RU[ru_key], i18n.EN[en_key]):
                activity = value
                break
        if activity is None:
            await message.answer("Выбери активность кнопкой ниже.")
            return
        await state.update_data(activity=activity)
        await state.set_state(Onboarding.consent)
        await message.answer(i18n.t(lang, "privacy_note"),
                             reply_markup=consent_keyboard(lang))

    @router.message(Onboarding.consent, F.text)
    async def set_consent(message: Message, state: FSMContext) -> None:
        lang = settings.default_lang
        text = (message.text or "").strip().lower()
        if text not in ("согласен", "agree", "yes"):
            await message.answer(
                "Без согласия на обработку данных бот не может хранить "
                "дневник. Нажми «Согласен», если готов.")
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

        await state.clear()
        await message.answer(
            i18n.fmt(lang, "onboarding_done", kcal=norm,
                     limit=settings.free_daily_limit))
        await message.answer(
            "Пришли фото еды, и я покажу калории и БЖУ."
            if lang == "ru" else
            "Send a food photo and I will show calories and macros.")

    return router
