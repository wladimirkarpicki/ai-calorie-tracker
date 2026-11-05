"""Тесты форматирования карточки блюда и сводки дня."""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.bot.format import (  # noqa: E402
    MacrosOut,
    digest_energy,
    render_day,
    render_meal_card,
)
from calsnap.core.digest import Digest, DigestItem, parse_digest  # noqa: E402
from calsnap.db.rollup import MealRow, progress  # noqa: E402

GOOD = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
    "range_pct": 10,
}


class FormatTests(unittest.TestCase):
    def test_energy_range(self):
        digest = parse_digest(GOOD)
        macros = MacrosOut(protein_g=28, fat_g=26, carbs_g=74,
                           alcohol_g=0, kcal_estimate=0)
        lo, hi = digest_energy(digest, macros)
        total = 28 * 4 + 26 * 9 + 74 * 4  # 642
        self.assertEqual((lo, hi), (578, 706))

    def test_alcohol_separate_in_card(self):
        digest = parse_digest(dict(GOOD, dish="Вино"))
        macros = MacrosOut(protein_g=0, fat_g=0, carbs_g=10,
                           alcohol_g=20, kcal_estimate=0)
        lo, hi = digest_energy(digest, macros)
        total = 10 * 4 + 20 * 7  # 180
        self.assertEqual(lo, int(total * 0.9))

    def test_render_meal_card_ru(self):
        digest = parse_digest(GOOD)
        macros = MacrosOut(28, 26, 74, 0, 0)
        text = render_meal_card(digest, macros, "ru")
        self.assertIn("Плов с курицей", text)
        self.assertIn("Белки 28 г", text)
        self.assertIn("320", text)
        self.assertNotIn("Уверенность", text)

    def test_render_meal_card_low_confidence(self):
        digest = parse_digest(dict(GOOD, confidence=0.4))
        macros = MacrosOut(28, 26, 74, 0, 0)
        text = render_meal_card(digest, macros, "ru")
        self.assertIn("Уверенность: низкая", text)

    def test_render_meal_card_en(self):
        digest = parse_digest(GOOD)
        text = render_meal_card(digest, MacrosOut(28, 26, 74, 0, 0), "en")
        self.assertIn("Estimate:", text)
        self.assertIn("Protein 28 g", text)

    def test_render_day_ru(self):
        d = progress(1850, [MealRow(Decimal("620"), Decimal("28"),
                                    Decimal("26"), Decimal("74"), Decimal("0"))])
        text = render_day(d, "ru")
        self.assertIn("Съедено 620 из 1850", text)
        self.assertIn("Осталось 1230", text)


if __name__ == "__main__":
    unittest.main()
