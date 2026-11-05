"""Тесты подписи Telegram WebApp initData."""

import hashlib
import hmac
import sys
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.bot.webappauth import (  # noqa: E402
    InitDataError,
    check_webapp_signature,
    user_id_from_init_data,
)

TOKEN = "123456:AAHfakeTokenForTests"


def make_init_data(token: str = TOKEN, user_id: int = 42,
                   auth_date: int | None = None) -> str:
    auth_date = auth_date if auth_date is not None else int(time.time())
    fields = {
        "auth_date": str(auth_date),
        "query_id": "AAHtest",
        "user": f'{{"id":{user_id},"first_name":"Test"}}',
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, data_check_string.encode(),
                              hashlib.sha256).hexdigest()
    return urlencode(fields)


class WebAppAuthTests(unittest.TestCase):
    def test_valid(self):
        parsed = check_webapp_signature(TOKEN, make_init_data())
        self.assertEqual(user_id_from_init_data(parsed), 42)

    def test_wrong_token(self):
        with self.assertRaises(InitDataError) as ctx:
            check_webapp_signature("999:wrong", make_init_data())
        self.assertEqual(ctx.exception.reason, "hash_mismatch")

    def test_hash_missing(self):
        with self.assertRaises(InitDataError) as ctx:
            check_webapp_signature(TOKEN, "auth_date=1&user=%7B%7D")
        self.assertEqual(ctx.exception.reason, "hash_missing")

    def test_tampered_field(self):
        init = make_init_data()
        tampered = init.replace("query_id=AAHtest", "query_id=AAHhacked")
        with self.assertRaises(InitDataError) as ctx:
            check_webapp_signature(TOKEN, tampered)
        self.assertEqual(ctx.exception.reason, "hash_mismatch")

    def test_expired(self):
        old = int(time.time()) - 48 * 3600
        with self.assertRaises(InitDataError) as ctx:
            check_webapp_signature(TOKEN, make_init_data(auth_date=old))
        self.assertEqual(ctx.exception.reason, "auth_date_expired")

    def test_user_missing(self):
        token_time = int(time.time())
        fields = {"auth_date": str(token_time)}
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        fields["hash"] = hmac.new(secret, data_check_string.encode(),
                                  hashlib.sha256).hexdigest()
        parsed = check_webapp_signature(TOKEN, urlencode(fields))
        with self.assertRaises(InitDataError):
            user_id_from_init_data(parsed)


if __name__ == "__main__":
    unittest.main()
