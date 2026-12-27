"""Read-only LangChain tools for purchase and restock analysis."""
from datetime import date

from langchain_core.tools import tool

from .. import tools as db
from ._formatting import as_json


@tool
def get_inventory_for_recommendation() -> str:
    """Get all products and their current stock for reorder analysis."""
    return as_json(db.get_all_products())


@tool
def get_low_stock_for_recommendation(threshold: int = 20) -> str:
    """Get products below a stock threshold for reorder prioritization."""
    return as_json(db.get_low_stock_products(threshold))


@tool
def get_recent_sales_for_recommendation(start_date: str, end_date: str) -> str:
    """Get sales records for an explicit inclusive date range (YYYY-MM-DD)."""
    return as_json(db.get_sales_by_date_range(date.fromisoformat(start_date), date.fromisoformat(end_date)))


@tool
def get_top_sellers_for_recommendation(start_date: str, end_date: str, limit: int = 10) -> str:
    """Get top-selling items by quantity for an explicit date range."""
    return as_json(db.get_best_selling_products(date.fromisoformat(start_date), date.fromisoformat(end_date), limit))


@tool
def get_supplier_for_recommendation(product_id: int) -> str:
    """Get supplier details for a product ID when planning a reorder."""
    return as_json(db.get_supplier_for_product(product_id))


RECOMMENDATION_TOOLS = [
    get_inventory_for_recommendation,
    get_low_stock_for_recommendation,
    get_recent_sales_for_recommendation,
    get_top_sellers_for_recommendation,
    get_supplier_for_recommendation,
]
