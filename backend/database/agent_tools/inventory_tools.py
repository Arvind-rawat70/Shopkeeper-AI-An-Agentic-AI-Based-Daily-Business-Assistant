"""LangChain tools for inventory lookups and stock management."""
from langchain_core.tools import tool

from .. import tools as db
from ._formatting import as_json


@tool
def get_all_products() -> str:
    """List products with category, prices, and current stock."""
    return as_json(db.get_all_products())


@tool
def get_product_by_name(name: str) -> str:
    """Find product(s) by partial, case-insensitive name."""
    return as_json(db.get_product_by_name(name))


@tool
def get_low_stock_products(threshold: int = 20) -> str:
    """List products whose stock is below the threshold (default 20)."""
    return as_json(db.get_low_stock_products(threshold))


@tool
def update_stock(product_id: int, new_quantity: int) -> str:
    """Set a product's stock to an absolute quantity; requires product_id."""
    rows = db.update_stock(product_id, new_quantity)
    return f"Updated stock for product_id={product_id}. Rows affected: {rows}."


@tool
def get_supplier_for_product(product_id: int) -> str:
    """Get supplier contact details for a product ID."""
    return as_json(db.get_supplier_for_product(product_id))


INVENTORY_TOOLS = [
    get_all_products,
    get_product_by_name,
    get_low_stock_products,
    update_stock,
    get_supplier_for_product,
]
