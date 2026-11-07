# Промпт для генерации логотипа CalSnap (для модели с генерацией картинок)

Готовый промпт ниже. Создан под наш бренд: синий brand-цвет из токенов
проекта, мотив "тарелка + лист", без эмодзи, плоский стиль, читается в
круге 512x512.

## Промпт (RU, для копирования)

```
Создай логотип мобильного приложения CalSnap для Telegram-бота,
который по фото еды считает калории и БЖУ и работает как персональный
диетолог.

Стиль: плоский минимализм, геометрические формы, без градиентов, без
объёма, без теней, без текста, без эмодзи.

Композиция: квадратное полотно 512x512 со скруглёнными углами, фон
насыщенный синий (#2563eb). В центре белая тарелка (два концентрических
круга с зазором). Внутри тарелки простой белый лист: две симметричные
кривые, сужающиеся к стеблю. Лист крупный, читаемый, занимает 40%
диаметра тарелки.

Цвета: синий #2563eb, белый #ffffff, никаких других цветов.
Контраст высокий, формы крупные, силуэт читается в размере 64x64.
Белые поля внутри тарелки чистые, линии ровные, без артефактов.

Фон однотонный синий, без текстур. Никаких надписей, букв, цифр,
кнопок, иконок-эмодзи, лиц или рук.
```

## Промпт (EN)

```
Create a mobile app logo for "CalSnap", a Telegram bot that counts
calories and macros from a food photo and acts as a personal
nutritionist.

Style: flat minimalism, geometric shapes, no gradients, no 3D, no
shadows, no text, no emoji.

Composition: a 512x512 rounded-square canvas, saturated blue
(#2563eb) background. In the center, a white plate (two concentric
circles with a gap). Inside the plate, a simple white leaf: two
symmetric curves tapering to a stem. The leaf is large, legible,
taking 40% of the plate diameter.

Colors: blue #2563eb and white #ffffff only. High contrast, big
shapes, silhouette readable at 64x64. Clean white space inside the
plate, even strokes, no artifacts.

Flat solid background, no textures. No letters, numbers, words,
emoji, faces or hands.
```

## Требования к результату (проверить модель)

- квадрат 512x512 PNG;
- читается в круге (аватар Telegram обрезает по кругу): ключевой
  объект в центре, не ближе 10% к краю;
- без текста и без эмодзи (наш дизайн-регламент);
- один акцентный цвет + белый;
- вариант на тёмном фоне (лого-dark): синий темнее, белый остаётся.

## Что уже есть в репозитории

Сгенерированный векторно-плоский лого получен скриптом
`scripts/make_logo.py` (артефакты в `brand/`). Промпт выше - если
нужен вариант от генеративной модели: сравниваем и выбираем лучший
по читаемости в 64px.
