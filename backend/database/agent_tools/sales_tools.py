"""LangChain tools for sales transactions and business reporting."""
from datetime import date

from langchain_core.tools import tool

from .. import tools as db
from ._formatting import as_json


@tool
def get_sales_by_date_range(start_date: str, end_date: str) -> str:
    """Get sales records for explicit inclusive dates (YYYY-MM-DD)."""
    return as_json(db.get_sales_by_date_range(date.fromisoformat(start_date), date.fromisoformat(end_date)))


@tool
def get_best_selling_products(start_date: str, end_date: str, limit: int = 5) -> str:
    """Get top-selling products by units sold in an explicit date range."""
    return as_json(db.get_best_selling_products(date.fromisoformat(start_date), date.fromisoformat(end_date), limit))


@tool
def get_slow_moving_products(start_date: str, end_date: str, max_sold: int = 5) -> str:
    """Find slow-moving products in an explicit date range."""
    return as_json(db.get_slow_moving_products(date.fromisoformat(start_date), date.fromisoformat(end_date), max_sold))


@tool
def get_expenses_by_date_range(start_date: str, end_date: str) -> str:
    """Get expenses for explicit inclusive dates (YYYY-MM-DD)."""
    return as_json(db.get_expenses_by_date_range(date.fromisoformat(start_date), date.fromisoformat(end_date)))


@tool
def get_revenue_and_profit(start_date: str, end_date: str) -> str:
    """Calculate revenue, product cost, expenses, and estimated profit for explicit dates."""
    return as_json(db.get_revenue_and_profit(date.fromisoformat(start_date), date.fromisoformat(end_date)))


@tool
def add_sale(product_id: int, quantity: int, sale_price: float, sale_date: str | None = None) -> str:
    """Record a sale; sale_date is optional and must use YYYY-MM-DD."""
    parsed_date = date.fromisoformat(sale_date) if sale_date else None
    rows = db.add_sale(product_id, quantity, sale_price, parsed_date)
    return f"Recorded sale. Rows affected: {rows}."


@tool
def add_expense(description: str, amount: float, expense_date: str | None = None) -> str:
    """Record a business expense; expense_date is optional and must use YYYY-MM-DD."""
    parsed_date = date.fromisoformat(expense_date) if expense_date else None
    rows = db.add_expense(description, amount, parsed_date)
    return f"Recorded expense. Rows affected: {rows}."


SALES_TOOLS = [
    get_sales_by_date_range,
    get_best_selling_products,
    get_slow_moving_products,
    get_expenses_by_date_range,
    get_revenue_and_profit,
    add_sale,
    add_expense,
]
