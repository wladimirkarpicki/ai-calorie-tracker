"""Тесты дневного итога."""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.db.rollup import MealRow, progress, summarize  # noqa: E402


def row(kcal, p=0, f=0, c=0, a=0):
    return MealRow(Decimal(str(kcal)), Decimal(str(p)), Decimal(str(f)),
                   Decimal(str(c)), Decimal(str(a)))


class RollupTests(unittest.TestCase):
    def test_empty_day(self):
        s = summarize([])
        self.assertEqual(s.eaten_kcal, Decimal(0))
        d = progress(1850, [])
        self.assertEqual(d.eaten, 0)
        self.assertEqual(d.left, 1850)
        self.assertEqual(d.pct, 0)

    def test_summary(self):
        meals = [row(620, 28, 26, 74), row(510, 20, 15, 70, 10)]
        d = progress(1850, meals)
        self.assertEqual(d.eaten, 1130)
        self.assertEqual(d.left, 720)
        self.assertEqual(d.pct, 61)
        self.assertEqual(float(d.summary.protein_g), 48)
        self.assertEqual(float(d.summary.alcohol_g), 10)

    def test_over_norm_negative_left(self):
        d = progress(1500, [row(1800)])
        self.assertEqual(d.left, -300)
        self.assertEqual(d.pct, 120)


if __name__ == "__main__":
    unittest.main()
