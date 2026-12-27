"""Inventory specialist with stock and supplier tools only."""
from ..agent_tools.inventory_tools import INVENTORY_TOOLS
from ..prompts.inventory_prompt import INVENTORY_PROMPT
from .runtime import build_tool_agent


def create_inventory_agent(llm):
    """Create the Inventory Agent graph with only inventory tools."""
    return build_tool_agent(llm, INVENTORY_TOOLS, INVENTORY_PROMPT)
