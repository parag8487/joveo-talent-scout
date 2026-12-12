"""Fixed exchange rates, so the same ads always give the same brief."""

RATES_SOURCE = "ECB reference rates, 11 December 2026"

# Units of each currency that one US dollar buys.
PER_USD = {
    "AUD": 1.5306,
    "BRL": 5.7373,
    "CAD": 1.4348,
    "CHF": 0.85924,
    "EUR": 0.92421,
    "GBP": 0.77177,
    "INR": 92.42,
    "MXN": 19.9094,
    "NZD": 1.8544,
    "PLN": 4.1289,
    "SGD": 1.2961,
    "USD": 1.0,
    "ZAR": 17.473,
}


def convert(amount: float, source: str, target: str) -> float:
    return amount if source == target else amount / PER_USD[source] * PER_USD[target]
