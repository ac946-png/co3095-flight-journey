import json
import os
import tempfile
import unittest
from datetime import date

from services.promo_service import PromoService

TODAY = date(2027, 1, 10)


def record(code, discount_type="percentage", value=10, **extra):
    return {"code": code, "discount_type": discount_type, "discount_value": value,
            "expiry_date": "31-01-2027", **extra}


class TestPromoService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "promo_codes.json")
        self.promos = PromoService(self.path)
        self.save([
            record("SAVE10"),
            record("FIVER", "fixed", 5),
            record("BIGSPEND", "fixed", 20, minimum_spend=100),
            record("LASTDAY", expiry_date="10-01-2027"),
            record("OLD", expiry_date="09-01-2027"),
            record("OFF", active=False),
            record("ONCE", usage_limit=1),
        ])

    def tearDown(self):
        self.temp_dir.cleanup()

    def save(self, data):
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump(data, file)

    def check(self, code, total=200, user="USR-0001"):
        return self.promos.check_promo_code(code, user, total, today=TODAY)

    def redeem(self, code, total=200, user="USR-0001"):
        return self.promos.redeem_promo_code(code, user, total, today=TODAY)

    def test_percentage_and_fixed_discounts(self):
        self.assertEqual(self.check(" save10 "), {
            "success": True, "code": "SAVE10", "discount": 20.0, "total_price": 180.0})
        self.assertEqual(self.check("FIVER")["total_price"], 195.0)

    def test_percentage_discount_rounds_to_the_penny(self):
        result = self.check("SAVE10", 33.35)  # 3.335
        self.assertEqual((result["discount"], result["total_price"]), (3.34, 30.01))

    def test_discount_cannot_exceed_the_price(self):
        result = self.check("FIVER", 3)
        self.assertEqual((result["discount"], result["total_price"]), (3.0, 0.0))

    def test_one_use_per_user(self):
        self.assertTrue(self.redeem("SAVE10")["success"])
        self.assertIn("already used", self.redeem("save10")["error"])
        self.assertIn("already used", self.check("SAVE10", user=" USR-0001 ")["error"])
        self.assertTrue(self.redeem("SAVE10", user="USR-0002")["success"])
        self.assertTrue(self.redeem("FIVER")["success"])

    def test_redemption_is_saved_and_keeps_other_codes(self):
        self.redeem("SAVE10")
        with open(self.path, encoding="utf-8") as file:
            saved = json.load(file)
        self.assertEqual(len(saved), 7)
        self.assertEqual(saved[0]["used_by"], ["USR-0001"])
        self.assertEqual(saved[0]["times_used"], 1)
        self.assertEqual(saved[0]["expiry_date"], "31-01-2027")
        self.assertIn("already used", PromoService(self.path).check_promo_code(
            "SAVE10", "USR-0001", 200, today=TODAY)["error"])

    def test_checking_does_not_use_up_the_code(self):
        self.check("SAVE10")
        self.assertTrue(self.redeem("SAVE10")["success"])

    def test_failed_redemption_does_not_use_up_the_code(self):
        self.assertFalse(self.redeem("BIGSPEND", 50)["success"])
        self.assertTrue(self.redeem("BIGSPEND", 150)["success"])

    def test_rejects_expired_codes(self):
        self.assertTrue(self.check("LASTDAY")["success"])
        self.assertIn("expired", self.check("OLD")["error"])

    def test_rejects_unknown_codes(self):
        for code in ["NOPE", "", None, 10]:
            with self.subTest(code=code):
                self.assertIn("Unknown", self.check(code)["error"])
        os.remove(self.path)
        self.assertIn("Unknown", self.check("SAVE10")["error"])

    def test_minimum_spend_boundary(self):
        self.assertIn("£100.00", self.check("BIGSPEND", 99.99)["error"])
        self.assertEqual(self.check("BIGSPEND", 100)["total_price"], 80.0)

    def test_rejects_inactive_and_fully_used_codes(self):
        self.assertIn("no longer available", self.check("OFF")["error"])
        self.assertTrue(self.redeem("ONCE")["success"])
        self.assertIn("no longer available", self.redeem("ONCE", user="USR-0002")["error"])

    def test_rejects_invalid_user_or_price(self):
        self.assertIn("User ID", self.check("SAVE10", user=" ")["error"])
        for total in [-1, "200", float("nan"), None]:
            with self.subTest(total=total):
                self.assertIn("Price", self.check("SAVE10", total)["error"])

    def test_rejects_corrupt_store(self):
        for data in [{}, ["x"], [{"code": "X"}], [record("X", "bogus")], [record("X", value=0)],
                     [record("X", value=101)], [record("X", expiry_date="2027-01-31")],
                     [record("X", minimum_spend=-1)]]:
            with self.subTest(data=data):
                self.save(data)
                self.assertIn("store", self.check("X")["error"])
        with open(self.path, "w", encoding="utf-8") as file:
            file.write("{not json")
        self.assertIn("invalid JSON", self.check("X")["error"])


if __name__ == "__main__":
    unittest.main()
