"""Имя продукта: единственная точка конфигурации (docs/22).

Переименование = одна переменная окружения BRAND_NAME, либо правка
значения по умолчанию здесь. Все сообщения, инвойсы и описания берут
имя отсюда, чтобы не было расхождений.
"""

from __future__ import annotations

import os

DEFAULT_BRAND = "CalSnap"


def brand_name() -> str:
    return os.getenv("BRAND_NAME", DEFAULT_BRAND).strip() or DEFAULT_BRAND


def bot_username() -> str:
    return os.getenv("BOT_USERNAME", "calsnap_bot").strip().lstrip("@")


def invoice_title() -> str:
    return f"{brand_name()} Pro"


def deep_link_start() -> str:
    return f"https://t.me/{bot_username()}"
