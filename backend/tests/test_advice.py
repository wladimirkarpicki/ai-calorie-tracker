"""Тесты дневных рекомендаций."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.advice import DayInput, advice_texts, daily_advice  # noqa: E402


def day(**kw) -> DayInput:
    base = dict(norm_kcal=1850, eaten_kcal=1200, protein_g=90,
                fat_g=45, carbs_g=140)
    base.update(kw)
    return DayInput(**base)


class AdviceTests(unittest.TestCase):
    def test_no_advice_when_balanced(self):
        result = daily_advice(day())
        codes = [a.code for a in result]
        self.assertNotIn("low_protein", codes)
        self.assertNotIn("over_norm", codes)

    def test_empty_day(self):
        result = daily_advice(day(eaten_kcal=0))
        self.assertEqual(result[0].code, "empty_day")

    def test_over_norm(self):
        result = daily_advice(day(eaten_kcal=2600))
        self.assertIn("over_norm", [a.code for a in result])

    def test_low_protein_triggers(self):
        result = daily_advice(day(protein_g=30))
        self.assertIn("low_protein", [a.code for a in result])

    def test_low_protein_not_when_full(self):
        result = daily_advice(day(protein_g=30, eaten_kcal=1800))
        self.assertNotIn("low_protein", [a.code for a in result])

    def test_alcohol_advice(self):
        result = daily_advice(day(alcohol_g=20))
        self.assertIn("alcohol_noted", [a.code for a in result])

    def test_max_three(self):
        result = daily_advice(day(eaten_kcal=2600, protein_g=10, fat_g=5,
                                  carbs_g=400))
        self.assertLessEqual(len(result), 3)

    def test_advice_is_english(self):
        texts = advice_texts(day(eaten_kcal=0), "en")
        self.assertIn("Nothing logged yet", texts[0])

    def test_no_medical_language(self):
        for a in daily_advice(day(eaten_kcal=2600, protein_g=10)):
            for word in ("лечение", "диагноз", "врач", "healthy"):
                self.assertNotIn(word, a.text_ru.lower())
                self.assertNotIn(word, a.text_en.lower())


if __name__ == "__main__":
    unittest.main()
