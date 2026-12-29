from decimal import Decimal, ROUND_HALF_UP

from services.journey_service import money, result_method

# Fixed example rates: how much 1 GBP is worth in each currency
RATES_PER_GBP = {
    "GBP": Decimal("1"),
    "EUR": Decimal("1.15"),
    "USD": Decimal("1.30"),
}


class CurrencyService:
    """Convert prices between supported currencies."""

    @staticmethod
    def _clean_currency(currency: str) -> str:
        """Return a supported currency code in upper case."""
        code = currency.strip().upper() if isinstance(currency, str) else ""
        if code not in RATES_PER_GBP:
            raise ValueError(f"Unknown currency. Supported: {', '.join(RATES_PER_GBP)}.")
        return code

    @result_method
    def convert(self, amount: float, from_currency: str, to_currency: str) -> dict:
        """Convert an amount between currencies, rounded to 2 decimal places."""
        source = self._clean_currency(from_currency)
        target = self._clean_currency(to_currency)
        money(amount)  # rejects anything that is not a valid price

        # Only the result is rounded, so no accuracy is lost on the way
        converted = Decimal(str(amount)) * RATES_PER_GBP[target] / RATES_PER_GBP[source]
        converted = converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return {"amount": float(converted), "currency": target}
