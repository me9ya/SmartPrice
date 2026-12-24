import csv
import unittest
from pathlib import Path

from db.catalog_data import SPECS
from db.models import Product, ProductSpec
from db.seed import SEED_PRODUCTS
from services.catalog_service import product_specs


class TestCatalogData(unittest.TestCase):
    def test_coverage(self):
        names = [row[0] for row in SEED_PRODUCTS]
        self.assertEqual(len(names), len(set(names)))
        for path in (Path(__file__).resolve().parents[1] / "demo").glob("*.csv"):
            with path.open(encoding="utf-8-sig", newline="") as stream:
                names.extend(row["product"] for row in csv.DictReader(stream, delimiter=";"))
        for name in names:
            with self.subTest(name=name):
                self.assertGreaterEqual(len(SPECS[name]), 7)
                self.assertTrue(all(value.strip() for value in SPECS[name].values()))

    def test_feed_overrides_defaults_for_one_product(self):
        product = Product(name="iPhone 16", specs=[ProductSpec(label="Память, ГБ", value="512")])
        self.assertEqual(product_specs(product)["Память, ГБ"], "512")
        self.assertEqual(product_specs(Product(name="iPhone 16"))["Память, ГБ"], "128")
