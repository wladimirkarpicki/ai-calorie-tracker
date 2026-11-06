"""Проверка подписи Telegram WebApp initData (HMAC-SHA256).

Схема Telegram: secret_key = HMAC_SHA256(key=b"WebAppData", msg=bot_token);
data_check_string = отсортированные пары "k=v" (кроме hash), соединённые
переводом строки; hash = hex(HMAC_SHA256(key=secret_key, msg=data_check_string)).
initData считается валидным не дольше 24 часов (поле auth_date).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE_SECONDS = 24 * 60 * 60


class InitDataError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode("utf-8"),
                    hashlib.sha256).digest()


def check_webapp_signature(token: str, init_data: str,
                           max_age: int = MAX_AGE_SECONDS) -> dict:
    """Возвращает распарсенные данные или бросает InitDataError."""
    pairs = parse_qsl(init_data, keep_blank_values=True)
    data = dict(pairs)
    received_hash = data.pop("hash", None)
    if not received_hash:
        raise InitDataError("hash_missing")
    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(data.items())
    )
    expected = hmac.new(_secret_key(token), data_check_string.encode("utf-8"),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise InitDataError("hash_mismatch")
    auth_date_raw = data.get("auth_date")
    if auth_date_raw is None:
        raise InitDataError("auth_date_missing")
    try:
        auth_date = int(auth_date_raw)
    except ValueError:
        raise InitDataError("auth_date_invalid") from None
    if max_age and int(time.time()) - auth_date > max_age:
        raise InitDataError("auth_date_expired")
    user_raw = data.get("user")
    if user_raw:
        data["user"] = json.loads(user_raw)
    return data


def user_id_from_init_data(init_data: dict) -> int:
    user = init_data.get("user")
    if isinstance(user, dict) and "id" in user:
        return int(user["id"])
    raise InitDataError("user_missing") from None
