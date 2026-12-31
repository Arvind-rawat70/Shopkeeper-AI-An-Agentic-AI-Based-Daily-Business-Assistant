"""LLM router that dispatches each user turn to one specialist agent."""
import re

from langchain_core.messages import SystemMessage

from ..prompts.router_prompt import ROUTER_PROMPT
from ..routing_rules import classify_request
from .runtime import trim_history


def _heuristic_route(messages) -> str:
    """Conservative fallback used only if the router response is unusable."""
    text = " ".join(
        str(getattr(message, "content", ""))
        for message in messages[-4:]
    ).lower()
    if re.search(r"\b(reorder|restock|replenish|purchase order|what should i buy|how much should i order)\b", text):
        return "reorder"
    if re.search(r"\b(recommend|recommendation|promote|promotion|upsell|cross.sell|bundle)\b", text):
        return "recommendation"
    if re.search(r"\b(stock|inventory|supplier|product|quantity|shelf)\b", text):
        return "inventory"
    return "sales"


def route_to_specialist(llm, messages) -> str:
    """Use local domain rules first, then ask the LLM when the request is unclear."""
    rule_match = classify_request(messages)
    if rule_match:
        return rule_match

    try:
        response = llm.invoke(
            [SystemMessage(content=ROUTER_PROMPT), *trim_history(messages)]
        )
        content = getattr(response, "content", "")
        if isinstance(content, list):
            content = " ".join(
                item.get("text", "") if isinstance(item, dict) else str(item)
                for item in content
            )
        match = re.search(r"\b(sales|inventory|reorder|recommendation)\b", str(content).lower())
        if match:
            return match.group(1)
    except Exception:
        pass
    return _heuristic_route(messages)
