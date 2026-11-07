"""Генератор логотипа CalSnap.

Почему скрипт, а не картинка из стока: логотип собирается из токенов
проекта (kit tokens), один источник правды, размеры для Telegram
(512x512), веба (32-192) и Mini App.

Мотив: тарелка + лист (здоровое питание), плоский, без эмодзи.
Цвет: brand blue из токенов кита.

Запуск: python scripts/make_logo.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "brand"
OUT.mkdir(parents=True, exist_ok=True)

# цвета из токенов кита (blue-600 / white)
BLUE = (37, 99, 235)        # #2563eb
BLUE_DARK = (30, 64, 175)   # #1e40af
WHITE = (255, 255, 255)

S = 1024                     # рисуем в 4x и уменьшаем
RADIUS = 0.22


def box(x0, y0, x1, y1) -> list[int]:
    """PIL не принимает float: приводим все координаты к int."""
    return [int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))]


def make_logo(bg: tuple[int, int, int]):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (S, S), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(0, 0, S - 1, S - 1),
                        radius=int(S * RADIUS), fill=bg)

    # тарелка: внешний круг, внутренний фон, белое кольцо
    d.ellipse(box(S * 0.13, S * 0.13, S * 0.87, S * 0.87), fill=WHITE)
    d.ellipse(box(S * 0.21, S * 0.21, S * 0.79, S * 0.79), fill=bg)
    d.ellipse(box(S * 0.215, S * 0.215, S * 0.785, S * 0.785),
              outline=WHITE, width=int(S * 0.012))

    # лист внутри тарелки: белым по синему фону тарелки
    d.pieslice(box(S * 0.32, S * 0.28, S * 0.68, S * 0.50),
               180, 360, fill=WHITE)
    d.pieslice(box(S * 0.32, S * 0.44, S * 0.68, S * 0.62),
               0, 180, fill=WHITE)
    d.rectangle(box(S * 0.47, S * 0.58, S * 0.53, S * 0.70), fill=WHITE)
    return img


def save(img, name: str, size) -> None:
    from PIL import Image

    if isinstance(size, tuple):
        img.resize(size, Image.LANCZOS).save(OUT / name, format="PNG")
        print(f"OK {name} ({size[0]}x{size[1]})")
    else:
        img.resize((size, size), Image.LANCZOS).save(OUT / name,
                                                     format="PNG")
        print(f"OK {name} ({size}x{size})")


def make_banner(img):
    """Баннер 640x360: квадрат по центру на однотонном фоне.

    Нужен, если BotFather требует размер 640x360 (видео-аватар).
    """
    from PIL import Image

    size = (640, 360)
    square = img.resize((360, 360), Image.LANCZOS)
    canvas = Image.new("RGB", size, BLUE)
    canvas.paste(square, ((640 - 360) // 2, 0))
    return canvas


def main() -> int:
    logo = make_logo(BLUE)
    save(logo, "logo-512.png", 512)      # аватар Telegram
    save(logo, "logo-640.png", 640)      # квадрат под BotFather
    save(logo, "logo-192.png", 192)      # PWA / веб
    save(logo, "logo-64.png", 64)
    save(logo, "logo-32.png", 32)
    save(make_banner(logo), "logo-640x360.png", (640, 360))

    logo_dark = make_logo(BLUE_DARK)
    save(logo_dark, "logo-dark-512.png", 512)

    public = ROOT / "miniapp" / "public"
    public.mkdir(parents=True, exist_ok=True)
    from PIL import Image

    logo.resize((180, 180), Image.LANCZOS).save(public / "favicon.png")
    logo.resize((512, 512), Image.LANCZOS).save(
        public / "apple-touch-icon.png")
    print("OK miniapp/public/favicon.png, apple-touch-icon.png")
    print("\nАватарка в Telegram: @BotFather -> /setuserpic -> "
          "загрузить brand/logo-640.png (квадрат)")
    print("Если BotFather требует 640x360 (видео-аватар): "
          "brand/logo-640x360.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
