"""Тесты экспорта персональных данных (152-ФЗ, ст. 20).

Проверяем чистый слой core.export: схему CSV, экранирование, формат
чисел, JSON-архив и имена файлов. БД здесь не нужна: выгрузка
собирается из уже подготовленных записей.
"""

import csv
import io
import json
import sys
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.export import (  # noqa: E402
    CSV_COLUMNS,
    ExportItem,
    build_export_json,
    build_meals_csv,
    build_weights_csv,
    export_filename,
    export_summary,
    item_row,
)

EATEN = datetime(2026, 11, 5, 9, 30, tzinfo=UTC)


def make_item(**over) -> ExportItem:
    base = dict(
        day="2026-11-05",
        time="12:30",
        eaten_at_utc=EATEN.isoformat(),
        meal_id=7,
        meal_type="lunch",
        source="photo",
        status="recognized",
        dish="Плов",
        grams=320.0,
        kcal_min=540,
        kcal_max=640,
        protein_g=Decimal("18.5"),
        fat_g=Decimal("14.0"),
        carbs_g=Decimal("70.25"),
        alcohol_g=None,
        confidence=Decimal("0.85"),
        model="gemini-3.5-flash-lite",
        photo_retained=False,
    )
    base.update(over)
    return ExportItem(**base)


class CsvSchemaTests(unittest.TestCase):
    def test_header_is_schema(self):
        text = build_meals_csv([])
        self.assertEqual(text.splitlines()[0], ",".join(CSV_COLUMNS))

    def test_empty_export_is_header_only(self):
        text = build_meals_csv([])
        self.assertEqual(text, ",".join(CSV_COLUMNS) + "\n")

    def test_row_has_all_columns(self):
        self.assertEqual(len(item_row(make_item())), len(CSV_COLUMNS))

    def test_lf_line_endings(self):
        text = build_meals_csv([make_item(), make_item(meal_id=8)])
        self.assertNotIn("\r\n", text)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text.count("\n"), 3)   # заголовок + две строки

    def test_numbers_without_exponent_and_no_precision_loss(self):
        text = build_meals_csv([make_item(grams=0.005,
                                          confidence=Decimal("0.9"))])
        rows = list(csv.reader(io.StringIO(text)))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["grams"], "0.005")
        self.assertEqual(values["confidence"], "0.9")
        self.assertNotIn("e", values["grams"].lower())

    def test_kcal_mid_is_mean(self):
        rows = list(csv.reader(io.StringIO(
            build_meals_csv([make_item(kcal_min=540, kcal_max=640)]))))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["kcal_mid"], "590")

    def test_missing_values_are_empty_cells(self):
        rows = list(csv.reader(io.StringIO(
            build_meals_csv([make_item(kcal_min=None, kcal_max=None,
                                       protein_g=None)]))))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["kcal_min"], "")
        self.assertEqual(values["kcal_max"], "")
        self.assertEqual(values["kcal_mid"], "")
        self.assertEqual(values["protein_g"], "")

    def test_escaping_quote_comma_newline(self):
        rows = list(csv.reader(io.StringIO(build_meals_csv(
            [make_item(dish='Суп "особый", с луком\nи зеленью')]))))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["dish"], 'Суп "особый", с луком\nи зеленью')

    def test_photo_retained_is_readable_flag(self):
        rows = list(csv.reader(io.StringIO(build_meals_csv(
            [make_item(photo_retained=True)]))))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["photo_retained"], "yes")
        rows = list(csv.reader(io.StringIO(build_meals_csv(
            [make_item(photo_retained=False)]))))
        values = dict(zip(CSV_COLUMNS, rows[1], strict=True))
        self.assertEqual(values["photo_retained"], "no")


class WeightsCsvTests(unittest.TestCase):
    def test_header_and_rows(self):
        text = build_weights_csv([
            {"day": "2026-11-05", "kg": Decimal("82.4"),
             "measured_at_utc": EATEN.isoformat(), "source": "weight"},
        ])
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0], ["day", "kg", "measured_at_utc", "source"])
        self.assertEqual(rows[1][0], "2026-11-05")
        self.assertEqual(rows[1][1], "82.4")

    def test_empty_is_header_only(self):
        self.assertEqual(build_weights_csv([]),
                         "day,kg,measured_at_utc,source\n")


class JsonExportTests(unittest.TestCase):
    def payload(self) -> dict:
        return {
            "generated_at": datetime(2026, 11, 10, 3, 0,
                                     tzinfo=UTC),
            "profile": {"user_id": 42, "weight_kg": Decimal("82.4"),
                        "tariff_until": None, "lang": "ru"},
            "meals": [{"id": 1, "kcal_min": 540,
                       "protein_g": Decimal("18.5"),
                       "eaten_at_utc": EATEN,
                       "items": [{"dish": "Плов",
                                  "grams": Decimal("180")}]}],
            "weights": [{"day": "2026-11-05", "kg": Decimal("82.4"),
                         "measured_at_utc": EATEN}],
        }

    def test_json_is_parseable_and_decimal_free(self):
        raw = build_export_json(self.payload())
        data = json.loads(raw)
        self.assertNotIn("Decimal", raw)
        self.assertEqual(data["profile"]["weight_kg"], 82.4)
        self.assertEqual(data["meals"][0]["protein_g"], 18.5)
        self.assertEqual(data["meals"][0]["items"][0]["grams"], 180.0)

    def test_datetimes_become_utc_iso(self):
        data = json.loads(build_export_json(self.payload()))
        self.assertEqual(data["generated_at"], "2026-11-10T03:00:00+00:00")
        self.assertEqual(data["meals"][0]["eaten_at_utc"],
                         "2026-11-05T09:30:00+00:00")

    def test_naive_datetime_treated_as_utc(self):
        data = json.loads(build_export_json(
            {"stamp": datetime(2026, 11, 10, 3, 0)}))
        self.assertEqual(data["stamp"], "2026-11-10T03:00:00+00:00")

    def test_russian_text_survives(self):
        data = json.loads(build_export_json(self.payload()))
        self.assertEqual(data["meals"][0]["items"][0]["dish"], "Плов")

    def test_none_survives(self):
        data = json.loads(build_export_json(self.payload()))
        self.assertIsNone(data["profile"]["tariff_until"])


class FilenameTests(unittest.TestCase):
    def test_filename_is_deterministic(self):
        stamp = datetime(2026, 11, 10, 3, 5, tzinfo=UTC)
        self.assertEqual(export_filename("csv", stamp),
                         "calsnap-export-20261110-030500.csv")
        self.assertEqual(export_filename("json", stamp),
                         "calsnap-export-20261110-030500.json")

    def test_summary_counts(self):
        summary = export_summary({"meals": [1, 2, 3], "items": [1, 2],
                                  "weights": []})
        self.assertEqual(summary, {"meals": 3, "items": 2, "weights": 0})


if __name__ == "__main__":
    unittest.main()
