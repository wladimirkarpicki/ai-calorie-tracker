"""Тесты живого runner'а метрик точности (benchmark/accuracy_report.py).

Сеть и ключи не нужны: клиент провайдера подменяется фейковым
http_post, рандер дигеста - реальный parse_digest, метрики - реальный
accuracy. Импорт benchmark-модуля: корень репозитория в sys.path
(как в test_accuracy.py).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.accuracy_report import analyze_fixture, run_report  # noqa: E402

from calsnap.vision.google import GoogleVisionClient  # noqa: E402

TRUTH = {
    "file": "n5k_dish_test1.jpg", "dish": "рис с курицей",
    "dish_id": "dish_test1", "kcal": 500.0, "grams": 350.0,
    "protein_g": 25.0, "fat_g": 12.0, "carbs_g": 60.0, "n_items": 2,
}

DIGEST_BODY = {
    "dish": "рис с курицей", "total_grams": 320.0, "confidence": 0.9,
    "items": [
        {"name": "рис", "grams": 200.0, "confidence": 0.9, "kcal": 260.0},
        {"name": "курица", "grams": 120.0, "confidence": 0.9,
         "kcal": 198.0, "protein_g": 24.0, "fat_g": 6.0, "carbs_g": 0.0},
    ],
    "alcohol_grams": 0.0, "range_pct": 15.0,
}


def _google_response(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def _client(post) -> GoogleVisionClient:
    return GoogleVisionClient(api_key="test-key", http_post=post)


def test_analyze_fixture_computes_errors_from_real_digest():
    def post(url, payload, timeout):
        return _google_response(json.dumps(DIGEST_BODY))

    record = analyze_fixture(_client(post), TRUTH, b"image-bytes", "prompt")
    assert record["valid"] is True
    assert record["kcal_true"] == 500.0
    assert record["kcal_pred"] == 458.0          # 260 + 198
    assert record["abs_err_kcal"] == 42.0
    assert record["pct_err_kcal"] == 8.4
    assert record["grams_pred"] == 320.0
    assert record["err_grams"] == -30.0
    assert record["method"] == "items_kcal"
    assert record["macro_coverage"] == 1
    assert record["err_protein_g"] == -1.0       # 24 - 25
    assert record["latency"] >= 0.0
    assert record["fail_reason"] is None


def test_analyze_fixture_marks_api_failure():
    def post(url, payload, timeout):
        raise ConnectionError("tls blocked")

    record = analyze_fixture(_client(post), TRUTH, b"image", "prompt")
    assert record["valid"] is False
    assert record["kcal_pred"] is None
    assert "tls blocked" in record["fail_reason"]
    assert record["latency"] >= 0.0


def test_analyze_fixture_marks_response_without_json():
    def post(url, payload, timeout):
        return {"candidates": []}

    record = analyze_fixture(_client(post), TRUTH, b"image", "prompt")
    assert record["valid"] is False
    assert record["fail_reason"]


def test_run_report_skips_missing_image_and_aggregates(tmp_path):
    good = tmp_path / TRUTH["file"]
    good.write_bytes(b"jpg-bytes")

    def post(url, payload, timeout):
        return _google_response(json.dumps(DIGEST_BODY))

    entries = [dict(TRUTH),
               dict(TRUTH, file="n5k_missing.jpg", kcal=300.0)]
    report = run_report(entries, _client(post), "prompt", tmp_path)

    records = report["records"]
    assert len(records) == 2
    assert records[0]["valid"] is True
    assert records[1]["valid"] is False
    assert records[1]["fail_reason"] == "image file missing"
    metrics = report["metrics"]
    assert metrics["fixtures"] == 2
    assert metrics["valid"] == 1
    assert metrics["valid_rate"] == 0.5
    assert metrics["kcal_mae"] == 42.0


def test_run_report_aggregates_two_valid_fixtures(tmp_path):
    for entry in (TRUTH, {"file": "n5k_dish_test2.jpg", "kcal": 800.0,
                          "grams": 600.0, "dish": "плов",
                          "protein_g": 30.0, "fat_g": 20.0,
                          "carbs_g": 90.0}):
        (tmp_path / entry["file"]).write_bytes(b"jpg-bytes")

    def post(url, payload, timeout):
        return _google_response(json.dumps(DIGEST_BODY))

    entries = [dict(TRUTH), {"file": "n5k_dish_test2.jpg", "kcal": 800.0,
                             "grams": 600.0, "dish": "плов",
                             "protein_g": 30.0, "fat_g": 20.0,
                             "carbs_g": 90.0}]
    report = run_report(entries, _client(post), "prompt", tmp_path)
    metrics = report["metrics"]
    assert metrics["fixtures"] == 2
    assert metrics["valid"] == 2
    assert metrics["valid_rate"] == 1.0
    # ошибки: |-42| и |458-800|=342 -> MAE 192, bias (-42-342)/2=-192
    assert metrics["kcal_mae"] == 192.0
    assert metrics["kcal_bias"] == -192.0
    assert metrics["improvement_vs_baseline"] is not None


def test_runner_module_starts_as_script_from_root(tmp_path):
    """Регресс: рандер запущенный как скрипт должен сам находить корни.

    При запуске python benchmark/accuracy_report.py sys.path[0] -
    каталог скрипта, поэтому корень репозитория (пакет benchmark) и
    backend/src (пакет calsnap) надо добавить самим.
    """
    import subprocess

    out = tmp_path / "help.txt"
    with out.open("w", encoding="utf-8") as stdout:
        proc = subprocess.run(
            [sys.executable,
             str(REPO_ROOT / "benchmark" / "accuracy_report.py"), "--help"],
            stdout=stdout, stderr=stdout, timeout=120,
            cwd=str(REPO_ROOT))
    assert proc.returncode == 0, out.read_text(
        encoding="utf-8", errors="replace")[-400:]
    # вывод argparse на консоли Windows может быть в cp1251: ищем байты
    assert b"--lang" in out.read_bytes()
