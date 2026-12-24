import unittest

from scrapers.price_extractor import extract_price_from_html, parse_price_value
from services.catalog_service import price_summary


class TestPrices(unittest.TestCase):
    def test_tenge(self):
        for raw in ("199 990.00 ₸", "199\u00a0990,00 KZT", "199990", 199990):
            self.assertEqual(parse_price_value(raw), 199990)
        self.assertEqual(parse_price_value("579 990.00 ₸"), 579990)

    def test_invalid(self):
        for raw in ("999 USD", "-199990", "999 / 2000", True, "nan", float("inf")):
            self.assertIsNone(parse_price_value(raw))

    def test_unavailable(self):
        for prop in ('"priceCurrency":"USD"', '"availability":"https://schema.org/OutOfStock"'):
            page = '<script type="application/ld+json">{"@type":"Offer","price":999,' + prop + '}</script>123 000 ₸'
            self.assertFalse(extract_price_from_html(page).ok)

    def test_history(self):
        self.assertIn("10.0%", price_summary(900, [("01.01", 1100), ("02.01", 900)]))
        self.assertIn("два дня", price_summary(900, []))
