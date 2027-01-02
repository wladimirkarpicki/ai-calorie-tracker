"""Чтение штрихкода с фотографии: локально, без модели и сети.

Берём только товарные коды (EAN-13, EAN-8, UPC-A, UPC-E): дальше по ним
работает тот же BarcodeLookup, что и для цифр, присланных текстом.
"""

from __future__ import annotations

import io
import logging

logger = logging.getLogger(__name__)


def decode_barcode(image_bytes: bytes) -> str | None:
    """Цифры товарного штрихкода на снимке или None.

    Любая ошибка (битый файл, нет библиотеки) означает "кода нет":
    фото еды не должно ломаться из-за этой проверки.
    """
    try:
        import zxingcpp
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as source:
            image = ImageOps.exif_transpose(source).convert("L")
        found = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.EANUPC)
    except Exception as exc:
        logger.warning("barcode decode failed: %s", exc)
        return None
    for item in found:
        digits = item.text
        if digits.isdigit() and 8 <= len(digits) <= 14:
            return digits
    return None
