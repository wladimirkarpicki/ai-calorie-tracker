"""Валидация ответа vision-модели (дигест блюда).

Модель обязана вернуть строго JSON по схеме docs/07. Этот модуль
проверяет структуру и нормализует значения, чтобы ошибка распознавания
не ломала дневник. Без сторонних зависимостей.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_ITEMS = 12
MIN_ITEMS = 1
MIN_TOTAL_G = 20
MAX_TOTAL_G = 1500
MAX_RANGE_PCT = 50


class DigestError(ValueError):
    """Ответ модели не прошёл валидацию. code машинно-читаемый."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DigestItem:
    name: str
    grams: float
    confidence: float
    hidden: bool = False
    kcal: float | None = None
    protein_g: float | None = None
    fat_g: float | None = None
    carbs_g: float | None = None


@dataclass(frozen=True)
class Digest:
    dish: str
    total_grams: float
    confidence: float
    items: tuple[DigestItem, ...]
    alcohol_grams: float = 0.0
    range_pct: float = 15.0
    portion_note: str = ""
    raw: dict = field(default_factory=dict, repr=False, compare=False)


def _num(value, code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DigestError(code, f"expected number, got {type(value).__name__}")
    result = float(value)
    if result != result or result in (float("inf"), float("-inf")):
        raise DigestError(code, "not a finite number")
    return result


def _opt_num(value, code: str) -> float | None:
    """Необязательное число: None допустим, но None-строки - нет."""
    if value is None:
        return None
    return _num(value, code)


def parse_digest(payload: object) -> Digest:
    if not isinstance(payload, dict):
        raise DigestError("not_object", "digest must be a JSON object")
    raw = payload

    dish = raw.get("dish")
    if not isinstance(dish, str) or not dish.strip():
        raise DigestError("dish_missing", "dish must be a non-empty string")
    dish = dish.strip()[:120]

    total_grams = _num(raw.get("total_grams"), "total_grams_type")
    if total_grams and not MIN_TOTAL_G <= total_grams <= MAX_TOTAL_G:
        raise DigestError(
            "total_grams_range",
            f"total_grams must be within {MIN_TOTAL_G}..{MAX_TOTAL_G}",
        )

    confidence = _num(raw.get("confidence"), "confidence_type")
    if not 0 <= confidence <= 1:
        raise DigestError("confidence_range", "confidence must be within 0..1")

    items_raw = raw.get("items")
    if not isinstance(items_raw, list) or not MIN_ITEMS <= len(items_raw) <= MAX_ITEMS:
        raise DigestError(
            "items_count",
            f"items must be a list of {MIN_ITEMS}..{MAX_ITEMS} entries",
        )

    items: list[DigestItem] = []
    for entry in items_raw:
        if not isinstance(entry, dict):
            raise DigestError("item_not_object", "each item must be an object")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DigestError("item_name_missing", "item name must be a string")
        grams = _num(entry.get("grams"), "item_grams_type")
        if grams <= 0 or grams > MAX_TOTAL_G:
            raise DigestError("item_grams_range", "item grams out of range")
        item_conf = _num(entry.get("confidence"), "item_confidence_type")
        if not 0 <= item_conf <= 1:
            raise DigestError("item_confidence_range", "item confidence out of range")
        hidden = entry.get("hidden", False)
        if not isinstance(hidden, bool):
            raise DigestError("item_hidden_type", "hidden must be boolean")
        kcal = _opt_num(entry.get("kcal"), "item_kcal_type")
        protein = _opt_num(entry.get("protein_g"), "item_protein_type")
        fat = _opt_num(entry.get("fat_g"), "item_fat_type")
        carbs = _opt_num(entry.get("carbs_g"), "item_carbs_type")
        items.append(
            DigestItem(
                name=name.strip()[:80],
                grams=grams,
                confidence=item_conf,
                hidden=hidden,
                kcal=kcal,
                protein_g=protein,
                fat_g=fat,
                carbs_g=carbs,
            )
        )

    alcohol_grams = raw.get("alcohol_grams", 0.0)
    alcohol_grams = _num(alcohol_grams, "alcohol_grams_type")
    if not 0 <= alcohol_grams <= 500:
        raise DigestError("alcohol_grams_range", "alcohol_grams out of range")

    range_pct = raw.get("range_pct", 15.0)
    range_pct = _num(range_pct, "range_pct_type")
    if not 0 <= range_pct <= MAX_RANGE_PCT:
        raise DigestError("range_pct_range", "range_pct out of range")

    portion_note = raw.get("portion_note", "")
    if portion_note is None:
        portion_note = ""
    if not isinstance(portion_note, str):
        raise DigestError("portion_note_type", "portion_note must be a string")

    digest = Digest(
        dish=dish,
        total_grams=total_grams,
        confidence=confidence,
        items=tuple(items),
        alcohol_grams=alcohol_grams,
        range_pct=range_pct,
        portion_note=portion_note.strip()[:200],
        raw=raw,
    )
    # модель может не оценить общий вес: берём сумму компонентов,
    # иначе это "не еда" (отдельная ошибка, не общий сбой)
    if digest.total_grams < MIN_TOTAL_G:
        total = items_sum_grams(digest)
        if total >= MIN_TOTAL_G:
            digest = Digest(dish=digest.dish, total_grams=total,
                            confidence=digest.confidence,
                            items=digest.items,
                            alcohol_grams=digest.alcohol_grams,
                            range_pct=digest.range_pct,
                            portion_note=digest.portion_note,
                            raw=digest.raw)
        else:
            raise DigestError("not_food", "model could not estimate portion")
    return digest


def items_sum_grams(digest: Digest) -> float:
    return sum(item.grams for item in digest.items)


def is_low_confidence(digest: Digest, threshold: float = 0.5) -> bool:
    return digest.confidence < threshold
