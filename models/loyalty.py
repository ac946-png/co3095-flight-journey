from dataclasses import dataclass


@dataclass
class LoyaltyAccount:
    account_id: str
    user_id: str
    points: int = 0
    tier: str = "Bronze"

    def add_points(self, points: int) -> None:
        """Add points to the loyalty account."""
        pass

    def redeem_points(self, points: int) -> bool:
        """Redeem points from the loyalty account."""
        pass

    def calculate_tier(self) -> str:
        """Determine the loyalty tier based on points."""
        pass