"""Keyword patterns for general product and business recommendations."""
import re

RECOMMENDATION_PATTERNS = (
    r"\b(recommend|recommendation|suggest|suggestion)\b",
    r"\b(promote|promotion|advertise|campaign|discount)\b",
    r"\b(upsell|cross.sell|bundle|pair|combination)\b",
    r"\b(grow sales|improve sales|increase revenue|business advice)\b",
    r"\b(increase|raise|boost|grow)\b.{0,50}\b(average (customer )?(bill|basket|transaction|order value)|basket size|customer spend)\b",
    r"\b(which products).{0,30}\b(popular|fast moving|best sellers)\b",
)


def matches_recommendation_request(text: str) -> bool:
    """Return whether text asks for general recommendations or promotions."""
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in RECOMMENDATION_PATTERNS)
