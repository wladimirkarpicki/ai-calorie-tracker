"""Тесты цепочки фолбэков vision-адаптера (http-клиент - заглушка)."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.vision.chain import (  # noqa: E402
    MVP_FREE_CHAIN,
    VisionUnavailableError,
    analyze_image,
    build_payload,
    data_url,
)

TEST_CHAIN = (MVP_FREE_CHAIN[0], 'test/model-two')
from calsnap.vision.prompt import load_examples, load_system_prompt  # noqa: E402

GOOD_JSON = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
    "portion_note": "тарелка 24 см",
}


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status = status
        self._body = body or {}

    def json(self):
        return self._body


class FakeClient:
    """Отдаёт заданные ответы по очереди на каждый вызов модели."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, headers, payload, timeout):
        self.calls.append(payload["model"])
        return self.responses.pop(0)


def text_response(text):
    return FakeResponse(200, {"choices": [{"message": {"content": text}}]})


class PromptTests(unittest.TestCase):
    def test_system_prompt_ru_loaded(self):
        prompt = load_system_prompt("ru")
        self.assertIn("JSON", prompt)
        self.assertIn("скрытые калории", prompt.lower())

    def test_system_prompt_en_loaded(self):
        prompt = load_system_prompt("en")
        self.assertIn("JSON", prompt)

    def test_examples_loaded(self):
        self.assertIn("dish", load_examples("ru"))


class DataUrlTests(unittest.TestCase):
    def test_format(self):
        url = data_url(b"abc")
        self.assertTrue(url.startswith("data:image/jpeg;base64,"))
        self.assertIn("YWJj", url)


class ExtractJsonTests(unittest.TestCase):
    def test_plain_json(self):
        from calsnap.vision.chain import _extract_json_text
        self.assertEqual(_extract_json_text('{"a": 1}'), '{"a": 1}')

    def test_markdown_fence(self):
        from calsnap.vision.chain import _extract_json_text
        text = '```json\n{"dish": "plov"}\n```'
        self.assertEqual(_extract_json_text(text), '{"dish": "plov"}')

    def test_markdown_without_lang(self):
        from calsnap.vision.chain import _extract_json_text
        self.assertEqual(_extract_json_text('```\n{"a": 1}\n```'), '{"a": 1}')

    def test_prose_rejected(self):
        from calsnap.vision.chain import _extract_json_text
        self.assertIsNone(_extract_json_text("Вот ответ: {}".strip() or "text"))
        self.assertIsNone(_extract_json_text("No json here"))

    def test_empty_rejected(self):
        from calsnap.vision.chain import _extract_json_text
        self.assertIsNone(_extract_json_text("   "))


class PayloadTests(unittest.TestCase):
    def test_payload_structure(self):
        payload = build_payload("m:free", "sys", b"img", "подсказка")
        self.assertEqual(payload["model"], "m:free")
        user = payload["messages"][1]
        self.assertEqual(user["content"][0]["type"], "text")
        self.assertEqual(user["content"][1]["type"], "image_url")


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.image = b"fake-image-bytes"
        self.system = load_system_prompt("ru")

    def test_primary_success(self):
        client = FakeClient([text_response(json.dumps(GOOD_JSON, ensure_ascii=False))])
        result = analyze_image(self.image, self.system, client, "key")
        self.assertEqual(result.model, MVP_FREE_CHAIN[0])
        self.assertEqual(result.digest.dish, "Плов с курицей")

    def test_429_then_success(self):
        client = FakeClient([
            FakeResponse(429, {"error": "too many requests"}),
            text_response(json.dumps(GOOD_JSON, ensure_ascii=False)),
        ])
        result = analyze_image(self.image, self.system, client, "key",
                               chain=TEST_CHAIN)
        self.assertEqual(result.model, TEST_CHAIN[1])
        self.assertEqual(client.calls, [TEST_CHAIN[0], TEST_CHAIN[1]])

    def test_http200_with_error_in_body(self):
        client = FakeClient([
            FakeResponse(200, {"error": {"message": "rate limited"}}),
            text_response(json.dumps(GOOD_JSON, ensure_ascii=False)),
        ])
        result = analyze_image(self.image, self.system, client, "key",
                               chain=TEST_CHAIN)
        self.assertEqual(result.model, TEST_CHAIN[1])

    def test_invalid_json_then_success(self):
        client = FakeClient([
            text_response("not a json at all"),
            text_response(json.dumps(GOOD_JSON, ensure_ascii=False)),
        ])
        result = analyze_image(self.image, self.system, client, "key",
                               chain=TEST_CHAIN)
        self.assertEqual(result.model, TEST_CHAIN[1])

    def test_invalid_digest_then_success(self):
        client = FakeClient([
            text_response(json.dumps({"dish": "нет граммов"})),
            text_response(json.dumps(GOOD_JSON, ensure_ascii=False)),
        ])
        result = analyze_image(self.image, self.system, client, "key",
                               chain=TEST_CHAIN)
        self.assertEqual(result.model, TEST_CHAIN[1])

    def test_empty_body_then_success(self):
        client = FakeClient([
            text_response("   "),
            text_response(json.dumps(GOOD_JSON, ensure_ascii=False)),
        ])
        result = analyze_image(self.image, self.system, client, "key",
                               chain=TEST_CHAIN)
        self.assertEqual(result.model, TEST_CHAIN[1])

    def test_all_models_fail(self):
        client = FakeClient([
            FakeResponse(429, {"error": "1"}),
            FakeResponse(429, {"error": "2"}),
        ])
        with self.assertRaises(VisionUnavailableError) as ctx:
            analyze_image(self.image, self.system, client, "key",
                          chain=TEST_CHAIN)
        self.assertEqual(len(ctx.exception.attempts), 2)


if __name__ == "__main__":
    unittest.main()
