"""Keyword patterns that identify sales and financial requests."""
import re

SALES_PATTERNS = (
    r"\b(sales?|transactions?)\b",
    r"\b(best|top|slow|poor)[ -]selling\b",
    r"\b(revenue|profit|expenses?|business report|daily report)\b",
    r"\b(record|add|log)\s+(a\s+)?(sale|expense)\b",
    r"\bhow much did (i|we) sell\b",
)


def matches_sales_request(text: str) -> bool:
    """Return whether text contains a clear sales/finance intent."""
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in SALES_PATTERNS)
