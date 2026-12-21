from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class PromoCode:
    code: str
    discount_type: str
    discount_value: float
    expiry_date: date
    active: bool = True
    usage_limit: Optional[int] = None
    times_used: int = 0

    def is_valid(self) -> bool:
        """Check whether the promotional code is valid."""
        pass

    def calculate_discount(self, total_price: float) -> float:
        """Calculate the discount applied to a booking."""
        pass

    def use_code(self) -> bool:
        """Record usage of the promotional code."""
        pass