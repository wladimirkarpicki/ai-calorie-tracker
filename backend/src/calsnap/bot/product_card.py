"""Карточка продукта по штрихкоду: общая для цифр и фото."""

from __future__ import annotations

from dataclasses import replace

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from calsnap.bot import i18n
from calsnap.core.barcode import UNNAMED, Product, product_kcal, product_macros


def localized(product: Product, lang: str) -> Product:
    """Продукт без названия в базе называем на языке пользователя."""
    if product.name != UNNAMED:
        return product
    return replace(product, name=i18n.t(lang, "product_unnamed"))


def product_card(product: Product, grams: float, lang: str) -> str:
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


def portion_keyboard(barcode: str, serving_grams,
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
