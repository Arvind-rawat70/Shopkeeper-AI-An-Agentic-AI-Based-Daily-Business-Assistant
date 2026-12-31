"""General business recommendation specialist."""
from ..agent_tools.recommendation_tools import RECOMMENDATION_TOOLS
from ..prompts.recommendation_prompt import RECOMMENDATION_PROMPT
from .runtime import build_tool_agent


def create_recommendation_agent(llm):
    """Create a recommendation graph for promotions and general sales guidance."""
    return build_tool_agent(llm, RECOMMENDATION_TOOLS, RECOMMENDATION_PROMPT)
