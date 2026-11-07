"""Тесты валидации дигеста vision-модели."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.digest import (  # noqa: E402
    DigestError,
    is_low_confidence,
    items_sum_grams,
    parse_digest,
)

GOOD = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
        {"name": "масло растительное", "grams": 20, "hidden": True,
         "confidence": 0.4},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
    "portion_note": "оценка по тарелке 24 см",
}


class DigestTests(unittest.TestCase):
    def test_valid(self):
        d = parse_digest(GOOD)
        self.assertEqual(d.dish, "Плов с курицей")
        self.assertEqual(items_sum_grams(d), 290)
        self.assertFalse(is_low_confidence(d))
        self.assertEqual(len(d.items), 3)
        self.assertTrue(d.items[2].hidden)
        self.assertIsNone(d.items[0].kcal)     # по умолчанию макросов нет

    def test_item_macros_optional(self):
        payload = {"dish": "Борщ", "total_grams": 300, "confidence": 0.7,
                   "items": [{"name": "борщ", "grams": 300,
                              "confidence": 0.7}]}
        d = parse_digest(payload)
        self.assertIsNone(d.items[0].kcal)
        self.assertIsNone(d.items[0].protein_g)

    def test_item_macros_parsed(self):
        payload = {"dish": "Плов", "total_grams": 300, "confidence": 0.7,
                   "items": [{"name": "рис", "grams": 200, "confidence": 0.8,
                              "kcal": 260, "protein_g": 4.8, "fat_g": 0.2,
                              "carbs_g": 56}]}
        d = parse_digest(payload)
        self.assertEqual(d.items[0].kcal, 260)
        self.assertEqual(d.items[0].protein_g, 4.8)
        self.assertEqual(d.items[0].carbs_g, 56)

    def test_item_bad_macro_type_rejected(self):
        bad = dict(GOOD)
        bad["items"] = [{"name": "рис", "grams": 180, "confidence": 0.8,
                         "kcal": "много"}]
        with self.assertRaises(DigestError) as ctx:
            parse_digest(bad)
        self.assertEqual(ctx.exception.code, "item_kcal_type")

    def test_not_object(self):
        with self.assertRaises(DigestError) as ctx:
            parse_digest([1, 2, 3])
        self.assertEqual(ctx.exception.code, "not_object")

    def test_dish_missing(self):
        bad = dict(GOOD, dish="   ")
        with self.assertRaises(DigestError) as ctx:
            parse_digest(bad)
        self.assertEqual(ctx.exception.code, "dish_missing")

    def test_total_grams_range(self):
        with self.assertRaises(DigestError) as ctx:
            parse_digest(dict(GOOD, total_grams=5))
        self.assertEqual(ctx.exception.code, "total_grams_range")

    def test_confidence_range(self):
        with self.assertRaises(DigestError) as ctx:
            parse_digest(dict(GOOD, confidence=1.5))
        self.assertEqual(ctx.exception.code, "confidence_range")

    def test_items_count(self):
        with self.assertRaises(DigestError) as ctx:
            parse_digest(dict(GOOD, items=[]))
        self.assertEqual(ctx.exception.code, "items_count")

    def test_item_grams_boolean_rejected(self):
        bad = dict(GOOD)
        bad["items"] = [{"name": "рис", "grams": True, "confidence": 0.5}]
        with self.assertRaises(DigestError) as ctx:
            parse_digest(bad)
        self.assertEqual(ctx.exception.code, "item_grams_type")

    def test_alcohol_optional_and_separate(self):
        bad = dict(GOOD)
        bad["items"] = [{"name": "вино", "grams": 150, "confidence": 0.9}]
        bad["alcohol_grams"] = 18.0
        d = parse_digest(bad)
        self.assertEqual(d.alcohol_grams, 18.0)

    def test_low_confidence_flag(self):
        d = parse_digest(dict(GOOD, confidence=0.42))
        self.assertTrue(is_low_confidence(d))


if __name__ == "__main__":
    unittest.main()
