"""Тесты локализации и целостности каталогов."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.bot import i18n  # noqa: E402


class I18nTests(unittest.TestCase):
    def test_keys_match(self):
        self.assertEqual(set(i18n.RU), set(i18n.EN))

    def test_normalize(self):
        self.assertEqual(i18n.normalize("ru"), "ru")
        self.assertEqual(i18n.normalize("en-US"), "en")
        self.assertEqual(i18n.normalize(None), "ru")
        self.assertEqual(i18n.normalize("de"), "ru")

    def test_no_emoji_and_no_dash(self):
        for key, value in i18n.RU.items():
            for ch in value:
                self.assertFalse(ord(ch) > 0x1F000, f"emoji in {key}")
                self.assertNotEqual(ch, "\u2014", f"em dash in {key}")
                self.assertNotEqual(ch, "\u2013", f"en dash in {key}")

    def test_fmt(self):
        text = i18n.fmt("ru", "day_summary", eaten=1240, norm=1850, pct=67,
                        protein=58, fat=44, carbs=121, left=610)
        self.assertIn("1850", text)
        self.assertIn("1240", text)
        self.assertIn("67%", text)

    def test_placeholders_consistent(self):
        import string
        for key in i18n.RU:
            ru_fields = {fname for _, fname, _, _ in
                         string.Formatter().parse(i18n.RU[key]) if fname}
            en_fields = {fname for _, fname, _, _ in
                         string.Formatter().parse(i18n.EN[key]) if fname}
            self.assertEqual(ru_fields, en_fields, f"placeholders differ in {key}")


if __name__ == "__main__":
    unittest.main()
