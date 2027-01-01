"""Штрихкоды: поиск продукта в OFF и perek.us, разбор в КБЖУ.

Чистые функции разбора + HTTP-клиенты с инъекцией (для тестов).
Результат кешируется в food_ref, чтобы не платить повторно.
"""

from __future__ import annotations

from dataclasses import dataclass

from calsnap.core.nutrition import Macros


@dataclass(frozen=True)
class Product:
    barcode: str
    name: str
    brand: str
    kcal_100g: float
    protein_100g: float
    fat_100g: float
    carbs_100g: float
    source: str          # off | perekus | usda
    serving_grams: float | None = None


def product_macros(product: Product, grams: float) -> Macros:
    """Макросы продукта на заданный вес (граммы)."""
    factor = grams / 100.0
    return Macros(
        protein_g=product.protein_100g * factor,
        fat_g=product.fat_100g * factor,
        carbs_g=product.carbs_100g * factor,
        alcohol_g=0.0,
    )


def product_kcal(product: Product, grams: float) -> float:
    return product.kcal_100g * grams / 100.0


def suggested_grams(product: Product) -> float:
    if product.serving_grams:
        return float(product.serving_grams)
    return 100.0


def normalize_barcode(raw: str) -> str:
    """Оставляем цифры; EAN-13/8 и UPC-A допустимы."""
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not (8 <= len(digits) <= 14):
        raise ValueError("barcode must be 8..14 digits")
    return digits


# Имя, когда база не знает названия; бот показывает его на языке
# пользователя (i18n product_unnamed)
UNNAMED = "продукт"


def parse_off_product(barcode: str, payload: dict) -> Product | None:
    product = (payload or {}).get("product") or {}
    nutriments = product.get("nutriments") or {}
    kcal = nutriments.get("energy-kcal_100g")
    if kcal is None:
        energy = nutriments.get("energy_100g")
        kcal = (energy or 0) / 4.184 if energy else None
    if kcal is None:
        return None
    return Product(
        barcode=barcode,
        name=product.get("product_name") or UNNAMED,
        brand=product.get("brands") or "",
        kcal_100g=float(kcal or 0),
        protein_100g=float(nutriments.get("proteins_100g") or 0),
        fat_100g=float(nutriments.get("fat_100g") or 0),
        carbs_100g=float(nutriments.get("carbohydrates_100g") or 0),
        source="off",
        serving_grams=product.get("serving_quantity"),
    )


def parse_perekus_product(barcode: str, payload: dict) -> Product | None:
    item = (payload or {}).get("item") or payload or {}
    kcal = item.get("kcal") or item.get("calories")
    if not kcal:
        return None
    return Product(
        barcode=barcode,
        name=item.get("name") or UNNAMED,
        brand=item.get("brand") or "",
        kcal_100g=float(kcal),
        protein_100g=float(item.get("protein") or 0),
        fat_100g=float(item.get("fat") or 0),
        carbs_100g=float(item.get("carbs") or 0),
        source="perekus",
        serving_grams=item.get("grams"),
    )


class BarcodeLookup:
    """Поиск по OFF (бесплатно), затем perek.us (если задан ключ)."""

    OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
    PEREKUS_URL = "https://perek.us/api/product/{barcode}"

    def __init__(self, perekus_api_key: str = "", http_get=None) -> None:
        self.perekus_api_key = perekus_api_key
        self.http_get = http_get or self._default_get

    def _default_get(self, url: str, headers: dict) -> dict:
        from urllib import request as urlrequest

        req = urlrequest.Request(url, headers=headers)
        with urlrequest.urlopen(req, timeout=20) as resp:
            import json

            return json.loads(resp.read().decode("utf-8"))

    def lookup(self, barcode: str) -> Product | None:
        code = normalize_barcode(barcode)
        try:
            off = self.http_get(self.OFF_URL.format(barcode=code), {})
            product = parse_off_product(code, off)
            if product:
                return product
        except Exception:
            pass
        if self.perekus_api_key:
            try:
                data = self.http_get(
                    self.PEREKUS_URL.format(barcode=code),
                    {"Authorization": f"Bearer {self.perekus_api_key}"},
                )
                return parse_perekus_product(code, data)
            except Exception:
                return None
        return None
