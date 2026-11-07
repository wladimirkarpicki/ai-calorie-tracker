"""Тесты недельного отчёта и задач."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.weekly import (  # noqa: E402
    DayFact,
    analyze_week,
    protein_goal_for,
    task_texts,
)


def days(kcals, proteins, full=True):
    return [DayFact(day=f"2026-11-0{i + 1}", kcal=k, protein_g=p,
                    is_full=full)
            for i, (k, p) in enumerate(zip(kcals, proteins, strict=True))]


class WeeklyTests(unittest.TestCase):
    def test_protein_goal(self):
        self.assertEqual(protein_goal_for(80), 128)

    def test_full_week_in_goal(self):
        facts = days([1800] * 7, [130] * 7)
        rep = analyze_week(facts, norm_kcal=1850, goal="weight_loss",
                           weight_kg=80)
        self.assertEqual(rep.days_full, 7)
        self.assertEqual(rep.days_in_goal, 7)
        self.assertEqual(rep.best_streak, 7)
        self.assertIn("task_hold", rep.codes)

    def test_low_protein_triggers_task(self):
        facts = days([1800] * 7, [40] * 7)
        rep = analyze_week(facts, norm_kcal=1850, goal="maintain",
                           weight_kg=80)
        self.assertIn("task_protein", rep.codes)

    def test_not_logging_triggers_task(self):
        facts = days([1800] * 2, [100] * 2, full=False)
        rep = analyze_week(facts, norm_kcal=1850, goal="maintain",
                           weight_kg=80)
        self.assertIn("task_log_more", rep.codes)

    def test_over_norm_triggers_days_in_goal(self):
        facts = days([2500] * 7, [130] * 7)
        rep = analyze_week(facts, norm_kcal=1850, goal="weight_loss",
                           weight_kg=80)
        self.assertEqual(rep.days_in_goal, 0)
        self.assertIn("task_days_in_goal", rep.codes)

    def test_mass_goal_counts_surplus(self):
        facts = days([2000] * 7, [140] * 7)
        rep = analyze_week(facts, norm_kcal=1850, goal="mass",
                           weight_kg=80)
        self.assertEqual(rep.days_in_goal, 7)

    def test_task_text_bilingual(self):
        ru = task_texts("task_protein", 128, "ru")
        en = task_texts("task_protein", 128, "en")
        self.assertIn("128", ru)
        self.assertIn("128", en)
        self.assertIn("белок", ru.lower())
        self.assertIn("protein", en.lower())


if __name__ == "__main__":
    unittest.main()
