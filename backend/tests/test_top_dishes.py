"""Тесты «топ-блюд» (диетолог: что ест чаще всего).

Чистый слой core.top: агрегация приёмов пищи по названию блюда,
доля калоража, порядок и лимит. БД не нужна: репозиторий отдаёт уже
подсчитанные строки (блюдо, граммы, ккал приёма ингредиента).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.top import TOP_LIMIT, top_dishes  # noqa: E402


def item(dish, grams, kcal):
    return {"dish": dish, "grams": grams, "kcal": kcal}


class AggregateTests(unittest.TestCase):
    def test_empty_is_empty(self):
        self.assertEqual(top_dishes([]), [])

    def test_counts_each_occurrence(self):
        rows = top_dishes([item("Плов", 200, 300), item("Плов", 100, 150)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["times"], 2)
        self.assertEqual(rows[0]["grams"], 300)
        self.assertEqual(rows[0]["kcal"], 450)

    def test_merges_case_and_spaces(self):
        rows = top_dishes([item("  плов ", 100, 100),
                           item("ПЛОВ", 150, 150)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["dish"], "плов")     # первый встреченный вид
        self.assertEqual(rows[0]["times"], 2)

    def test_skips_blank_names(self):
        rows = top_dishes([item("", 100, 100), item("   ", 50, 50),
                           item("Салат", 100, 100)])
        self.assertEqual([r["dish"] for r in rows], ["Салат"])

    def test_share_pct_of_period_calories(self):
        rows = top_dishes([item("Плов", 100, 300), item("Салат", 100, 100)])
        by_dish = {r["dish"]: r for r in rows}
        self.assertEqual(by_dish["Плов"]["share_pct"], 75)
        self.assertEqual(by_dish["Салат"]["share_pct"], 25)

    def test_zero_total_has_zero_share_not_crash(self):
        rows = top_dishes([item("Вода", 200, 0)])
        self.assertEqual(rows[0]["share_pct"], 0)

    def test_negative_kcal_not_counted_in_share(self):
        rows = top_dishes([item("Блюдо", 100, -50)])
        self.assertEqual(rows[0]["share_pct"], 0)


class OrderTests(unittest.TestCase):
    def test_frequent_first(self):
        rows = top_dishes([item("Салат", 100, 100),
                           item("Плов", 100, 400),
                           item("Плов", 100, 400),
                           item("Салат", 100, 100)])
        self.assertEqual([r["dish"] for r in rows], ["Плов", "Салат"])

    def test_same_times_kcal_decides(self):
        rows = top_dishes([item("Салат", 100, 100),
                           item("Плов", 100, 700)])
        self.assertEqual(rows[0]["dish"], "Плов")

    def test_limit(self):
        many = [item(f"Блюдо {i}", 100, 10 * (9 - i)) for i in range(9)]
        rows = top_dishes(many)
        self.assertEqual(len(rows), TOP_LIMIT)
        self.assertEqual([r["dish"] for r in rows],
                         [f"Блюдо {i}" for i in range(TOP_LIMIT)])
        self.assertEqual([r["dish"] for r in top_dishes(many, limit=2)],
                         ["Блюдо 0", "Блюдо 1"])
        self.assertEqual(rows[0]["share_pct"], 20)   # 90 из 450 ккал

    def test_deterministic(self):
        data = [item("Плов", 100, 300), item("Салат", 100, 200)]
        self.assertEqual(top_dishes(data), top_dishes(data))


if __name__ == "__main__":
    unittest.main()
