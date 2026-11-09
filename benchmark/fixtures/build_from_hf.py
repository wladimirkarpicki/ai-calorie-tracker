"""Сборка бенчмарк-фикстур из открытого датасета (BLK-6).

Источник: `shalev396/calorie-lens-data` (зеркало Nutrition5k, Thames et
al., CVPR 2021, лицензия CC BY 4.0). Это фото блюд из столовых Google,
снятые сверху, с весом КАЖДОГО ингредиента: идеальный эталон для
метрики абсолютной точности (docs/19, задача "боевой бенчмарк").

Доступ без ключей: публичный HF datasets-server (rows API). Фиксируем
12 блюд, покрывающих диапазон калорийности, чтобы метрика не сводилась
к одному типу тарелки.

Запуск:
    python benchmark/fixtures/build_from_hf.py --count 12 --out benchmark/fixtures
"""

from __future__ import annotations

import argparse
import io
import json
import time
import urllib.request
from pathlib import Path

HF_ROWS = "https://datasets-server.huggingface.co/rows"
DATASET = "shalev396/calorie-lens-data"
MAX_SIDE = 1280
JPEG_QUALITY = 85

# Отбор блюд: мультикомпонентные, среднего размера, без экстремумов
# (два ингредиента и перекус 88 г в модели дают заниженную ошибку).
DISH_FILTER = {
    "min_items": 3,
    "max_items": 8,
    "min_mass": 120.0,
    "max_mass": 700.0,
    "min_kcal": 250.0,
    "max_kcal": 950.0,
}


