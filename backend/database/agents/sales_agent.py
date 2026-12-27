"""Sales and financial reporting specialist with sales-only tools."""
from ..agent_tools.sales_tools import SALES_TOOLS
from ..prompts.sales_prompt import SALES_PROMPT
from .runtime import build_tool_agent


def create_sales_agent(llm):
    """Create the Sales Agent graph with only sales and finance tools."""
    return build_tool_agent(llm, SALES_TOOLS, SALES_PROMPT)
