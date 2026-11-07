"""Тесты напоминаний."""

import sys
import unittest
from datetime import datetime, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.reminders import (  # noqa: E402
    due_now,
    parse_hhmm,
    reminder_text,
    should_send,
)


class ReminderTests(unittest.TestCase):
    def test_parse_hhmm(self):
        self.assertEqual(parse_hhmm("12:30"), time(12, 30))
        self.assertEqual(parse_hhmm("7:05"), time(7, 5))
        self.assertEqual(parse_hhmm("bad"), time(12, 0))     # fallback

    def test_due_now(self):
        noon = datetime(2026, 11, 7, 12, 5)
        self.assertTrue(due_now(noon, time(12, 0)))     # в окне после 12:00
        self.assertTrue(due_now(noon, time(11, 55)))    # окно ещё открыто
        self.assertFalse(due_now(noon, time(11, 50)))   # окно закрылось
        self.assertFalse(due_now(noon, time(12, 15)))   # ещё не наступило
        self.assertFalse(due_now(noon, time(13, 0)))

    def test_should_send_disabled(self):
        d = should_send(datetime(2026, 11, 7, 12, 5), time(12, 0),
                       enabled=False, logged_after_morning=False)
        self.assertFalse(d.send)
        self.assertEqual(d.reason, "disabled")

    def test_should_send_already_logged(self):
        d = should_send(datetime(2026, 11, 7, 12, 5), time(12, 0),
                       enabled=True, logged_after_morning=True)
        self.assertFalse(d.send)
        self.assertEqual(d.reason, "already logged")

    def test_should_send_out_of_window(self):
        d = should_send(datetime(2026, 11, 7, 15, 0), time(12, 0),
                       enabled=True, logged_after_morning=False)
        self.assertFalse(d.send)
        self.assertEqual(d.reason, "not in window")

    def test_should_send_due(self):
        d = should_send(datetime(2026, 11, 7, 12, 5), time(12, 0),
                       enabled=True, logged_after_morning=False)
        self.assertTrue(d.send)
        self.assertEqual(d.reason, "due")

    def test_reminder_text_bilingual(self):
        ru = reminder_text("ru", 610)
        en = reminder_text("en", 610)
        self.assertIn("610", ru)
        self.assertIn("610", en)
        self.assertIn("ккал", ru)
        self.assertIn("kcal", en)
        # не морализаторство
        for bad in ("переел", "лень", "опять"):
            self.assertNotIn(bad, ru.lower())
            self.assertNotIn(bad, en.lower())


if __name__ == "__main__":
    unittest.main()
