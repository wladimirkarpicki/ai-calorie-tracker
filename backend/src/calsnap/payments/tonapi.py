"""tonapi-клиент: верификация jetton-платежей на нашем кошельке.

Факты (research, docs/17):

- без ключа 1 запрос/4 с, с токеном лимит по плану tonconsole;
- продукшн: свой ключ, exponential backoff с джиттером, уважение
  Retry-After, семафор на concurrency;
- для USDT: master allowlist, decimals 6, проверка связи
  master <-> jetton wallet;
- статус finalized = необратимо (masterchain, около 1 с после
  Catchain 2.0), на confirmed не выдать.
"""

from __future__ import annotations

import json
import logging
import random
import time
from urllib import error as urlerror
from urllib import request as urlrequest

logger = logging.getLogger(__name__)

TONAPI_BASE = "https://tonapi.io/v2/blockchain"
NOTIFICATION_OPCODE = 0x7362D09C


class TonapiError(RuntimeError):
    pass


class TonapiClient:
    def __init__(self, api_key: str = "", max_retries: int = 4,
                 base_delay: float = 0.5, rps: float = 4.0) -> None:
        import os

        self.api_key = api_key or os.getenv("TONAPI_KEY", "")
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.min_interval = 1.0 / max(rps, 0.1)
        self._last_call = 0.0

    def _get(self, path: str, params: str = "") -> dict:
        url = f"{TONAPI_BASE}{path}{params}"
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        for attempt in range(self.max_retries + 1):
            wait = max(0.0, self.min_interval - (time.monotonic() - self._last_call))
            if wait:
                time.sleep(wait)
            self._last_call = time.monotonic()
            try:
                req = urlrequest.Request(url, headers=headers)
                with urlrequest.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urlerror.HTTPError as exc:
                if exc.code == 429:
                    retry_after = float(exc.headers.get("Retry-After", 0)) if \
                        exc.headers else 0.0
                    delay = max(retry_after,
                                self.base_delay * (2 ** attempt) *
                                (1 + random.random()))
                    logger.warning("tonapi 429, retry in %.1fs", delay)
                    time.sleep(delay)
                    continue
                raise TonapiError(f"tonapi http {exc.code}: {exc.read()[:120]}") from exc
            except Exception as exc:
                delay = self.base_delay * (2 ** attempt) * (1 + random.random())
                logger.warning("tonapi error %s, retry in %.1fs", exc, delay)
                time.sleep(delay)
        raise TonapiError("tonapi retries exhausted")

    def account_transactions(self, account_id: str, since_ts: int = 0) -> list[dict]:
        """Транзакции jetton-кошелька, отфильтрованные по времени."""
        path = f"/accounts/{account_id}/transactions"
        data = self._get(path, "?limit=50")
        transactions = data.get("transactions") or []
        if since_ts <= 0:
            return transactions
        return [tx for tx in transactions
                if int(tx.get("utime", 0)) >= since_ts]

    def jetton_wallet_address(self, master: str, owner: str) -> str:
        """get_wallet_address: связь master и jetton-кошелька получателя."""
        payload = {
            "address": master,
            "method": "get_wallet_address",
            "stack": [["tvm.Slice", owner]],
        }
        url = f"{TONAPI_BASE}/accounts/{master}/runGetMethod"
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        data = None
        for attempt in range(self.max_retries + 1):
            try:
                req = urlrequest.Request(
                    url, data=json.dumps(payload).encode("utf-8"),
                    headers=headers, method="POST")
                with urlrequest.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urlerror.HTTPError as exc:
                if exc.code == 429:
                    delay = self.base_delay * (2 ** attempt) * (1 + random.random())
                    time.sleep(delay)
                    continue
                raise TonapiError(f"tonapi http {exc.code}") from exc
        if data is None:
            raise TonapiError("tonapi get_wallet_address retries exhausted")
        # ответ: {"decoded": {"address": "..."}} или items с int:
        decoded = (data.get("decoded") or {}).get("address")
        if decoded:
            return str(decoded)
        raise TonapiError("jetton wallet address not found")


def parse_notification(tx: dict) -> dict | None:
    """transfer_notification из in_msg транзакции нашего jetton-кошелька."""
    if tx.get("out_msgs"):
        return None
    in_msg = tx.get("in_msg") or {}
    opcode = in_msg.get("opcode")
    if opcode is None:
        return None
    try:
        code = int(opcode, 16)
    except (TypeError, ValueError):
        return None
    if code != NOTIFICATION_OPCODE:
        return None
    forward = in_msg.get("forward_payload") or {}
    memo = None
    for key in ("value", "text", "comment"):
        if forward.get(key):
            memo = str(forward[key])
            break
    amount = in_msg.get("amount")
    return {
        "memo": memo,
        "amount": int(amount) if amount is not None else None,
        "source": in_msg.get("source"),
        "tx_hash": tx.get("hash"),
        "utime": int(tx.get("utime", 0)),
    }


def is_final(tx: dict) -> bool:
    """masterchain-финальность: until_finalized закрыт."""
    return bool(tx.get("now_finalized") or tx.get("finalized"))
