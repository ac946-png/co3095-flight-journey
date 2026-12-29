from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional


@dataclass
class PromoCode:
    code: str
    discount_type: str
    discount_value: float
    expiry_date: date
    active: bool = True
    usage_limit: Optional[int] = None
    times_used: int = 0
    minimum_spend: float = 0.0
    used_by: List[str] = field(default_factory=list)

    def is_valid(self, today: Optional[date] = None) -> bool:
        """Check whether the promotional code is valid (its expiry date included)."""
        current_date = today if today is not None else date.today()
        return (
            self.active
            and current_date <= self.expiry_date
            and (self.usage_limit is None or self.times_used < self.usage_limit)
        )

    def calculate_discount(self, total_price: float) -> float:
        """Calculate the discount applied to a booking, up to its full price."""
        total = Decimal(str(total_price))
        discount = Decimal(str(self.discount_value))
        if self.discount_type == "percentage":
            discount = total * discount / 100
        discount = discount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return float(min(discount, total))

    def use_code(self, user_id: str) -> bool:
        """Record a user's one use of the promotional code."""
        if user_id in self.used_by:
            return False
        self.used_by.append(user_id)
        self.times_used += 1
        return True
