"""Reorder specialist with read-only inventory and sales tools."""
from ..agent_tools.reorder_tools import REORDER_TOOLS
from ..prompts.reorder_prompt import REORDER_PROMPT
from .runtime import build_tool_agent


def create_reorder_agent(llm):
    """Create the Reorder Agent graph with reorder-only tools."""
    return build_tool_agent(llm, REORDER_TOOLS, REORDER_PROMPT)
