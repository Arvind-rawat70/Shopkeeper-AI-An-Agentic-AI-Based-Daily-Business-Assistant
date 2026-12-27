"""Purchase recommendation specialist with read-only inventory/sales tools."""
from ..agent_tools.recommendation_tools import RECOMMENDATION_TOOLS
from ..prompts.recommendation_prompt import RECOMMENDATION_PROMPT
from .runtime import build_tool_agent


def create_recommendation_agent(llm):
    """Create the Recommendation Agent with read-only sales/stock tools."""
    return build_tool_agent(llm, RECOMMENDATION_TOOLS, RECOMMENDATION_PROMPT)
