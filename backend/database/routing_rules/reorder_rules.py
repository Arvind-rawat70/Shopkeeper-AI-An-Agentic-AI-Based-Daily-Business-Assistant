"""Keyword patterns that identify restock and reorder requests."""
import re

REORDER_PATTERNS = (
    r"\b(reorder|restock|replenish|purchase order)\b",
    r"\b(create|prepare|draft|make)\b.{0,30}\b(purchase )?orders?\b",
    r"\b(what|which|how much).{0,40}\b(order|buy|purchase)\b",
    r"\b(what|which).{0,40}\b(should i|do i need to)\s+(buy|order|reorder|restock)\b",
)


def matches_reorder_request(text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in REORDER_PATTERNS)
