"""Крипто-рейл Cryptomus: инвойс, MD5-подпись, вебхук.

Факты (research ноябрь 2026, docs/16):

- подпись запроса: md5(base64(json_body) + payment_api_key);
- подпись вебхука: md5(base64(json_body без sign) + webhook_key);
- идемпотентность создания: повторный order_id возвращает существующий
  инвойс, новый не создаётся;
- статусы: confirm_check -> paid -> paid_over, is_final финализирует;
  Pro выдаём только на paid + is_final;
- дополнительно: cronовая сверка GET /v1/payment/details (reconciliaция
  на случай потерянного вебхука);
- 282-ФЗ: с 01.09.2026 оплата криптой товаров и услуг внутри РФ
  запрещена для плательщика (см. risks), рейл позиционируем для
  международной аудитории.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import uuid
from urllib import request as urlrequest

from calsnap.payments.base import (
    Invoice,
    Money,
    PaymentEvent,
    PaymentStatus,
    PlanKind,
    RailKind,
)

logger = logging.getLogger(__name__)

API_URL = "https://api.cryptomus.com/v1/payment"
DETAILS_URL = "https://api.cryptomus.com/v1/payment/details"

# Цены в USD для крипто-рейла (рублёвые эквиваленты docs/03)
USD_AMOUNTS = {
    PlanKind.PRO_MONTH: "2.99",
    PlanKind.PRO_YEAR: "19.99",
}


class CryptomusError(RuntimeError):
    pass


def sign_request(body_json: str, payment_key: str) -> str:
    payload = base64.b64encode(body_json.encode("utf-8"))
    return hashlib.md5(payload + payment_key.encode("utf-8")).hexdigest()


def verify_webhook(body: bytes, webhook_key: str, sign: str | None) -> bool:
    if not sign:
        return False
    data = json.loads(body.decode("utf-8") or "{}")
    data.pop("sign", None)
    normalized = json.dumps(data, separators=(",", ":"))
    expected = hashlib.md5(
        base64.b64encode(normalized.encode("utf-8")) + webhook_key.encode("utf-8")
    ).hexdigest()
    return hmac.compare_digest(expected, sign)


def generate_reference(user_id: int) -> str:
    """Наш reference, он же order_id Cryptomus (alpha_dash, уникален)."""
    return f"p{user_id}-{uuid.uuid4().hex[:12]}"


class CryptomusRail:
    kind = RailKind.CRYPTO_GATEWAY

    def __init__(self, merchant_id: str = "", payment_api_key: str = "",
                 webhook_key: str = "",
                 url_callback: str = "",
                 url_return: str = "https://t.me/calsnap_bot",
                 http_post=None) -> None:
        self.merchant_id = merchant_id or os.getenv("CRYPTOMUS_MERCHANT_ID", "")
        self.payment_api_key = payment_api_key or os.getenv("CRYPTOMUS_API_KEY", "")
        self.webhook_key = webhook_key or os.getenv("CRYPTOMUS_WEBHOOK_KEY", "")
        self.url_callback = url_callback or os.getenv(
            "CRYPTOMUS_CALLBACK_URL", "https://example.com/webhook/cryptomus")
        self.url_return = url_return
        self.http_post = http_post or self._default_post

    def _default_post(self, url: str, body: str, headers: dict,
                      timeout: float = 30.0) -> dict:
        req = urlrequest.Request(url, data=body.encode("utf-8"),
                                 headers=headers, method="POST")
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    async def create_invoice(self, reference: str, plan: PlanKind,
                             description: str,
                             **_ignored) -> Invoice:
        if not (self.merchant_id and self.payment_api_key):
            raise CryptomusError("cryptomus keys are not configured")
        amount = Money(
            amount_minor=int(float(USD_AMOUNTS[plan]) * 100),
            currency="USD",
        )
        payload = {
            "amount": USD_AMOUNTS[plan],
            "currency": "USD",
            "order_id": reference,
            "url_callback": self.url_callback,
            "url_return": self.url_return,
            "lifetime": 3600,
            "to_currency": "USDT",
        }
        body = json.dumps(payload, separators=(",", ":"))
        headers = {
            "merchant": self.merchant_id,
            "sign": sign_request(body, self.payment_api_key),
            "Content-Type": "application/json",
        }
        try:
            response = self.http_post(API_URL, body, headers)
        except Exception as exc:
            raise CryptomusError(f"cryptomus api failed: {exc}") from exc
        result = response.get("result") or {}
        url = result.get("url")
        if not url:
            raise CryptomusError(f"cryptomus response without url: {response}")
        return Invoice(
            rail=self.kind,
            reference=reference,
            amount=amount,
            description=description,
            deep_link=url,
        )

    def fetch_payment_details(self, uuid_or_order: str) -> dict:
        """Сверка статуса платежа (reconciliaция, вызывается из cron)."""
        payload = json.dumps({"uuid": uuid_or_order}, separators=(",", ":"))
        headers = {
            "merchant": self.merchant_id,
            "sign": sign_request(payload, self.payment_api_key),
            "Content-Type": "application/json",
        }
        return self.http_post(DETAILS_URL, payload, headers)

    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:
        sign = headers.get("sign") or headers.get("Sign")
        if not verify_webhook(body, self.webhook_key, sign):
            raise CryptomusError("bad webhook signature")
        data = json.loads(body.decode("utf-8"))
        data.pop("sign", None)
        status = str(data.get("status", ""))
        is_final = bool(data.get("is_final"))
        paid = status == "paid" and is_final
        return PaymentEvent(
            reference=str(data.get("order_id", "")),
            status=PaymentStatus.PAID if paid else PaymentStatus.FAILED,
            rail=self.kind,
            provider_charge_id=str(data.get("txid") or data.get("uuid") or ""),
            payload=data,
        )


def fetch_payment_details(uuid_or_order: str) -> dict:
    """Сверка статуса платежа (reconciliaция, вызов раз в 5 минут в cron)."""
    merchant_id = os.getenv("CRYPTOMUS_MERCHANT_ID", "")
    api_key = os.getenv("CRYPTOMUS_API_KEY", "")
    if not (merchant_id and api_key):
        raise CryptomusError("cryptomus keys are not configured")
    payload = json.dumps({"uuid": uuid_or_order}, separators=(",", ":"))
    headers = {
        "merchant": merchant_id,
        "sign": sign_request(payload, api_key),
        "Content-Type": "application/json",
    }
    req = urlrequest.Request(DETAILS_URL, data=payload.encode("utf-8"),
                             headers=headers, method="POST")
    with urlrequest.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))
