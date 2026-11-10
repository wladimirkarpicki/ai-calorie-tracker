# Бенчмарк точности распознавания (vision)

Задача: измерить, насколько точно каждая модель цепочки (docs/15)
считает калории и БЖУ по фото, и выбрать боевую конфигурацию.

## Как устроен стенд

```
benchmark/
  fixtures/            фото блюд (jpg), одно блюдо = один файл
  fixtures/build_from_hf.py  сборка фикстур из открытого датасета
  fixtures/manifest.jsonl    эталон: файл, вес, ккал, БЖУ, источник
  accuracy.py          метрики абсолютной точности (чистые функции)
  accuracy_report.py   живой прогон accuracy на провайдере Google
  run.py               раннер цепочки OpenRouter (аварийный контур)
  quality_report.py    качество ответа: valid rate, латентность, стабильность
  results/             вывод: JSON по каждому прогону
  manifest.jsonl       пример фикстуры с ручным эталоном
```

## Фикстуры с абсолютным эталоном (BLK-6)

Источник: `shalev396/calorie-lens-data` (зеркало Nutrition5k, Thames et
al., CVPR 2021, CC BY 4.0) - фото блюд столовых Google снятых сверху,
где вес каждого ингредиента взвешен на кухонных весах. Это позволяет
мерить не "валидный JSON", а абсолютную ошибку kcal, граммов и БЖУ.

```
python benchmark/fixtures/build_from_hf.py --count 12 \
    --out benchmark/fixtures --cache-dir var/hf_cache --pace 1.5
```

Доступ без ключей, публичный datasets-server. Стратегия (выверена
пробниками 10.11.2026):

- блюда: `filter` с числовым `where` по условиям отбора (443 кандидата,
  5 страниц). Зеркало держит блюда в одном split "train": старого
  пейджинга ("train", "test") нет, запрос несуществующего split даёт
  500;
- картинки: `rows` по overhead/{train,validation,test} с ранним выходом
  по совпадению отобранных dish_id (строковые `where` и `search` на
  items/overhead отдают 500/422/timeout - проверено);
- кеш страниц в var/hf_cache (survive-rate-limit: повторный запуск
  докачивает только недостающее), ретраи по 429/5xx с Retry-After и
  бэкоффом до 80 с, пейсинг между запросами.

Манифест (одна строка на блюдо):

```json
{"file":"n5k_dish_1561662216.jpg","dish_id":"dish_1561662216",
 "dish":"dish_1561662216","grams":193.0,"kcal":300.8,"protein_g":18.6,
 "fat_g":12.4,"carbs_g":28.2,"n_items":17,"license":"cc-by-4.0",
 "reference":"Nutrition5k (CC BY 4.0), вес по ингредиентам, kcal/macros
 по таблицам USDA","source":"huggingface:shalev396/calorie-lens-data"}
```

Имена ингредиентов в метку не выводятся: доступными методами API
строковая колонка dish_id не фильтруется (500/422), метрикам имена не
нужны, dish_id даёт трассируемость. Перед сборкой проверь актуальность
`license` (карточка датасета).

## Метрики абсолютной точности

```
python benchmark/accuracy_report.py --lang ru
```

Ключ: GOOGLE_AI_STUDIO_KEY (env или .env). Прогон: фото фикстур ->
промпт из backend/prompts -> дигест модели -> сумма по компонентам
(kcal компонента приоритетнее БЖУ компонента, иначе плотность 2.0
kcal/g с честной пометкой метода) -> ошибки против эталона.

Печатает и пишет в results/accuracy-<stamp>.json: valid rate, MAE и
MAPE kcal, bias, долю ответов в пределах 20%, MAE граммов и БЖУ (при
покрытии), латентность p50/p95 и бейзлайн "всегда медиана" (improvement
vs baseline). Тесты: backend/tests/pytest/test_accuracy.py (метрики) и
test_accuracy_report.py (раннер, без сети), сборщик -
test_build_fixtures.py.

### Гео-блок Google (проверено 10.11.2026 из раунда)

Сессия раунда уходит в сеть с белорусского IP (Lida, AS6697), и
gemini-*-generateContent отвечает HTTP 400 FAILED_PRECONDITION
"User location is not supported for the API use" на каждый запрос:
все 12 фикстур ушли в invalid_record, живой прогон из раунда
невозможен (артефакт: results/accuracy-20261110-050255.json). 06.11 тот
же ключ с круглой сессии работал, значит гео-проверка зависит от
исходящего IP, а не от ключа. Для боевого зрения это тот же вопрос, что
BLK-5: если бэкенд стоит в РФ/BY, вызовы Gemini API из него тоже не
пройдут - решение заказчику (BLK-13). Сам прогон: запустить из
терминала заказчика (или CI вне РФ/BY) с ключом в .env, отчёт уйдёт в
results/. Провайдеры для раундов: HF datasets-server (фикстуры) работает
с любого IP, Cloudflare ждёт лицензию (BLK-1), OpenRouter и NVIDIA NIM
без действующих ключей.

## Качество ответа (валидность, стабильность)

```
python benchmark/quality_report.py --runs 3
```

Valid rate, латентность p50/p95 и стабильность ккал на одном фото.

## Цепочка OpenRouter (аварийный контур)

```
export OPENROUTER_API_KEY=sk-or-...
python benchmark/run.py --limit 15 --models all --out results/
```

Боевой провайдер - Google AI Studio (gemini-3.5-flash-lite), OpenRouter
оставлен аварийным контуром за VISION_PROVIDER=openrouter (docs/15).

## Критерии выбора (docs/15)

- median |error| ккал: целевой ориентир - не хуже лидеров нищи
  (NIH: занижение 250-345 ккал; Leam публикует медиану 12%);
- rate валидных ответов >= 95%;
- p95 latency <= 12 с (свободная очередь медленнее платной);
- цена на запрос (пересчёт в рубль на активного пользователя).

## Что публикуем

Метрики идут в бота и на лендинг как "честная точность" (позиционирование
по docs/01 и docs/13), плюс выбирается боевая цепочка и дефолтные лимиты.
