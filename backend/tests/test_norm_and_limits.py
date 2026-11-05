"""Тесты нормы (Миффлин-Сан Жеору) и лимитов."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.limits import FREE_DAILY_LIMIT, Quota, is_exhausted, remaining  # noqa: E402
from calsnap.core.norm import Profile, daily_norm_kcal  # noqa: E402


class NormTests(unittest.TestCase):
    def test_known_value_male(self):
        # 80 кг, 180 см, 30 лет, sedentary: BMR 1780, TDEE 2136, loss 0.85 -> 1816
        p = Profile(sex="male", age=30, height_cm=180, weight_kg=80,
                    activity="sedentary", goal="weight_loss")
        self.assertEqual(daily_norm_kcal(p), 1816)

    def test_known_value_female(self):
        # 65 кг, 165 см, 35 лет, light: BMR 1345.25, x1.375 -> 1850 (maintain)
        p = Profile(sex="female", age=35, height_cm=165, weight_kg=65,
                    activity="light", goal="maintain")
        self.assertEqual(daily_norm_kcal(p), 1850)

    def test_invalid_goal(self):
        p = Profile(sex="male", age=30, height_cm=180, weight_kg=80, goal="cut")
        with self.assertRaises(ValueError):
            daily_norm_kcal(p)

    def test_invalid_activity(self):
        p = Profile(sex="male", age=30, height_cm=180, weight_kg=80,
                    activity="astronaut")
        with self.assertRaises(ValueError):
            daily_norm_kcal(p)


class LimitsTests(unittest.TestCase):
    def test_free_remaining(self):
        q = Quota(used_today=2, tariff="free")
        self.assertEqual(remaining(q), FREE_DAILY_LIMIT - 2)
        self.assertFalse(is_exhausted(q))

    def test_free_exhausted(self):
        q = Quota(used_today=FREE_DAILY_LIMIT, tariff="free")
        self.assertTrue(is_exhausted(q))

    def test_pro_no_daily_hard_limit(self):
        q = Quota(used_today=10, tariff="pro_month")
        self.assertEqual(remaining(q), 50)

    def test_pro_year(self):
        q = Quota(used_today=0, tariff="pro_year")
        self.assertEqual(remaining(q), 60)


if __name__ == "__main__":
    unittest.main()
