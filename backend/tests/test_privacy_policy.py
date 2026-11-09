"""Юнит-тесты политики 152-ФЗ: гейт публикации и текст /privacy.

Механика BLK-9: полная политика не публикуется, пока заказчик не
утвердил текст и не заполнены поля оператора. Гейт: PRIVACY_PUBLISHED
плюс PRIVACY_OPERATOR. Тесты проверяют оба состояния и структуру
текста (11 разделов, без незаполненных плейсхолдеров, без тире).
"""

from __future__ import annotations

import unittest

from calsnap.bot.config import Settings
from calsnap.bot.handlers import privacy_text
from calsnap.bot.i18n import KEYS_EN, KEYS_RU


def _settings(**kwargs) -> Settings:
    base = dict(bot_token="1:X", openrouter_api_key="k")
    base.update(kwargs)
    return Settings(**base)


class PrivacyPolicyTests(unittest.TestCase):
    def test_keys_present_both_languages(self) -> None:
        for key in ("privacy_not_published", "privacy_full"):
            self.assertIn(key, KEYS_RU, key)
            self.assertIn(key, KEYS_EN, key)

    def test_default_is_not_published(self) -> None:
        # дефолт: публикации нет, оператор не заполнен
        for lang in ("ru", "en"):
            text = privacy_text(_settings(), lang)
            self.assertIn("готовится" if lang == "ru" else "in preparation",
                          text)

    def test_flag_without_operator_stays_draft(self) -> None:
        # флаг поднят, но оператор не заполнен: текст остаётся черновиком
        settings = _settings(privacy_published=True)
        self.assertEqual(privacy_text(settings, "ru"),
                         privacy_text(_settings(), "ru"))

    def test_published_returns_full_policy_ru(self) -> None:
        settings = _settings(
            privacy_published=True,
            privacy_operator="ИП Иванов И.И., ИНН 123456789012",
            privacy_contact="support@calsnap.example",
            privacy_location="Россия",
            privacy_providers="Google AI Studio, Cloudflare Workers AI",
            privacy_transborder="не осуществляется",
        )
        text = privacy_text(settings, "ru")
        self.assertIn("ИП Иванов И.И., ИНН 123456789012", text)
        self.assertIn("support@calsnap.example", text)
        self.assertIn("Россия", text)
        self.assertIn("Google AI Studio, Cloudflare Workers AI", text)
        self.assertIn("не осуществляется", text)
        # все 11 разделов на месте
        for n in range(1, 12):
            self.assertIn(f"\n{n}. ", text, f"раздел {n}")
        self.assertIn("/delete_me", text)
        self.assertNotIn("{operator}", text)

    def test_published_returns_full_policy_en(self) -> None:
        settings = _settings(
            privacy_published=True,
            privacy_operator="Example Sole Trader, TIN 123456789012",
        )
        text = privacy_text(settings, "en")
        self.assertIn("Example Sole Trader", text)
        self.assertIn("Cross-border transfer:", text)
        # незаполненные поля помечены явно, а не оставлены как {...}
        self.assertNotIn("{location}", text)
        self.assertIn("not filled in", text)

    def test_no_unfilled_placeholders(self) -> None:
        settings = _settings(privacy_published=True,
                             privacy_operator="Оператор")
        for lang in ("ru", "en"):
            text = privacy_text(settings, lang)
            self.assertNotIn("{", text)
            self.assertNotIn("}", text)

    def test_no_dash_or_emoji_in_policy_text(self) -> None:
        # гейт check_no_emoji: em dash и en dash запрещены
        settings = _settings(
            privacy_published=True,
            privacy_operator="Оператор",
            privacy_contact="Контакт",
            privacy_location="Локация",
            privacy_providers="Провайдеры",
            privacy_transborder="Передача",
        )
        for lang in ("ru", "en"):
            text = privacy_text(settings, lang)
            self.assertNotIn("\u2014", text)
            self.assertNotIn("\u2013", text)


if __name__ == "__main__":
    unittest.main()
