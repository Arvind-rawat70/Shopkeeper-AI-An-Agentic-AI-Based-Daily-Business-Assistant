"""Keyword patterns that identify purchase and restock recommendations."""
import re

RECOMMENDATION_PATTERNS = (
    r"\b(recommend|recommendation|suggest|suggestion)\b",
    r"\b(reorder|restock|replenish|purchase order)\b",
    r"\b(create|prepare|draft|make)\b.{0,30}\b(purchase )?orders?\b",
    r"\b(what|which|how much).{0,40}\b(order|buy|purchase)\b",
    r"\b(what|which).{0,40}\b(should i|do i need to)\s+(buy|order|reorder|restock)\b",
    r"\b(demand forecast|forecast demand|demand outlook)\b",
)


def matches_recommendation_request(text: str) -> bool:
    """Return whether text contains a clear purchasing/recommendation intent."""
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in RECOMMENDATION_PATTERNS)
