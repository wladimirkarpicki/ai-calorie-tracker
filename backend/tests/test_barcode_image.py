"""Тесты чтения штрихкода с фото: снимки генерируются на лету."""

import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import zxingcpp  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

from calsnap.core.barcode_image import decode_barcode  # noqa: E402


def photo(code: str, barcode_format, angle: float = 0, blur: float = 0) -> bytes:
    """Этикетка с кодом на сером фоне, как снимок из Telegram (JPEG)."""
    view = memoryview(zxingcpp.create_barcode(code, barcode_format).to_image(scale=4))
    height, width = view.shape
    label = Image.frombytes("L", (width, height), view.tobytes())
    canvas = Image.new("L", (1280, 960), 150)
    canvas.paste(label, ((1280 - width) // 2, (960 - height) // 2))
    canvas = canvas.rotate(angle, fillcolor=150, resample=Image.BICUBIC)
    if blur:
        canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
    buffer = io.BytesIO()
    canvas.convert("RGB").save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


class BarcodeImageTests(unittest.TestCase):
    def test_ean13(self):
        data = photo("4600682000426", zxingcpp.BarcodeFormat.EAN13)
        self.assertEqual(decode_barcode(data), "4600682000426")

    def test_ean8(self):
        data = photo("96385074", zxingcpp.BarcodeFormat.EAN8)
        self.assertEqual(decode_barcode(data), "96385074")

    def test_tilted_and_blurred(self):
        data = photo("4600682000426", zxingcpp.BarcodeFormat.EAN13,
                     angle=12, blur=1.0)
        self.assertEqual(decode_barcode(data), "4600682000426")

    def test_sideways(self):
        data = photo("4600682000426", zxingcpp.BarcodeFormat.EAN13, angle=90)
        self.assertEqual(decode_barcode(data), "4600682000426")

    def test_photo_without_barcode(self):
        buffer = io.BytesIO()
        Image.new("RGB", (640, 480), (120, 90, 60)).save(buffer, format="JPEG")
        self.assertIsNone(decode_barcode(buffer.getvalue()))

    def test_qr_is_not_a_product_code(self):
        data = photo("4600682000426", zxingcpp.BarcodeFormat.QRCode)
        self.assertIsNone(decode_barcode(data))

    def test_broken_file(self):
        self.assertIsNone(decode_barcode(b"not an image"))


if __name__ == "__main__":
    unittest.main()