def _get(url: str, timeout: float = 60.0, attempts: int = 4) -> bytes:
    """HTTP GET с ретраями: datasets-server иногда отвечает 502/503."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "calsnap-benchmark/1.0"})
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # сетевой сбой или 5xx: пробуем снова
            last = exc
            if attempt + 1 < attempts:
                time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"GET failed after {attempts} attempts: {url}") from last


def hf_rows(config: str, split: str, offset: int, length: int = 100) -> list[dict]:
    url = (f"{HF_ROWS}?dataset={DATASET.replace('/', '%2F')}"
           f"&config={config}&split={split}&offset={offset}&length={length}")
    payload = json.loads(_get(url))
    return [row["row"] for row in payload.get("rows", [])]


def load_dish_candidates(max_pages: int = 40) -> list[dict]:
    """Все блюда dishes/train и dishes/test с eatable-фильтром."""
    picked: list[dict] = []
    for split in ("train", "test"):
        for page in range(max_pages):
            rows = hf_rows("dishes", split, page * 100)
            if not rows:
                break
            for row in rows:
                if not row.get("has_overhead"):
                    continue
                if not (DISH_FILTER["min_items"] <= row["n_items"]
                        <= DISH_FILTER["max_items"]):
                    continue
                if not (DISH_FILTER["min_mass"] <= row["mass"]
                        <= DISH_FILTER["max_mass"]):
                    continue
                if not (DISH_FILTER["min_kcal"] <= row["kcal"]
                        <= DISH_FILTER["max_kcal"]):
                    continue
                picked.append(row)
            if len(rows) < 100:
                break
    return picked


def select_dishes(candidates: list[dict], count: int) -> list[dict]:
    """Равномерная выборка по калорийности: от лёгких до плотных блюд."""
    ordered = sorted(candidates, key=lambda r: r["kcal"])
    if len(ordered) <= count:
        return ordered
    step = (len(ordered) - 1) / (count - 1)
    chosen: list[dict] = []
    seen: set[str] = set()
    for index in range(count):
        row = ordered[round(index * step)]
        if row["dish_id"] in seen:
            continue
        seen.add(row["dish_id"])
        chosen.append(row)
    # если близнецы выпали, добираем следующими по калорийности
    index = 0
    while len(chosen) < count and index < len(ordered):
        row = ordered[index]
        if row["dish_id"] not in seen:
            seen.add(row["dish_id"])
            chosen.append(row)
        index += 1
    return sorted(chosen, key=lambda r: r["kcal"])


def find_overhead_images(dish_ids: set[str], max_pages: int = 90) -> dict[str, str]:
    """dish_id -> URL картинки (срок подписанной ссылки около часа)."""
    found: dict[str, str] = {}
    for split in ("train", "validation", "test"):
        for page in range(max_pages):
            rows = hf_rows("overhead", split, page * 100)
            if not rows:
                break
            for row in rows:
                if row["dish_id"] in dish_ids:
                    found[row["dish_id"]] = row["image"]["src"]
            if len(rows) < 100 or len(found) == len(dish_ids):
                break
        if len(found) == len(dish_ids):
            break
    return found


def load_ingredient_names(dish_ids: set[str], max_pages: int = 60) -> dict[str, list[str]]:
    """dish_id -> топ ингредиентов по весу (для читаемого имени блюда)."""
    names: dict[str, list[tuple[float, str]]] = {}
    for split in ("train", "test"):
        for page in range(max_pages):
            rows = hf_rows("items", split, page * 100)
            if not rows:
                break
            for row in rows:
                if row["dish_id"] not in dish_ids:
                    continue
                names.setdefault(row["dish_id"], []).append(
                    (row["grams"], row["name"]))
            if len(rows) < 100:
                break
    return {dish: [name for _, name in sorted(values, reverse=True)]
            for dish, values in names.items()}


def fetch_resized(url: str) -> bytes:
    """Картинка -> JPEG, длинная сторона не больше MAX_SIDE."""
    from PIL import Image

    raw = _get(url, timeout=120.0)
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    longest = max(image.size)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
        image = image.resize(
            (round(image.size[0] * scale), round(image.size[1] * scale)),
            Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()


def dish_label(dish_id: str, ingredients: list[str]) -> str:
    top = [name for name in ingredients[:3]] or ["dish"]
    label = ", ".join(top)
    return label[:80]


def dataset_license() -> str:
    try:
        card = json.loads(_get(
            "https://huggingface.co/api/datasets/" + DATASET.replace("/", "%2F")))
        return card.get("cardData", {}).get("license", "unknown")
    except Exception:
        return "CC BY 4.0 (Nutrition5k)"


def write_manifest(entries: list[dict], path: Path) -> None:
    lines = [json.dumps(entry, ensure_ascii=False) for entry in entries]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--out", type=str, default="benchmark/fixtures")
    parser.add_argument("--overwrite", action="store_true",
                        help="перезаписать существующие jpg")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()

    print("1/4 загрузка блюд из dataset...")
    candidates = load_dish_candidates()
    print(f"    кандидатов после фильтра: {len(candidates)}")
    dishes = select_dishes(candidates, args.count)
    print(f"    отобрано: {len(dishes)}")

    print("2/4 поиск overhead-фото...")
    images = find_overhead_images({row["dish_id"] for row in dishes})
    missing = [row["dish_id"] for row in dishes if row["dish_id"] not in images]
    if missing:
        print(f"    WARN без фото: {missing}")

    print("3/4 ингредиенты и скачивание...")
    ingredients = load_ingredient_names(
        {row["dish_id"] for row in dishes if row["dish_id"] in images})
    entries: list[dict] = []
    for row in dishes:
        dish_id = row["dish_id"]
        url = images.get(dish_id)
        if not url:
            continue
        file_name = f"n5k_{dish_id}.jpg"
        dest = out_dir / file_name
        if args.overwrite or not dest.exists():
            dest.write_bytes(fetch_resized(url))
            print(f"    {file_name}: {row['kcal']:.0f} kcal, "
                  f"{row['mass']:.0f} g, {row['n_items']} items")
        entries.append({
            "file": file_name,
            "dish_id": dish_id,
            "dish": dish_label(dish_id, ingredients.get(dish_id, [])),
            "grams": round(row["mass"], 1),
            "kcal": round(row["kcal"], 1),
            "protein_g": round(row["protein"], 1),
            "fat_g": round(row["fat"], 1),
            "carbs_g": round(row["carb"], 1),
            "n_items": row["n_items"],
            "reference": ("Nutrition5k (CC BY 4.0), вес по ингредиентам, "
                          "kcal/macros по таблицам USDA"),
            "source": f"huggingface:{DATASET}",
        })

    write_manifest(entries, out_dir / "manifest.jsonl")
    print(f"4/4 манифест: {len(entries)} блюд -> {out_dir / 'manifest.jsonl'}")
    print(f"готово за {time.time() - started:.0f} с")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
