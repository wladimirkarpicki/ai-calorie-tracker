"""Тесты штрихкодов: OFF-разбор, нормализация, макросы на вес."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from calsnap.core.barcode import (  # noqa: E402
    BarcodeLookup,
    Product,
    normalize_barcode,
    parse_off_product,
    product_kcal,
    product_macros,
)


OFF_PAYLOAD = {
    "product": {
        "product_name": "Молоко 3,2%",
        "brands": "Простокватино",
        "nutriments": {
            "energy-kcal_100g": 60,
            "proteins_100g": 2.9,
            "fat_100g": 3.2,
            "carbohydrates_100g": 4.7,
        },
    }
}


class BarcodeTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_barcode("460 070 557 0031"), "4600705570031")
        self.assertEqual(normalize_barcode("01234567"), "01234567")

    def test_normalize_rejects_short(self):
        with self.assertRaises(ValueError):
            normalize_barcode("12345")

    def test_parse_off_product(self):
        product = parse_off_product("4600705570031", OFF_PAYLOAD)
        self.assertIsNotNone(product)
        self.assertEqual(product.name, "Молоко 3,2%")
        self.assertEqual(product.kcal_100g, 60)
        self.assertEqual(product.source, "off")

    def test_parse_off_product_energy_joules(self):
        payload = {"product": {"product_name": "Сок",
                               "nutriments": {"energy_100g": 200,
                                              "proteins_100g": 0.4,
                                              "fat_100g": 0,
                                              "carbohydrates_100g": 10}}}
        product = parse_off_product("1111111111116", payload)
        self.assertIsNotNone(product)
        self.assertAlmostEqual(product.kcal_100g, 47.8, delta=1)

    def test_parse_off_product_empty(self):
        self.assertIsNone(parse_off_product("1", {"product": {}}))

    def test_product_macros_on_250g(self):
        product = parse_off_product("4600705570031", OFF_PAYLOAD)
        macros = product_macros(product, 250)
        self.assertAlmostEqual(macros.protein_g, 7.25)
        self.assertAlmostEqual(macros.fat_g, 8.0)
        self.assertAlmostEqual(macros.carbs_g, 11.75)
        self.assertEqual(macros.alcohol_g, 0)
        self.assertAlmostEqual(product_kcal(product, 250), 150)

    def test_lookup_off_hit(self):
        lookup = BarcodeLookup(
            http_get=lambda url, headers: OFF_PAYLOAD)
        product = lookup.lookup("4600705570031")
        self.assertIsNotNone(product)
        self.assertEqual(product.source, "off")

    def test_lookup_falls_back_to_perekus(self):
        calls = []

        def http_get(url, headers):
            calls.append(url)
            if "openfoodfacts" in url:
                return {"product": {}}          # нет данных
            return {"kcal": 300, "protein": 12, "fat": 5, "carbs": 50,
                    "name": "Йогурт", "brand": "Активия", "grams": 150}

        lookup = BarcodeLookup(perekus_api_key="test-key", http_get=http_get)
        product = lookup.lookup("1111111111116")
        self.assertIsNotNone(product)
        self.assertEqual(product.source, "perekus")
        self.assertEqual(calls[0].split("/")[2], "world.openfoodfacts.org")

    def test_lookup_without_key_returns_none(self):
        lookup = BarcodeLookup(http_get=lambda url, headers: {"product": {}})
        self.assertIsNone(lookup.lookup("1111111111116"))


if __name__ == "__main__":
    unittest.main()
