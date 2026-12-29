import json
import os
from dataclasses import asdict
from datetime import date, datetime
from typing import List, Optional

from models.promo_code import PromoCode
from services.journey_service import money, result_method

DATE_FORMAT = "%d-%m-%Y"
DISCOUNT_TYPES = {"percentage", "fixed"}


class PromoService:
    """Check and redeem promotional codes."""

    def __init__(self, store_path: str = "data/promo_codes.json"):
        self.store_path = store_path

    def _load_codes(self) -> List[PromoCode]:
        """Load all promo codes from the JSON store (dates are DD-MM-YYYY)."""
        if not os.path.isfile(self.store_path):
            return []

        with open(self.store_path, "r", encoding="utf-8") as file:
            try:
                data = json.load(file)
            except json.JSONDecodeError:
                raise ValueError("Promo code store contains invalid JSON.") from None

        if not isinstance(data, list):
            raise ValueError("Promo code store format is invalid.")

        codes = []
        for record in data:
            try:
                promo = PromoCode(**{
                    **record,
                    "expiry_date": datetime.strptime(record["expiry_date"], DATE_FORMAT).date(),
                })
                value = money(promo.discount_value)
                money(promo.minimum_spend)
                valid = (
                    isinstance(promo.code, str)
                    and promo.discount_type in DISCOUNT_TYPES
                    and value > 0
                    and (promo.discount_type == "fixed" or value <= 100)
                    and isinstance(promo.used_by, list)
                )
            except (KeyError, TypeError, ValueError):
                valid = False
            if not valid:
                raise ValueError("Promo code store contains an invalid code.")
            codes.append(promo)

        return codes

    def _save_codes(self, codes: List[PromoCode]) -> None:
        """Write all promo codes to the JSON store."""
        records = [
            {**asdict(promo), "expiry_date": promo.expiry_date.strftime(DATE_FORMAT)}
            for promo in codes
        ]
        parent_dir = os.path.dirname(self.store_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(records, file, indent=2)

    @staticmethod
    def _find_usable_code(
            codes: List[PromoCode],
            code: str,
            user_id: str,
            total_price: float,
            today: Optional[date],
    ) -> PromoCode:
        """Find a code this user can spend on this price, or raise the reason not."""
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("User ID is required.")
        total = money(total_price)

        cleaned_code = code.strip().upper() if isinstance(code, str) else ""
        promo = next((p for p in codes if p.code.strip().upper() == cleaned_code), None)
        if not cleaned_code or promo is None:
            raise ValueError("Unknown promo code.")

        current_date = today if today is not None else date.today()
        if current_date > promo.expiry_date:
            raise ValueError("This promo code has expired.")
        if not promo.is_valid(current_date):
            raise ValueError("This promo code is no longer available.")
        if user_id.strip() in promo.used_by:
            raise ValueError("You have already used this promo code.")
        if total < money(promo.minimum_spend):
            raise ValueError(f"A minimum spend of £{promo.minimum_spend:.2f} is required.")
        return promo

    @staticmethod
    def _price_details(promo: PromoCode, total_price: float) -> dict:
        total = money(total_price)
        discount = money(promo.calculate_discount(float(total)))
        return {
            "code": promo.code,
            "discount": float(discount),
            "total_price": float(total - discount),
        }

    @result_method
    def check_promo_code(
            self,
            code: str,
            user_id: str,
            total_price: float,
            today: Optional[date] = None,
    ) -> dict:
        """Show the discounted price without using up the code."""
        promo = self._find_usable_code(self._load_codes(), code, user_id, total_price, today)
        return self._price_details(promo, total_price)

    @result_method
    def redeem_promo_code(
            self,
            code: str,
            user_id: str,
            total_price: float,
            today: Optional[date] = None,
    ) -> dict:
        """Apply the discount and record that this user has used the code."""
        codes = self._load_codes()
        promo = self._find_usable_code(codes, code, user_id, total_price, today)
        promo.use_code(user_id.strip())
        self._save_codes(codes)
        return self._price_details(promo, total_price)
