"""Живой прогон метрик абсолютной точности vision (accuracy.py).

Что меряем: расхождение ответа модели с эталоном Nutrition5k, где вес
каждого ингредиента взвешен на кухонных весах. Это не "валидный JSON"
(это quality_report), а абсолютная ошибка kcal, граммов и БЖУ.

Запуск:
    python benchmark/accuracy_report.py --lang ru

Фикстуры: benchmark/fixtures/manifest.jsonl (собирается
fixtures/build_from_hf.py). Ключ провайдера: GOOGLE_AI_STUDIO_KEY
(env или .env проекта, клиент читает сам).

Клиент провайдера передаётся параметром: тесты гоняют раннер с фейковым
http_post, без сети и ключей.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# benchmark живёт вне backend: при запуске из shell sys.path содержит
# каталог скрипта, но не корень репозитория и не backend/src
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend" / "src"))

from benchmark.accuracy import (  # noqa: E402
    aggregate,
    fixture_record,
    invalid_record,
    load_manifest,
    predict_from_digest,
)


def analyze_fixture(client, truth: dict, image_bytes: bytes,
                    system_prompt: str) -> dict:
    """Одно блюдо: ответ модели -> запись с абсолютными ошибками.

    Любой сбой (сеть, невалидный JSON, пустой ответ) идёт в
    invalid_record: ошибка важнее любых цифр.
    """
    started = time.perf_counter()
    try:
        result = client.analyze(image_bytes, system_prompt)
    except Exception as exc:  # GoogleVisionError/DigestError/сеть
        latency = time.perf_counter() - started
        reason = f"{type(exc).__name__}: {exc}"
        return invalid_record(truth, reason) | {"latency": round(latency, 2)}
    latency = time.perf_counter() - started
    prediction = predict_from_digest(result.digest)
    return fixture_record(truth, prediction, latency)


def run_report(entries: list[dict], client, system_prompt: str,
               fixtures_dir: Path) -> dict:
    """Прогон набора фикстур: записи по блюдам + агрегаты."""
    records: list[dict] = []
    for truth in entries:
        image_path = fixtures_dir / truth["file"]
        if not image_path.exists():
            records.append(invalid_record(truth, "image file missing"))
            continue
        records.append(
            analyze_fixture(client, truth, image_path.read_bytes(),
                            system_prompt))
    return {"records": records, "metrics": aggregate(records)}


def print_records(records: list[dict]) -> None:
    for record in records:
        name = record["file"]
        if not record["valid"]:
            print(f"FAIL {name}: {record.get('fail_reason')}")
            continue
        print(f"OK   {name}: true={record['kcal_true']:.0f} "
              f"pred={record['kcal_pred']:.0f} kcal "
              f"(err {record['abs_err_kcal']:.0f}, "
              f"{record['method']}) t={record['latency']}s")


def print_metrics(metrics: dict) -> None:
    print()
    print(f"fixtures: {metrics['fixtures']}, valid: {metrics['valid']} "
          f"({metrics['valid_rate']:.0%})")
    if metrics["kcal_mae"] is None:
        return
    print(f"kcal MAE: {metrics['kcal_mae']}, median: "
          f"{metrics['kcal_median_abs']}, MAPE: {metrics['kcal_mape']}%")
    print(f"within 20%: {metrics['within_20pct']:.0%}, bias: "
          f"{metrics['kcal_bias']}")
    print(f"grams MAE: {metrics['grams_mae']}, "
          f"protein/fat/carbs MAE: {metrics['protein_mae']}/"
          f"{metrics['fat_mae']}/{metrics['carbs_mae']} "
          f"(покрытие БЖУ: {metrics['macro_records']})")
    print(f"latency p50/p95: {metrics['latency_p50']}/"
          f"{metrics['latency_p95']} s")
    print(f"baseline (всегда медиана): {metrics['baseline_median_kcal_mae']} "
          f"kcal MAE, improvement: {metrics['improvement_vs_baseline']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", type=str, default="ru")
    parser.add_argument("--limit", type=int, default=0,
                        help="сколько фикстур (0 = все)")
    parser.add_argument("--fixtures", type=str,
                        default=str(ROOT / "benchmark" / "fixtures"))
    parser.add_argument("--out", type=str,
                        default=str(ROOT / "benchmark" / "results"))
    args = parser.parse_args()

    from calsnap.vision.google import GoogleVisionClient
    from calsnap.vision.prompt import load_system_prompt

    fixtures_dir = Path(args.fixtures)
    manifest_path = fixtures_dir / "manifest.jsonl"
    if not manifest_path.exists():
        print(f"манифест не найден: {manifest_path} "
              f"(собери: python benchmark/fixtures/build_from_hf.py)")
        return 2

    entries = load_manifest(manifest_path)
    if args.limit:
        entries = entries[: args.limit]
    if not entries:
        print("манифест пуст: фикстуры не собраны")
        return 2

    client = GoogleVisionClient()
    if not client.api_key:
        print("GOOGLE_AI_STUDIO_KEY is not configured "
              "(env или .env проекта)")
        return 2

    system_prompt = load_system_prompt(args.lang)
    print(f"provider: google/{client.model}, prompt: {args.lang}, "
          f"fixtures: {len(entries)}\n")

    report = run_report(entries, client, system_prompt, fixtures_dir)
    report["model"] = client.model
    report["provider"] = "google"
    report["prompt_lang"] = args.lang
    report["fixtures_source"] = str(manifest_path)

    print_records(report["records"])
    print_metrics(report["metrics"])

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"accuracy-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    print(f"saved: {path}")
    return 0 if report["metrics"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
