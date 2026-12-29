import unittest
from decimal import Decimal
from unittest.mock import patch

from services.currency_service import RATES_PER_GBP, CurrencyService


class TestCurrencyService(unittest.TestCase):
    def setUp(self):
        self.currency = CurrencyService()
        # Fixed rates, so that updating the real table does not break the tests
        rates = patch.dict(RATES_PER_GBP, {"EUR": Decimal("1.20"), "USD": Decimal("1.50")})
        rates.start()
        self.addCleanup(rates.stop)

    def test_converts_between_every_pair(self):
        cases = [
            ("GBP", "EUR", 120), ("GBP", "USD", 150),
            ("EUR", "GBP", 83.33), ("EUR", "USD", 125),
            ("USD", "GBP", 66.67), ("USD", "EUR", 80),
        ]
        for source, target, expected in cases:
            with self.subTest(source=source, target=target):
                self.assertEqual(self.currency.convert(100, source, target),
                                 {"success": True, "amount": expected, "currency": target})

    def test_same_currency_is_unchanged(self):
        self.assertEqual(self.currency.convert(49.99, "USD", "USD")["amount"], 49.99)

    def test_codes_ignore_case_and_spaces(self):
        result = self.currency.convert(10, " gbp ", "eur")
        self.assertEqual((result["amount"], result["currency"]), (12, "EUR"))

    def test_rounds_halves_up_to_two_decimal_places(self):
        self.assertEqual(self.currency.convert(0.67, "GBP", "USD")["amount"], 1.01)  # 1.005
        self.assertEqual(self.currency.convert(0, "GBP", "USD")["amount"], 0)

    def test_rejects_unknown_currencies(self):
        for code in ["JPY", "", "£", None, 5]:
            with self.subTest(code=code):
                self.assertIn("Unknown currency", self.currency.convert(10, code, "GBP")["error"])
                self.assertIn("Unknown currency", self.currency.convert(10, "GBP", code)["error"])

    def test_rejects_invalid_amounts(self):
        for amount in [-1, "10", None, True, float("nan"), float("inf")]:
            with self.subTest(amount=amount):
                self.assertFalse(self.currency.convert(amount, "GBP", "EUR")["success"])


if __name__ == "__main__":
    unittest.main()
