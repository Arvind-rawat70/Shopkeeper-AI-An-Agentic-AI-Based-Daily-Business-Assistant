"""Combine per-domain rules and leave uncertain requests to the LLM router."""
from .inventory_rules import matches_inventory_request
from .recommendation_rules import matches_recommendation_request
from .reorder_rules import matches_reorder_request
from .sales_rules import matches_sales_request


def _latest_user_text(messages) -> str:
    """Extract only the latest user message for deterministic rule matching."""
    for message in reversed(messages):
        message_type = getattr(message, "type", None)
        if message_type == "human" or message.__class__.__name__ == "HumanMessage":
            content = getattr(message, "content", "")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                return " ".join(
                    item.get("text", "") if isinstance(item, dict) else str(item)
                    for item in content
                ).strip()
            return str(content).strip()
        if isinstance(message, (tuple, list)) and len(message) == 2 and message[0] in {"user", "human"}:
            return str(message[1]).strip()
    return ""


def classify_request(messages) -> str | None:
    """Return a specialist for a clear rule match, or None if uncertain.

    Reorder requests take precedence over general recommendations. If separate
    sales and inventory rules both match, leave the
    request to the contextual LLM router rather than choosing arbitrarily.
    """
    text = _latest_user_text(messages)
    if not text:
        return None

    if matches_reorder_request(text):
        return "reorder"

    if matches_recommendation_request(text):
        return "recommendation"

    matches = []
    if matches_sales_request(text):
        matches.append("sales")
    if matches_inventory_request(text):
        matches.append("inventory")

    return matches[0] if len(matches) == 1 else None
