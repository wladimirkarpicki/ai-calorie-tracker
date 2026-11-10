"""Тесты метрик абсолютной точности (benchmark/accuracy.py).

Сальваж раунда 00:00 прибыл без тестов; здесь закрываем этот долг:
чистые функции покрыты без обращения к API и без датасета. Импорт
benchmark-модуля из backend-тестов: добавляем корень репозитория в
sys.path (benchmark живёт вне backend, как и остальные пробы).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.accuracy import (
    aggregate,
    fixture_record,
    invalid_record,
    load_manifest,
    predict_from_digest,
)

from calsnap.core.digest import Digest, DigestItem


def _digest(*items: DigestItem, total_grams: float = 300.0,
            alcohol_grams: float = 0.0) -> Digest:
    return Digest(dish="тест", total_grams=total_grams, confidence=0.8,
                  items=items, alcohol_grams=alcohol_grams)


def test_items_kcal_method_sums_component_kcal():
    digest = _digest(
        DigestItem(name="рис", grams=200.0, confidence=0.9, kcal=260.0),
        DigestItem(name="курица", grams=100.0, confidence=0.9, kcal=165.0))
    prediction = predict_from_digest(digest)
    assert prediction.method == "items_kcal"
    assert prediction.kcal == 425.0
    assert prediction.grams == 300.0


def test_macros_method_uses_kcal_per_gram():
    digest = _digest(
        DigestItem(name="творог", grams=150.0, confidence=0.9,
                   protein_g=16.0, fat_g=5.0, carbs_g=3.0))
    prediction = predict_from_digest(digest)
    assert prediction.method == "items_macros"
    assert prediction.macro_coverage == 1
    # 16*4 + 5*9 + 3*4 = 64 + 45 + 12 = 121
    assert prediction.kcal == 121.0
    assert prediction.protein_g == 16.0


def test_density_fallback_when_model_gave_nothing():
    digest = _digest(DigestItem(name="смесь", grams=400.0, confidence=0.5),
                     total_grams=400.0)
    prediction = predict_from_digest(digest)
    assert prediction.method == "density_fallback"
    assert prediction.macro_coverage == 0
    assert prediction.kcal == 800.0          # 400 г * 2.0 kcal/g


def test_alcohol_added_to_kcal():
    digest = _digest(
        DigestItem(name="салат", grams=200.0, confidence=0.9, kcal=100.0),
        alcohol_grams=10.0)
    prediction = predict_from_digest(digest)
    assert prediction.method == "items_kcal"
    # 100 + 10 г * 7 kcal/g
    assert prediction.kcal == 170.0


def test_mixed_method_when_items_differ():
    digest = _digest(
        DigestItem(name="a", grams=100.0, confidence=0.9, kcal=100.0),
        DigestItem(name="b", grams=100.0, confidence=0.9,
                   protein_g=10.0, fat_g=0.0, carbs_g=0.0))
    prediction = predict_from_digest(digest)
    assert prediction.method == "mixed"


def test_fixture_record_errors_and_macro_gate():
    truth = {"file": "d1.jpg", "dish": "плов", "kcal": 500.0, "grams": 350.0,
             "protein_g": 20.0, "fat_g": 15.0, "carbs_g": 60.0}
    record = fixture_record(truth, predict_from_digest(
        _digest(DigestItem(name="плов", grams=320.0, confidence=0.9,
                           kcal=450.0, protein_g=18.0, fat_g=12.0,
                           carbs_g=55.0), total_grams=320.0)), 1.23)
    assert record["valid"] is True
    assert record["err_kcal"] == -50.0
    assert record["abs_err_kcal"] == 50.0
    assert record["pct_err_kcal"] == 10.0
    assert record["err_grams"] == -30.0
    # макро-ошибки считаются только при покрытии
    assert record["err_protein_g"] == -2.0
    assert record["latency"] == 1.23


def test_invalid_record_marks_failure():
    record = invalid_record({"file": "x.jpg", "dish": "?", "kcal": 300.0},
                            "no json")
    assert record["valid"] is False
    assert record["kcal_pred"] is None
    assert record["fail_reason"] == "no json"


def test_aggregate_metrics_and_baseline():
    predictions = [
        ({"file": "a", "kcal": 400.0, "grams": 300.0}, 380.0, 1.0),
        ({"file": "b", "kcal": 600.0, "grams": 500.0}, 700.0, 2.0),
        ({"file": "c", "kcal": 800.0, "grams": 700.0}, 600.0, 3.0),
    ]
    records = []
    for truth, kcal, latency in predictions:
        digest = _digest(DigestItem(name="d", grams=truth["grams"],
                                    confidence=0.9, kcal=kcal))
        records.append(fixture_record(truth, predict_from_digest(digest),
                                      latency))
    records.append(invalid_record({"file": "d", "kcal": 100.0}, "fail"))
    metrics = aggregate(records)
    assert metrics["fixtures"] == 4
    assert metrics["valid"] == 3
    assert metrics["valid_rate"] == 0.75
    assert metrics["kcal_mae"] == 106.7        # (20+100+200)/3
    assert metrics["kcal_bias"] == -40.0       # (-20+100-200)/3
    assert metrics["latency_p50"] == 2.0
    assert metrics["latency_p95"] == 3.0
    # база «всегда медиана 600»: MAE (200+0+200)/3 = 133.3 < 126.7? нет:
    # 126.7 < 133.3 - модель чуть лучше базы, improvement > 0
    assert metrics["baseline_median_kcal_mae"] == 133.3
    assert metrics["improvement_vs_baseline"] > 0


def test_load_manifest_roundtrip(tmp_path):
    path = tmp_path / "manifest.jsonl"
    path.write_text('{"file": "a.jpg", "kcal": 100}\n\n'
                    '{"file": "b.jpg", "kcal": 200}\n', encoding="utf-8")
    entries = load_manifest(path)
    assert [e["file"] for e in entries] == ["a.jpg", "b.jpg"]


def test_aggregate_empty_is_safe():
    metrics = aggregate([])
    assert metrics["fixtures"] == 0
    assert metrics["valid_rate"] == 0.0
    assert metrics["kcal_mae"] is None
    assert metrics["improvement_vs_baseline"] is None
