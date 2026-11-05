"""Тесты чистых функций расчёта: unittest (без сторонних зависимостей)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.nutrition import (  # noqa: E402
    Macros,
    apply_range,
    combo_kcal,
    energy_from_macros,
    scale_macros,
)


class EnergyTests(unittest.TestCase):
    def test_classic_macros(self):
        e = energy_from_macros(Macros(protein_g=30, fat_g=10, carbs_g=50))
        self.assertAlmostEqual(e.kcal, 30 * 4 + 10 * 9 + 50 * 4)
        self.assertEqual(e.protein_kcal, 120)
        self.assertEqual(e.fat_kcal, 90)
        self.assertEqual(e.carbs_kcal, 200)
        self.assertEqual(e.alcohol_kcal, 0)

    def test_alcohol_counted_separately(self):
        # кейс Vita: алкоголь 7 ккал/г, не должен попадать в формулу 4/4/9
        e = energy_from_macros(Macros(protein_g=0, fat_g=0, carbs_g=20, alcohol_g=10))
        self.assertEqual(e.carbs_kcal, 80)
        self.assertEqual(e.alcohol_kcal, 70)
        self.assertAlmostEqual(e.kcal, 150)

    def test_scale_macros_fraction(self):
        m = scale_macros(Macros(protein_g=40, fat_g=20, carbs_g=100), 0.5)
        self.assertEqual((m.protein_g, m.fat_g, m.carbs_g), (20, 10, 50))

    def test_scale_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            scale_macros(Macros(protein_g=1, fat_g=1, carbs_g=1), 0)

    def test_range(self):
        self.assertEqual(apply_range(500, 10), (450, 550))
        self.assertEqual(apply_range(500, 0), (500, 500))

    def test_combo_kcal(self):
        # 200 г риса при 130 ккал/100г
        total = combo_kcal([(200, 130), (50, 165)])
        self.assertAlmostEqual(total, 260 + 82.5)


if __name__ == "__main__":
    unittest.main()
