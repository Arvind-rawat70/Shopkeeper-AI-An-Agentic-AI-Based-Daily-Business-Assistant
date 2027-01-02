"""Database-backed, read-only reorder specialist."""
from .reorder_workflow import create_reorder_workflow


def create_reorder_agent(_llm=None):
    """Create a deterministic reorder graph backed only by database readers.

    Reorder recommendations must not depend on model-generated facts or CSV
    files. The workflow retrieves inventory, sales, and supplier data through
    the database module before it calculates and formats a review-only draft.
    """
    return create_reorder_workflow()
