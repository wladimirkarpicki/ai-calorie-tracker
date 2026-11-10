"""Тесты сборщика фикстур (benchmark/fixtures/build_from_hf.py).

Сеть не нужна: urlopen и сетевые хелперы подменяются моками,
кеш пишется в tmp_path, чистая логика проверяется напрямую.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path
from urllib import request as urlrequest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest  # noqa: E402
from benchmark.fixtures import build_from_hf  # noqa: E402
from benchmark.fixtures.build_from_hf import (  # noqa: E402
    DISH_FILTER,
    Fetcher,
    _filter_url,
    _rows_url,
    fetch_resized,
    find_overhead_images,
    load_dish_candidates,
    select_dishes,
)


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeUrlopen:
    """Подмена urlopen: отдаёт ответы/исключения из списка."""

    def __init__(self, responses: list) -> None:
        self.responses = list(responses)
        self.calls: list[str] = []

    def __call__(self, request, timeout=None):
        self.calls.append(request.full_url)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResponse(item)


@pytest.fixture
def no_sleep(monkeypatch):
    monkeypatch.setattr(build_from_hf, "_sleep", lambda seconds: None)


def _dish(dish_id: str, kcal: float, mass: float = 300.0,
          n_items: int = 5) -> dict:
    return {"dish_id": dish_id, "kcal": kcal, "mass": mass,
            "protein": 10.0, "fat": 5.0, "carb": 30.0,
            "n_items": n_items, "has_overhead": True}


def test_select_dishes_spreads_kcal_without_duplicates():
    candidates = [_dish(f"d{i}", 300.0 + i * 10.0) for i in range(30)]
    dishes = select_dishes(candidates, 6)
    assert len(dishes) == 6
    assert len({d["dish_id"] for d in dishes}) == 6
    kcals = [d["kcal"] for d in dishes]
    assert kcals == sorted(kcals)
    # равномерный охват диапазона: крайние точки включены
    assert dishes[0]["kcal"] == 300.0
    assert dishes[-1]["kcal"] == 300.0 + 29 * 10.0


def test_select_dishes_dedupes_twins_by_nearest_kcal():
    candidates = [_dish("same", 500.0) for _ in range(5)]
    dishes = select_dishes(candidates, 3)
    assert len(dishes) == 1
    assert dishes[0]["dish_id"] == "same"


def test_select_dishes_returns_all_when_fewer_than_count():
    dishes = select_dishes([_dish("only", 400.0)], 12)
    assert [d["dish_id"] for d in dishes] == ["only"]


def test_where_and_urls_match_dataset_api_contract():
    url = _filter_url("dishes", "train", '"kcal">=250', 100)
    assert "config=dishes" in url
    assert "split=train" in url
    assert "offset=100" in url
    assert "%22kcal%22%3E%3D250" in url
    assert _rows_url("overhead", "validation", 200).startswith(
        "https://datasets-server.huggingface.co/rows?dataset=")


def test_fetcher_caches_json_and_uses_cache_before_network(tmp_path,
                                                            monkeypatch):
    fake = FakeUrlopen([{"rows": [], "num_rows_total": 0}])
    monkeypatch.setattr(urlrequest, "urlopen", fake)
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)

    url = "https://example/rows?x=1"
    first = fetcher.get(url)
    assert first == {"rows": [], "num_rows_total": 0}
    assert len(fake.calls) == 1

    # второй GET: ответ из кеша, сети нет
    second = fetcher.get(url)
    assert second == first
    assert len(fake.calls) == 1


def test_fetcher_retries_429_then_succeeds(tmp_path, monkeypatch,
                                           no_sleep):
    http_error = urllib.error.HTTPError(
        "https://example", 429, "Too Many Requests", {"Retry-After": "1"},
        io.BytesIO(b"{}"))
    fake = FakeUrlopen([http_error, {"rows": [], "num_rows_total": 0}])
    monkeypatch.setattr(urlrequest, "urlopen", fake)
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)

    payload = fetcher.get("https://example/rows?retry=1")
    assert payload == {"rows": [], "num_rows_total": 0}
    assert len(fake.calls) == 2          # 429, затем успех


def test_fetcher_raises_without_retry_on_404(tmp_path, monkeypatch,
                                             no_sleep):
    http_error = urllib.error.HTTPError(
        "https://example", 404, "Not Found", {}, io.BytesIO(b"{}"))
    fake = FakeUrlopen([http_error])
    monkeypatch.setattr(urlrequest, "urlopen", fake)
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)

    with pytest.raises(urllib.error.HTTPError):
        fetcher.get("https://example/rows?missing=1")
    assert len(fake.calls) == 1          # 4xx (кроме 429) не ретраим


def test_fetcher_stops_on_wait_budget_for_stuck_page(tmp_path, monkeypatch,
                                                     no_sleep):
    # мгновенные 500 подряд: бюджет 25 с кончается на третьей попытке
    # (паузы 5+15=20 укладываются, следующая 30 уже нет)
    http_error = urllib.error.HTTPError(
        "https://example", 500, "boom", {}, io.BytesIO(b"{}"))
    fake = FakeUrlopen([http_error] * 10)
    monkeypatch.setattr(urlrequest, "urlopen", fake)
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)

    with pytest.raises(RuntimeError, match="wait budget"):
        fetcher.get("https://example/rows?stuck=1", max_wait=25.0)
    assert len(fake.calls) == 3


def test_load_dish_candidates_paginates_all_pages(tmp_path):
    # реалистично: length=100, три страницы 100/100/50 при total=250
    pages = [
        {"rows": [{"row": _dish("a", 300.0)}], "num_rows_total": 250},
        {"rows": [{"row": _dish("b", 500.0)}], "num_rows_total": 250},
        {"rows": [{"row": _dish("c", 700.0)}], "num_rows_total": 250},
    ]
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)
    fetcher.get = lambda url, **kw: pages.pop(0)  # type: ignore[assignment]

    candidates = load_dish_candidates(fetcher)
    assert [c["dish_id"] for c in candidates] == ["a", "b", "c"]
    assert not pages                     # больше запросов не нужно


def test_load_dish_candidates_uses_filter_url_with_filters(tmp_path):
    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)
    seen: list[str] = []

    def fake_get(url, **kw):
        seen.append(url)
        return {"rows": [], "num_rows_total": 0}

    fetcher.get = fake_get  # type: ignore[assignment]

    load_dish_candidates(fetcher)
    assert seen
    assert "/filter?" in seen[0]
    # фильтр по условиям отбора: границы значений из DISH_FILTER
    import urllib.parse

    expect_min_items = urllib.parse.quote(
        f'"n_items">={DISH_FILTER["min_items"]}')
    expect_min_kcal = urllib.parse.quote(
        f'"kcal">={DISH_FILTER["min_kcal"]}')
    assert expect_min_items in seen[0]
    assert expect_min_kcal in seen[0]


def test_find_overhead_images_exits_early_on_progress(tmp_path):
    page_rows = [
        {"row": {"dish_id": "x1", "image": {"src": "u1"}}},
        {"row": {"dish_id": "skip", "image": {"src": "u0"}}},
        {"row": {"dish_id": "x2", "image": {"src": "u2"}}},
    ]

    def fake_get(url, **kw):
        if "offset=0" in url:
            return {"rows": page_rows, "num_rows_total": 103}
        return {"rows": [], "num_rows_total": 103}

    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)
    fetcher.get = fake_get  # type: ignore[assignment]

    images, skipped = find_overhead_images(fetcher, {"x1", "x2"})
    assert images == {"x1": "u1", "x2": "u2"}
    assert skipped == []


def test_find_overhead_images_skips_page_after_failed_retries(tmp_path):
    def fake_get(url, **kw):
        if "offset=100" in url:
            raise RuntimeError("GET failed after attempts")
        if "offset=0" in url:
            rows = [{"row": {"dish_id": "x1", "image": {"src": "u1"}}}]
            rows += [{"row": {"dish_id": f"filler{i}",
                              "image": {"src": f"u{i}"}}}
                     for i in range(99)]     # полная страница: идём дальше
            return {"rows": rows, "num_rows_total": 101}
        return {"rows": [], "num_rows_total": 101}

    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)
    fetcher.get = fake_get  # type: ignore[assignment]

    images, skipped = find_overhead_images(fetcher, {"x1", "x2"})
    # x1 нашёлся на работающей странице; страница offset=100 сдалась
    # после ретраев - обойдена с WARN, а не роняет сбор; x2 не найден
    assert images == {"x1": "u1"}
    assert 100 in skipped


def test_fetch_resized_downscales_long_side(tmp_path):
    from PIL import Image

    source = io.BytesIO()
    Image.new("RGB", (2600, 900), (120, 130, 140)).save(
        source, format="JPEG", quality=90)

    fetcher = Fetcher(tmp_path / "cache", pace_seconds=0.0)
    fetcher.get_bytes = (  # type: ignore[assignment]
        lambda url, **kw: source.getvalue())

    raw = fetch_resized(fetcher, "https://cdn/img.jpg")
    out = Image.open(io.BytesIO(raw))
    assert out.format == "JPEG"
    assert out.mode == "RGB"
    assert max(out.size) == 1280
    assert out.size[0] == 1280
    assert out.size[1] == 443          # round(900 * 1280/2600)
