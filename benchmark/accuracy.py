"""Метрики абсолютной точности vision по фикстурам с эталоном (BLK-6).

Чистые функции: на вход эталон (manifest.jsonl) и дигест модели, на
выход запись с ошибками и агрегаты. Живого прогона здесь нет (он в
accuracy_report.py), поэтому метрики покрываются юнит-тестами без
обращения к API.

Эталон: фикстуры Nutrition5k, где вес каждого ингредиента взвешен на
кухонных весах, поэтому мы можем мерить не "валидный JSON", а
абсолютную ошибку kcal, граммов и БЖУ.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from pathlib import Path

from calsnap.core.digest import Digest
from calsnap.core.nutrition import KCAL_PER_G

# Модель не дала ни kcal, ни БЖУ по компонентам: оценка по средней
# плотности блюд эталона (2.0 kcal/g). Метод честно помечается в записи.
DENSITY_FALLBACK = 2.0


@dataclass(frozen=True)
class Prediction:
    kcal: float
    grams: float
    protein_g: float
    fat_g: float
    carbs_g: float
    method: str
    macro_coverage: int


def predict_from_digest(digest: Digest) -> Prediction:
    """kcal и БЖУ порции из дигеста: сумма по компонентам.

    Приоритет у kcal компонента (модель считает его сама), дальше БЖУ
    компонента по коэффициентам docs/06, и только если нет и того -
    грубая оценка по весу с помеченным методом.
    """
    kcal_items = 0.0
    kcal_from_macros = False
    kcal_direct = False
    protein = fat = carbs = 0.0
    coverage = 0
    for item in digest.items:
        if item.kcal is not None:
            kcal_items += item.kcal
            kcal_direct = True
        has_macros = any(value is not None for value in
                         (item.protein_g, item.fat_g, item.carbs_g))
        if has_macros:
            coverage += 1
            item_protein = item.protein_g or 0.0
            item_fat = item.fat_g or 0.0
            item_carbs = item.carbs_g or 0.0
            protein += item_protein
            fat += item_fat
            carbs += item_carbs
            if item.kcal is None:
                kcal_items += (item_protein * KCAL_PER_G["protein"]
                               + item_fat * KCAL_PER_G["fat"]
                               + item_carbs * KCAL_PER_G["carbs"])
                kcal_from_macros = True
    if digest.alcohol_grams:
        kcal_items += digest.alcohol_grams * KCAL_PER_G["alcohol"]
    if kcal_direct and kcal_from_macros:
        method = "mixed"
    elif kcal_direct:
        method = "items_kcal"
    elif kcal_from_macros:
        method = "items_macros"
    else:
        method = "density_fallback"
        kcal_items = digest.total_grams * DENSITY_FALLBACK
    return Prediction(
        kcal=round(kcal_items, 1),
        grams=round(digest.total_grams, 1),
        protein_g=round(protein, 1),
        fat_g=round(fat, 1),
        carbs_g=round(carbs, 1),
        method=method,
        macro_coverage=coverage,
    )


def fixture_record(truth: dict, prediction: Prediction,
                   latency: float) -> dict:
    """Запись по одному блюду: эталон, прогноз, ошибки."""
    kcal_true = float(truth["kcal"])
    grams_true = float(truth["grams"])
    record = {
        "file": truth["file"],
        "dish": truth.get("dish", ""),
        "valid": True,
        "kcal_true": kcal_true,
        "kcal_pred": prediction.kcal,
        "grams_true": grams_true,
        "grams_pred": prediction.grams,
        "err_kcal": round(prediction.kcal - kcal_true, 1),
        "abs_err_kcal": round(abs(prediction.kcal - kcal_true), 1),
        "pct_err_kcal": round(abs(prediction.kcal - kcal_true)
                              / kcal_true * 100.0, 1) if kcal_true else None,
        "err_grams": round(prediction.grams - grams_true, 1),
        "method": prediction.method,
        "macro_coverage": prediction.macro_coverage,
        "latency": round(latency, 2),
        "fail_reason": None,
    }
    if prediction.macro_coverage:
        record["err_protein_g"] = round(
            prediction.protein_g - float(truth.get("protein_g", 0.0)), 1)
        record["err_fat_g"] = round(
            prediction.fat_g - float(truth.get("fat_g", 0.0)), 1)
        record["err_carbs_g"] = round(
            prediction.carbs_g - float(truth.get("carbs_g", 0.0)), 1)
    return record


def invalid_record(truth: dict, reason: str) -> dict:
    """Невалидный ответ модели: ошибка важнее любых цифр."""
    return {
        "file": truth["file"],
        "dish": truth.get("dish", ""),
        "valid": False,
        "kcal_true": float(truth["kcal"]),
        "kcal_pred": None,
        "method": None,
        "macro_coverage": 0,
        "latency": None,
        "fail_reason": reason[:160],
    }


def _percentile(values: list[float], share: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))
    return ordered[index]


def aggregate(records: list[dict]) -> dict:
    """Метрики набора + бейзлайн "всегда медианная калорийность"."""
    total = len(records)
    valid = [r for r in records if r["valid"]]
    latencies = [r["latency"] for r in valid if r["latency"] is not None]
    true_kcal = [r["kcal_true"] for r in valid]
    abs_err = [r["abs_err_kcal"] for r in valid]
    pct_err = [r["pct_err_kcal"] for r in valid if r["pct_err_kcal"] is not None]
    grams_err = [abs(r["err_grams"]) for r in valid]
    signed = [r["err_kcal"] for r in valid]

    baseline_mae = 0.0
    improvement = None
    if abs_err and true_kcal:
        median_true = statistics.median(true_kcal)
        baseline_mae = statistics.mean(abs(v - median_true) for v in true_kcal)
        if baseline_mae:
            improvement = round(1.0 - statistics.mean(abs_err)
                                / baseline_mae, 3)

    macro_records = [r for r in valid if r.get("macro_coverage")]
    metrics = {
        "fixtures": total,
        "valid": len(valid),
        "valid_rate": round(len(valid) / total, 3) if total else 0.0,
        "latency_p50": round(statistics.median(latencies), 2) if latencies else None,
        "latency_p95": round(_percentile(latencies, 0.95), 2) if latencies else None,
        "latency_mean": round(statistics.mean(latencies), 2) if latencies else None,
        "kcal_mae": round(statistics.mean(abs_err), 1) if abs_err else None,
        "kcal_median_abs": round(statistics.median(abs_err), 1) if abs_err else None,
        "kcal_mape": round(statistics.mean(pct_err), 1) if pct_err else None,
        "kcal_bias": round(statistics.mean(signed), 1) if signed else None,
        "within_20pct": round(sum(1 for v in pct_err if v <= 20.0)
                              / len(pct_err), 3) if pct_err else None,
        "grams_mae": round(statistics.mean(grams_err), 1) if grams_err else None,
        "protein_mae": round(statistics.mean(
            [abs(r["err_protein_g"]) for r in macro_records]), 1)
        if macro_records else None,
        "fat_mae": round(statistics.mean(
            [abs(r["err_fat_g"]) for r in macro_records]), 1)
        if macro_records else None,
        "carbs_mae": round(statistics.mean(
            [abs(r["err_carbs_g"]) for r in macro_records]), 1)
        if macro_records else None,
        "macro_records": len(macro_records),
        "baseline_median_kcal_mae": round(baseline_mae, 1),
        "improvement_vs_baseline": improvement,
    }
    return metrics


def load_manifest(path: str | Path) -> list[dict]:
    """Читает manifest.jsonl фикстур (одна строка на блюдо)."""
    entries: list[dict] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries
