from dataclasses import dataclass

TIER_THRESHOLDS = {
    "Bronze": 0,
    "Silver": 1000,
    "Gold": 5000,
}

MIN_REDEEM_BALANCE = 500


@dataclass
class LoyaltyAccount:
    account_id: str
    user_id: str
    points: int = 0
    tier: str = "Bronze"

    def add_points(self, points: int) -> None:
        """This helps to add points to the loyalty account."""
        if isinstance(points, bool) or not isinstance(points, int) or points < 0:
            raise ValueError("Points must be a non-negative whole number.")
        self.points += points
        self.tier = self.calculate_tier()

    def redeem_points(self, points: int) -> bool:
        """This is to redeem points from the loyalty account."""
        if isinstance(points, bool) or not isinstance(points, int) or points <= 0:
            return False
        if self.points < MIN_REDEEM_BALANCE or points > self.points:
            return False
        self.points -= points
        self.tier = self.calculate_tier()
        return True

    def calculate_tier(self) -> str:
        """This is to determine the loyalty tier based on points."""
        if self.points >= TIER_THRESHOLDS["Gold"]:
            return "Gold"
        if self.points >= TIER_THRESHOLDS["Silver"]:
            return "Silver"
        return "Bronze"