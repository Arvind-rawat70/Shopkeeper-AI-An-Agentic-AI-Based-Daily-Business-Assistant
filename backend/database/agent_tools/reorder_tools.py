"""Read-only LangChain tools for reorder planning."""
from datetime import date

from langchain_core.tools import tool

from .. import tools as db
from ..agents.reorder_logic import build_reorder_plan
from ._formatting import as_json


@tool
def get_inventory_for_reorder() -> str:
    """Get all products, current stock, purchase prices, and supplier IDs."""
    return as_json(db.get_all_products())


@tool
def get_sales_for_reorder(start_date: str, end_date: str) -> str:
    """Get inclusive sales records for reorder analysis using YYYY-MM-DD dates."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    return as_json(db.get_sales_by_date_range(start, end))


@tool
def prepare_reorder_draft(
    start_date: str,
    end_date: str,
    sales_window_days: int = 30,
    target_cover_days: int = 14,
) -> str:
    """Build an exact reorder draft from database inventory and sales evidence."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    products = db.get_all_products()
    sales = db.get_sales_by_date_range(start, end)
    plan = build_reorder_plan(
        products,
        sales,
        sales_window_days=sales_window_days,
        target_cover_days=target_cover_days,
        supplier_reader=db.get_supplier_for_product,
    )
    plan["sales_start"] = start.isoformat()
    plan["sales_end"] = end.isoformat()
    return as_json(plan)


@tool
def get_supplier_for_reorder(product_id: int) -> str:
    """Get supplier details for a product being considered for reorder."""
    return as_json(db.get_supplier_for_product(product_id))


REORDER_TOOLS = [
    get_inventory_for_reorder,
    get_sales_for_reorder,
    prepare_reorder_draft,
    get_supplier_for_reorder,
]
