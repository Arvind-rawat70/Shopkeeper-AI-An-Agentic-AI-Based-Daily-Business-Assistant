"""Coordinating agent that combines specialist sales and inventory evidence."""
from .reorder_workflow import create_reorder_workflow


def create_recommendation_agent(_llm=None):
    """Create a multi-agent reorder planner; all purchase actions stay manual."""
    return create_reorder_workflow()
