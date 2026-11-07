"""Тесты тренда веса и корректировки нормы (ядро диетолога)."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.weights import (  # noqa: E402
    WeightPoint,
    detect_trend,
    moving_average,
    recommend_norm_adjustment,
    weight_advice,
)


def points(start_kg: float, daily_delta: float, days: int,
           start_day: date | None = None) -> list[WeightPoint]:
    start = start_day or date(2026, 11, 1)
    return [WeightPoint(day=start + timedelta(days=i),
                        kg=round(start_kg + i * daily_delta, 1))
            for i in range(days)]


class TrendTests(unittest.TestCase):
    def test_no_data_needs_more_points(self):
        trend = detect_trend(points(80, 0, 1), "weight_loss")
        self.assertEqual(trend.direction, "flat")
        self.assertEqual(trend.weeks_off_target, 0)

    def test_downward_trend_detected(self):
        pts = points(90, -0.15, 21)     # минус около 1 кг в неделю
        trend = detect_trend(pts, "weight_loss")
        self.assertEqual(trend.direction, "down")
        self.assertEqual(trend.weeks_off_target, 0)

    def test_weight_loss_plateau_flags(self):
        # вес стоит: последняя неделя и предыдущая равны
        pts = points(80, 0.0, 21)
        trend = detect_trend(pts, "weight_loss")
        self.assertEqual(trend.direction, "flat")
        self.assertGreaterEqual(trend.weeks_off_target, 2)

    def test_moving_average_uses_last_7_days(self):
        pts = points(80, 0.5, 30)       # веса 80.0..94.5, последние 7:
        avg = moving_average(pts, window_days=7)
        self.assertAlmostEqual(avg, 93.0, delta=0.3)  # mean(91.5..94.5)

    def test_plateau_recommends_reduction(self):
        pts = points(80, 0.0, 21)
        trend = detect_trend(pts, "weight_loss")
        adj = recommend_norm_adjustment(trend, "weight_loss", adjustments_done=0)
        self.assertTrue(adj.apply)
        self.assertEqual(adj.factor, 0.9)

    def test_gain_plateau_recommends_increase(self):
        pts = points(70, 0.0, 21)
        trend = detect_trend(pts, "mass")
        adj = recommend_norm_adjustment(trend, "mass", adjustments_done=0)
        self.assertTrue(adj.apply)
        self.assertEqual(adj.factor, 1.1)

    def test_max_two_corrections(self):
        pts = points(80, 0.0, 21)
        trend = detect_trend(pts, "weight_loss")
        adj = recommend_norm_adjustment(trend, "weight_loss", adjustments_done=2)
        self.assertFalse(adj.apply)
        self.assertEqual(adj.factor, 1.0)

    def test_no_adjustment_when_trend_good(self):
        pts = points(90, -0.15, 21)
        trend = detect_trend(pts, "weight_loss")
        adj = recommend_norm_adjustment(trend, "weight_loss", adjustments_done=0)
        self.assertFalse(adj.apply)

    def test_advice_mentions_no_data(self):
        advices = weight_advice(detect_trend(points(80, 0, 1), "weight_loss"),
                                points(80, 0, 1), "weight_loss")
        self.assertEqual(advices[0][0], "weight_no_data")

    def test_advice_no_medical_language(self):
        pts = points(80, 0.0, 21)
        items = weight_advice(detect_trend(pts, "weight_loss"), pts,
                              "weight_loss")
        for _, ru, en in items:
            for banned in ("лечение", "диагноз", "врач", "healthy"):
                self.assertNotIn(banned, ru.lower())
                self.assertNotIn(banned, en.lower())


if __name__ == "__main__":
    unittest.main()
