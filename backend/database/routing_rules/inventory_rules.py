"""Keyword patterns that identify inventory and supplier requests."""
import re

INVENTORY_PATTERNS = (
    r"\b(inventory|stock level|stock quantity|current stock|in stock)\b",
    r"\b(low stock|out of stock|stock alert|stock status)\b",
    r"\b(supplier|product details|product information|product lookup)\b",
    r"\b(update|change|set)\s+(the\s+)?(stock|inventory)\b",
    r"\bhow many .* (left|remain|in stock)\b",
)


def matches_inventory_request(text: str) -> bool:
    """Return whether text contains a clear inventory intent."""
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in INVENTORY_PATTERNS)
