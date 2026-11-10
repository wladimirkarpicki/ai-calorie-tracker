"""Сборка бенчмарк-фикстур из открытого датасета (BLK-6).

Источник: `shalev396/calorie-lens-data` (зеркало Nutrition5k, Thames et
al., CVPR 2021, лицензия CC BY 4.0). Это фото блюд из столовых Google,
снятые сверху, с весом КАЖДОГО ингредиента: идеальный эталон для
метрики абсолютной точности (docs/19, задача "боевой бенчмарк").

Доступ без ключей: публичный HF datasets-server (rows/filter API).
Фиксируем 12 блюд, покрывающих диапазон калорийности, чтобы метрика не
сводилась к одному типу тарелки.

Стратегия запросов (выверена пробниками 10.11.2026 на живом API):

- блюда: `filter` с числовым `where` по DISH_FILTER - 443 кандидата в
  5 страниц вместо обхода всех 47 страниц раздела dishes; зеркало
  держит блюда в одном split "train" (поля row.split внутри), старого
  ("train", "test") пейджинга нет;
- картинки: `rows` по overhead/{train,validation,test} с ранним
  выходом по первому совпадению 12 dish_id из отобранного пула
  (строковые `where` и `search` на этом API отдают 500/422/timeout -
  проверено, поэтому пейджинг);
- ингредиенты: имена по доступным публичным методам не извлекаются
  (filter/search по строковой колонке dish_id падают), метрикам они не
  нужны - метка блюда = dish_id (трассируемо по манифесту).

Запуск:
    python benchmark/fixtures/build_from_hf.py --count 12 --out benchmark/fixtures
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HF_BASE = "https://datasets-server.huggingface.co"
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
WHERE_DISHES = (
    '"has_overhead"=true'
    ' AND "n_items">={min_items} AND "n_items"<={max_items}'
    ' AND "mass">={min_mass} AND "mass"<={max_mass}'
    ' AND "kcal">={min_kcal} AND "kcal"<={max_kcal}'
).format(**DISH_FILTER)

RETRY_ATTEMPTS = 6
RETRY_BACKOFF = (5.0, 15.0, 30.0, 60.0)
RETRY_STATUS = {429, 500, 502, 503, 504}
# Глубокие страницы /rows отвечают 5-11 c (offset 2000+), обычный
# таймаут 60 c их теряет. Страницы: бюджет ожидания одного URL - после
# его исчерпания страница объявляется сдавшейся (её обходит вызывающий
# код), а не роняет весь сбор.
ROWS_TIMEOUT = 90.0
ROWS_MAX_WAIT = 110.0


def _sleep(seconds: float) -> None:
    if seconds > 0:
        time.sleep(seconds)


def _retry_after_seconds(headers, default: float) -> float:
    raw = (headers or {}).get("Retry-After")
    if not raw:
        return default
    raw = str(raw).strip()
    if raw.isdigit():
        return float(max(int(raw), 1))
    return default


class Fetcher:
    """HTTP GET с ретраями по 429/5xx, пейсингом и дисковым кешем."""

    def __init__(self, cache_dir: Path, pace_seconds: float = 1.5) -> None:
        self.cache_dir = cache_dir
        self.pace_seconds = pace_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last_call = 0.0

    def _cached(self, url: str) -> dict | None:
        key = hashlib.sha1(url.encode("utf-8")).hexdigest()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        return None

    def _store(self, url: str, payload: dict) -> None:
        key = hashlib.sha1(url.encode("utf-8")).hexdigest()
        path = self.cache_dir / f"{key}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False),
                        encoding="utf-8")

    def get(self, url: str, timeout: float = 60.0, cache: bool = True,
            max_wait: float | None = None) -> dict:
        """JSON GET: кеш -> сеть -> RuntimeError (поведение как _get).

        max_wait: бюджет ожидания одного URL в секундах. Исчерпан -
        RuntimeError, вызывающий код решает, сдаваться странице или
        всему сбору (глубокие страницы /rows иногда стоят на сервере).
        """
        if cache:
            hit = self._cached(url)
            if hit is not None:
                return hit
        last: Exception | None = None
        spent = 0.0
        for attempt in range(RETRY_ATTEMPTS):
            wait = self.pace_seconds - (time.monotonic() - self._last_call)
            if wait > 0:
                _sleep(wait)
            self._last_call = time.monotonic()
            request = urllib.request.Request(
                url, headers={"User-Agent": "calsnap-benchmark/1.0"})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as resp:
                    payload = json.loads(resp.read())
                if cache:
                    self._store(url, payload)
                return payload
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in RETRY_STATUS:
                    raise
                wait = _retry_after_seconds(exc.headers,
                                            RETRY_BACKOFF[min(attempt,
                                                              len(RETRY_BACKOFF) - 1)])
                if max_wait is not None and spent + wait > max_wait:
                    raise RuntimeError(
                        f"wait budget {max_wait:.0f}s exhausted for {url}"
                    ) from exc
                print(f"    retry {attempt + 1}/{RETRY_ATTEMPTS} "
                      f"HTTP {exc.code} через {wait:.0f} с: {url[:90]}",
                      flush=True)
                _sleep(wait)
                spent += wait
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = exc
                wait = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                if max_wait is not None and spent + wait > max_wait:
                    raise RuntimeError(
                        f"wait budget {max_wait:.0f}s exhausted for {url}"
                    ) from exc
                print(f"    retry {attempt + 1}/{RETRY_ATTEMPTS} "
                      f"{type(exc).__name__} через {wait:.0f} с: {url[:90]}",
                      flush=True)
                _sleep(wait)
                spent += wait
        raise RuntimeError(f"GET failed after {RETRY_ATTEMPTS} attempts: "
                           f"{url}") from last

    def get_bytes(self, url: str, timeout: float = 120.0,
                  max_wait: float | None = None) -> bytes:
        """Бинарный GET (подписанные ссылки на картинки: кеш не годен)."""
        last: Exception | None = None
        spent = 0.0
        for attempt in range(RETRY_ATTEMPTS):
            wait = self.pace_seconds - (time.monotonic() - self._last_call)
            if wait > 0:
                _sleep(wait)
            self._last_call = time.monotonic()
            request = urllib.request.Request(
                url, headers={"User-Agent": "calsnap-benchmark/1.0"})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in RETRY_STATUS:
                    raise
                wait = _retry_after_seconds(exc.headers,
                                            RETRY_BACKOFF[min(attempt,
                                                              len(RETRY_BACKOFF) - 1)])
                if max_wait is not None and spent + wait > max_wait:
                    raise RuntimeError(
                        f"wait budget {max_wait:.0f}s exhausted for {url}"
                    ) from exc
                print(f"    retry {attempt + 1}/{RETRY_ATTEMPTS} "
                      f"HTTP {exc.code} через {wait:.0f} с", flush=True)
                _sleep(wait)
                spent += wait
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = exc
                wait = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                if max_wait is not None and spent + wait > max_wait:
                    raise RuntimeError(
                        f"wait budget {max_wait:.0f}s exhausted for {url}"
                    ) from exc
                print(f"    retry {attempt + 1}/{RETRY_ATTEMPTS} "
                      f"{type(exc).__name__} через {wait:.0f} с", flush=True)
                _sleep(wait)
                spent += wait
        raise RuntimeError(f"GET bytes failed after {RETRY_ATTEMPTS} "
                           f"attempts: {url}") from last


def _rows_url(config: str, split: str, offset: int, length: int = 100) -> str:
    return (f"{HF_BASE}/rows?dataset={urllib.parse.quote(DATASET)}"
            f"&config={config}&split={split}&offset={offset}"
            f"&length={length}")


def _filter_url(config: str, split: str, where: str, offset: int,
                length: int = 100) -> str:
    return (f"{HF_BASE}/filter?dataset={urllib.parse.quote(DATASET)}"
            f"&config={config}&split={split}"
            f"&where={urllib.parse.quote(where)}"
            f"&offset={offset}&length={length}")


def hf_rows(fetcher: Fetcher, config: str, split: str, offset: int,
            length: int = 100) -> list[dict]:
    payload = fetcher.get(_rows_url(config, split, offset, length),
                          timeout=ROWS_TIMEOUT, max_wait=ROWS_MAX_WAIT)
    return [row["row"] for row in payload.get("rows", [])]


def hf_filter(fetcher: Fetcher, config: str, split: str, where: str,
              offset: int, length: int = 100) -> dict:
    return fetcher.get(_filter_url(config, split, where, offset, length))


def load_dish_candidates(fetcher: Fetcher) -> list[dict]:
    """Все блюда раздела dishes/train под eatable-фильтром (filter API)."""
    picked: list[dict] = []
    offset = 0
    total: int | None = None
    while True:
        payload = hf_filter(fetcher, "dishes", "train", WHERE_DISHES, offset)
        rows = [row["row"] for row in payload.get("rows", [])]
        picked.extend(rows)
        if total is None:
            total = payload.get("num_rows_total")
        offset += 100
        if not rows or (total is not None and offset >= total):
            break
        if offset > 5000:            # предохранитель обхода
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


def find_overhead_images(fetcher: Fetcher, dish_ids: set[str],
                         max_pages: int = 60) -> tuple[dict[str, str],
                                                       list[int]]:
    """dish_id -> URL картинки + список страниц, сдавшихся после ретраев.

    Пейджинг по overhead-сплитам с ранним выходом: ищем только
    отобранные dish_id, остальные строки отбрасываем. Сдавшаяся
    страница обходится с WARN: набор из 12 блюд избыточен, важно
    только найти все dish_id; недостающие блюда печатает main.
    """
    found: dict[str, str] = {}
    skipped: list[int] = []
    for split in ("train", "validation", "test"):
        for page in range(max_pages):
            try:
                rows = hf_rows(fetcher, "overhead", split, page * 100)
            except RuntimeError:
                print(f"    WARN страница {split} offset "
                      f"{page * 100} пропущена после "
                      f"{RETRY_ATTEMPTS} попыток", flush=True)
                skipped.append(page * 100)
                continue
            if not rows:
                break
            for row in rows:
                if row["dish_id"] in dish_ids and row["dish_id"] not in found:
                    found[row["dish_id"]] = row["image"]["src"]
                    print(f"    найдено фото {len(found)}/{len(dish_ids)}: "
                          f"{row['dish_id']}", flush=True)
            if len(rows) < 100 or len(found) == len(dish_ids):
                break
        if len(found) == len(dish_ids):
            break
    return found, skipped


def fetch_resized(fetcher: Fetcher, url: str) -> bytes:
    """Картинка -> JPEG, длинная сторона не больше MAX_SIDE."""
    from PIL import Image

    raw = fetcher.get_bytes(url, timeout=120.0)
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


def dataset_license(fetcher: Fetcher) -> str:
    try:
        card = fetcher.get(
            "https://huggingface.co/api/datasets/"
            + urllib.parse.quote(DATASET), cache=True)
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
    parser.add_argument("--cache-dir", type=str, default="var/hf_cache")
    parser.add_argument("--pace", type=float, default=1.5,
                        help="пауза между запросами, с (рейт-лимит API)")
    parser.add_argument("--overwrite", action="store_true",
                        help="перезаписать существующие jpg")
    parser.add_argument("--license-check", action="store_true",
                        help="обратиться к карточке датасета за лицензией")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    fetcher = Fetcher(Path(args.cache_dir), args.pace)
    started = time.time()

    print("1/4 загрузка блюд из dataset (filter)...")
    candidates = load_dish_candidates(fetcher)
    print(f"    кандидатов после фильтра: {len(candidates)}")
    dishes = select_dishes(candidates, args.count)
    print(f"    отобрано: {len(dishes)}")

    print("2/4 поиск overhead-фото...")
    images, skipped_pages = find_overhead_images(
        fetcher, {row["dish_id"] for row in dishes})
    if skipped_pages:
        print(f"    WARN пропущено страниц API: {len(skipped_pages)}")
    missing = [row["dish_id"] for row in dishes if row["dish_id"] not in images]
    if missing:
        print(f"    WARN без фото: {missing}")

    print("3/4 скачивание...")
    entries: list[dict] = []
    for row in dishes:
        dish_id = row["dish_id"]
        url = images.get(dish_id)
        if not url:
            continue
        file_name = f"n5k_{dish_id}.jpg"
        dest = out_dir / file_name
        if args.overwrite or not dest.exists():
            dest.write_bytes(fetch_resized(fetcher, url))
            print(f"    {file_name}: {row['kcal']:.0f} kcal, "
                  f"{row['mass']:.0f} g, {row['n_items']} items")
        entries.append({
            "file": file_name,
            "dish_id": dish_id,
            "dish": dish_id,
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

    license_tag = "CC BY 4.0 (Nutrition5k)"
    if args.license_check:
        license_tag = dataset_license(fetcher)
    for entry in entries:
        entry["license"] = license_tag

    write_manifest(entries, out_dir / "manifest.jsonl")
    print(f"4/4 манифест: {len(entries)} блюд -> {out_dir / 'manifest.jsonl'}")
    if missing:
        print(f"ВНИМАНИЕ: {len(missing)} из {len(dishes)} блюд без фото, "
              f"набор неполный (догони повторным запуском)")
        return 1
    print(f"готово за {time.time() - started:.0f} с")
    return 0


if __name__ == "__main__":
    sys.exit(main())
