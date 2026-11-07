"""Настройка личности бота: имя, описания, команды, menu button.

Почему отдельный скрипт: кнопка «меню» слева от поля ввода (menu
button) настраивается у BotFather и НЕ меняется автоматически - она
оставалась от предыдущего приложения на том же токене. Здесь она
переключается на наш список команд.

Запуск:
    python scripts/setup_bot_identity.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib import request as urlrequest

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.telegram.org/bot{token}/{method}"


def load_token() -> str:
    key = os.getenv("BOT_TOKEN", "")
    if not key:
        env = ROOT / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("BOT_TOKEN="):
                    return line.split("=", 1)[1].strip()
    return key


def call(token: str, method: str, payload: dict) -> dict:
    req = urlrequest.Request(
        API.format(token=token, method=method),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST")
    with urlrequest.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    token = load_token()
    if not token:
        print("BOT_TOKEN не найден (.env)")
        return 2

    name = os.getenv("BOT_NAME", "CalSnap")
    results = {}

    results["setMyName"] = call(token, "setMyName", {"name": name})

    results["setMyDescription"] = call(token, "setMyDescription", {
        "description": (
            "CalSnap: фото блюда -> калории и БЖУ, дневник питания, "
            "норма по вашим данным, рекомендации по дню и по неделе. "
            "Не медицинский сервис."
        )})

    results["setMyShortDescription"] = call(
        token, "setMyShortDescription",
        {"short_description": "Диетолог в Telegram: калории по фото."})

    # menu button: раньше висела от другого приложения на этом токене
    results["setChatMenuButton"] = call(token, "setChatMenuButton", {
        "menu_button": {"type": "commands"}})

    results["setMyCommands"] = call(token, "setMyCommands", {
        "commands": [
            {"command": "start", "description": "Начать / Start"},
            {"command": "menu", "description": "Меню"},
            {"command": "today", "description": "Сегодня / Today"},
            {"command": "advice", "description": "Рекомендации / Advice"},
            {"command": "tariff", "description": "Тариф / Tariff"},
            {"command": "privacy", "description": "Приватность / Privacy"},
            {"command": "paysupport", "description": "Поддержка оплаты"},
            {"command": "delete_me", "description": "Удалить данные"},
        ]})
    # команды для английской аудитории
    results["setMyCommands(en)"] = call(token, "setMyCommands", {
        "language_code": "en",
        "commands": [
            {"command": "start", "description": "Start"},
            {"command": "menu", "description": "Menu"},
            {"command": "today", "description": "Today"},
            {"command": "advice", "description": "Advice"},
            {"command": "tariff", "description": "Tariff"},
            {"command": "privacy", "description": "Privacy"},
            {"command": "paysupport", "description": "Payment support"},
            {"command": "delete_me", "description": "Delete my data"},
        ]})

    for key, res in results.items():
        print(f"{'OK  ' if res.get('ok') else 'FAIL'} {key}")

    me = call(token, "getMe", {})
    if me.get("ok"):
        r = me["result"]
        print(f"\nbot: @{r.get('username')}, name={r.get('first_name')!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
