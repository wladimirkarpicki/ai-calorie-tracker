"""Хендлеры ввода еды текстом и штрихкодом (US-14, US-15).

Текст ("вчера съел плов и салат") -> дигест через ту же цепочку
vision (vision/text.py) -> превью-карточка -> "Готово" пишет в дневник.
Штрихкод (цифры от упаковки) -> BarcodeLookup (OFF, затем perek.us)
-> КБЖУ на порцию -> кнопки записи порции.

Фабрика-паттерн (docs/14): превью до подтверждения, запись только
после "Готово".
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, replace
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from calsnap.bot import i18n

# paywall-клавиатура живёт в handlers (единый вид обхода лимита),
# handlers не импортирует meal_handlers, поэтому цикла нет.
from calsnap.bot.handlers import paywall_keyboard
from calsnap.core.barcode import (
    UNNAMED,
    BarcodeLookup,
    Product,
    product_kcal,
    product_macros,
    suggested_grams,
)
from calsnap.core.digest import Digest, DigestItem
from calsnap.core.limits import is_exhausted
from calsnap.core.nutrition import Macros, apply_range, energy_from_macros
from calsnap.vision.text import parse_text_meal

BARCODE_RE = re.compile(r"^\d{8,14}$")


def _fmt_range(kcal: float, range_pct: float) -> str:
    lo, hi = apply_range(kcal, range_pct)
    return f"{lo}-{hi}"


def _digest_kcal(digest: Digest) -> tuple[int, int]:
    protein = sum(i.grams * 0.08 for i in digest.items)
    fat = sum(i.grams * 0.06 for i in digest.items)
    carbs = sum(i.grams * 0.15 for i in digest.items)
    total = energy_from_macros(Macros(protein_g=protein, fat_g=fat,
                                      carbs_g=carbs,
                                      alcohol_g=digest.alcohol_grams)).kcal
    return apply_range(total, digest.range_pct)


def _digest_to_jsonable(digest: Digest) -> dict:
    data = asdict(digest)
    data.pop("raw", None)
    return json.loads(json.dumps(data, default=float))


def _digest_from_jsonable(payload: dict) -> Digest:
    items = tuple(
        DigestItem(
            name=str(i.get("name", "")),
            grams=float(i.get("grams", 0)),
            confidence=float(i.get("confidence", 0)),
            hidden=bool(i.get("hidden", False)),
        )
        for i in payload.get("items", [])
    )
    return Digest(
        dish=str(payload.get("dish", "")),
        total_grams=float(payload.get("total_grams", 0)),
        confidence=float(payload.get("confidence", 0)),
        items=items,
        alcohol_grams=float(payload.get("alcohol_grams", 0)),
        range_pct=float(payload.get("range_pct", 15)),
        portion_note=str(payload.get("portion_note", "")),
    )


def build_meal_router(settings, repo_factory, http_client) -> Router:
    """repo_factory: async context manager -> Repository."""
    router = Router(name="meals")

    @router.message(F.text.regexp(BARCODE_RE))
    async def barcode(message: Message) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(message.from_user.id)
            quota = await repo.quota_of(message.from_user.id)
        if is_exhausted(quota):
            await message.answer(
                i18n.fmt(lang, "limit_reached",
                         limit=settings.free_daily_limit),
                reply_markup=paywall_keyboard(lang))
            return
        lookup = BarcodeLookup()      # OFF без ключа; perekus при наличии
        product = lookup.lookup(message.text.strip())
        if product is None:
            await message.answer(i18n.t(lang, "barcode_not_found"))
            return
        product = _localized(product, lang)
        grams = suggested_grams(product)
        text = _product_card(product, grams, lang)
        keyboard = _portion_keyboard(product.barcode, product.serving_grams,
                                     lang)
        await message.answer(text, reply_markup=keyboard)

    @router.callback_query(F.data.startswith("bc:"))
    async def barcode_record(call: CallbackQuery, state: FSMContext) -> None:
        _, barcode, grams_raw = call.data.split(":", 2)
        grams = float(grams_raw)
        async with repo_factory() as repo:
            lang = await repo.lang_of(call.from_user.id)
        lookup = BarcodeLookup()
        product = lookup.lookup(barcode)
        if product is None:
            await call.answer(i18n.t(lang, "product_gone"), show_alert=True)
            return
        product = _localized(product, lang)
        async with repo_factory() as repo:
            await _save_product_meal(repo, call.from_user.id,
                                            product, grams)
            await repo.session.commit()
        await call.answer()
        await call.message.edit_reply_markup(None)
        await call.message.answer(i18n.fmt(
            lang, "meal_saved", name=product.name,
            kcal=product_kcal(product, grams)))

    @router.message(F.text.func(lambda t: bool(t) and not t.startswith("/")
                                 and len(t.split()) > 1
                                 and not BARCODE_RE.match(t or "")))
    async def text_meal(message: Message, state: FSMContext) -> None:
        lang = i18n.normalize(
            message.from_user.language_code if message.from_user else None)
        async with repo_factory() as repo:
            quota = await repo.quota_of(message.from_user.id)
        if is_exhausted(quota):
            await message.answer(
                i18n.fmt(lang, "limit_reached",
                         limit=settings.free_daily_limit),
                reply_markup=paywall_keyboard(lang))
            return
        try:
            digest = await parse_text_meal(
                text=message.text,
                lang=lang,
                api_key=settings.google_ai_studio_key,
            )
        except Exception:
            await message.answer(i18n.t(lang, "text_parse_error"))
            return
        lo, hi = _digest_kcal(digest)
        await state.update_data(
            pending_digest=_digest_to_jsonable(digest),
            pending_digest_kcal=[lo, hi],
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=i18n.t(lang, "meal_done"),
                                 callback_data="text:done"),
            InlineKeyboardButton(text=i18n.t(lang, "meal_edit"),
                                 callback_data="text:edit"),
        ]])
        await message.answer(
            i18n.fmt(lang, "text_meal_card", dish=digest.dish,
                     kcal_min=lo, kcal_max=hi, grams=digest.total_grams),
            reply_markup=keyboard,
        )

    @router.callback_query(F.data == "text:done")
    async def text_record(call: CallbackQuery, state: FSMContext) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(call.from_user.id)
        data = await state.get_data()
        payload = data.get("pending_digest")
        if not payload:
            await call.answer(
                "Черновик устарел, пришли текст ещё раз" if lang == "ru"
                else "Draft expired, send the text again",
                show_alert=True)
            return
        digest = _digest_from_jsonable(payload)
        async with repo_factory() as repo:
            await repo.save_meal_from_digest(
                user_id=call.from_user.id, digest=digest,
                model="text-chain:free", photo_file_id=None)
            await repo.session.commit()
        await state.update_data(pending_digest=None)
        await call.answer()
        await call.message.edit_reply_markup(None)
        async with repo_factory() as repo:
            lang = await repo.lang_of(call.from_user.id)
        await call.message.answer(i18n.t(lang, "meal_saved_diary"))

    @router.callback_query(F.data == "text:edit")
    async def text_edit(call: CallbackQuery) -> None:
        async with repo_factory() as repo:
            lang = await repo.lang_of(call.from_user.id)
        await call.answer()
        await call.message.answer(i18n.t(lang, "text_edit_hint"))

    return router


async def _save_product_meal(repo, user_id: int, product: Product,
                            grams: float) -> int:
    """Пишем приём из продукта (off/perekus) без LLM: точные КБЖУ."""
    from datetime import UTC, datetime

    from calsnap.db.models import Meal, MealItem

    macros = product_macros(product, grams)
    kcal = product_kcal(product, grams)
    now = datetime.now(UTC)
    meal = Meal(
        user_id=user_id,
        eaten_at=now,
        meal_type="snack",
        source="barcode",
        status="manual",
        kcal_min=int(round(kcal * 0.9)),
        kcal_max=int(round(kcal * 1.1)),
        protein_g=round(macros.protein_g, 1),
        fat_g=round(macros.fat_g, 1),
        carbs_g=round(macros.carbs_g, 1),
        alcohol_g=0,
        confidence=Decimal("0.90"),
        model=f"barcode:{product.source}",
        created_at=now,
    )
    repo.session.add(meal)
    await repo.session.flush()
    repo.session.add(MealItem(
        meal_id=meal.id, name_raw=product.name, grams=grams,
        kcal_min=meal.kcal_min, kcal_max=meal.kcal_max,
        protein_g=meal.protein_g, fat_g=meal.fat_g,
        carbs_g=meal.carbs_g, confidence=Decimal("0.90"),
    ))
    await repo.session.flush()
    return meal.id


def _localized(product: Product, lang: str) -> Product:
    """Продукт без названия в базе называем на языке пользователя."""
    if product.name != UNNAMED:
        return product
    return replace(product, name=i18n.t(lang, "product_unnamed"))


def _product_card(product: Product, grams: float, lang: str) -> str:
    macros = product_macros(product, grams)
    return i18n.fmt(
        lang, "product_card",
        name=product.name,
        brand=product.brand or "-",
        kcal=product_kcal(product, grams),
        grams=grams,
        kcal_100g=product.kcal_100g,
        protein=macros.protein_g,
        fat=macros.fat_g,
        carbs=macros.carbs_g,
        source=product.source,
    )


def _portion_keyboard(barcode: str, serving_grams,
                      lang: str) -> InlineKeyboardMarkup:
    options = [100.0]
    if serving_grams:
        options.insert(0, float(serving_grams))
    buttons = [
        InlineKeyboardButton(text=i18n.fmt(lang, "save_grams", g=g),
                             callback_data=f"bc:{barcode}:{g:.0f}")
        for g in options
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])
