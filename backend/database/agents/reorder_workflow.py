"""Collaborative sales/inventory workflow for reviewable reorder drafts."""
import os
from datetime import date, timedelta
from typing import Any, Callable

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph

from .reorder_logic import build_reorder_plan


class ReorderState(MessagesState):
    """Shared evidence exchanged between inventory, sales, and decision agents."""

    inventory_snapshot: list[dict[str, Any]]
    sales_history: list[dict[str, Any]]
    sales_start: str
    sales_end: str
    reorder_plan: dict[str, Any]


def _default_inventory_reader():
    from .. import tools as db

    return db.get_all_products()


def _default_sales_reader(start_date: date, end_date: date):
    from .. import tools as db

    return db.get_sales_by_date_range(start_date, end_date)


def _format_reorder_plan(plan, sales_start: str, sales_end: str) -> str:
    """Format a human-reviewable draft; never execute a supplier purchase."""
    lines = plan["lines"]
    policy = (
        f"Policy: observed sales from {sales_start} through {sales_end} "
        f"({plan['sales_window_days']} calendar days); target stock is the rounded-up "
        f"average daily sales multiplied by {plan['target_cover_days']} days of cover. "
        "No lead time, safety stock, or unobserved demand is assumed."
    )
    if not lines:
        return (
            "No purchase-order draft is recommended by the current policy. "
            f"{policy} {plan['products_without_sales']} product(s) had no positive "
            "sales in the selected period and were excluded."
        )

    table_rows = [
        "| Product | Stock | Units sold | Suggested order | Supplier ID | Est. cost |",
        "|---|---:|---:|---:|---|---:|",
    ]
    known_cost_total = 0.0
    has_missing_cost = False
    for line in lines:
        cost = line["estimated_line_cost"]
        if cost is None:
            cost_text = "Unavailable"
            has_missing_cost = True
        else:
            cost_text = f"₹{cost:,.2f}"
            known_cost_total += cost
        supplier_id = line["supplier_id"] or "Not assigned"
        table_rows.append(
            f"| {line['product_name']} | {line['current_stock']} | {line['units_sold']} | "
            f"{line['order_quantity']} | {supplier_id} | {cost_text} |"
        )

    total_text = f"Known line costs total ₹{known_cost_total:,.2f}."
    if has_missing_cost:
        total_text += " Some purchase prices are missing, so this is not a complete order total."
    return (
        "## Draft purchase order — review required\n\n"
        + "\n".join(table_rows)
        + f"\n\n{total_text}\n\n{policy}\n\n"
        + "This is a recommendation only; no order was sent and no inventory was changed."
    )


def create_reorder_workflow(
    inventory_reader: Callable[[], list[dict[str, Any]]] | None = None,
    sales_reader: Callable[[date, date], list[dict[str, Any]]] | None = None,
    sales_window_days: int | None = None,
    target_cover_days: int | None = None,
):
    """Create parallel domain specialists followed by a deterministic decision agent."""
    inventory_reader = inventory_reader or _default_inventory_reader
    sales_reader = sales_reader or _default_sales_reader
    window_days = (
        sales_window_days
        if sales_window_days is not None
        else int(os.getenv("RESTOCK_SALES_WINDOW_DAYS", "30"))
    )
    cover_days = (
        target_cover_days
        if target_cover_days is not None
        else int(os.getenv("RESTOCK_TARGET_COVER_DAYS", "14"))
    )
    if window_days < 1 or cover_days < 1:
        raise ValueError("Restock window and target cover settings must be positive days.")

    def inventory_agent(_state: ReorderState):
        return {"inventory_snapshot": inventory_reader()}

    def sales_agent(_state: ReorderState):
        end_date = date.today()
        start_date = end_date - timedelta(days=window_days - 1)
        return {
            "sales_history": sales_reader(start_date, end_date),
            "sales_start": start_date.isoformat(),
            "sales_end": end_date.isoformat(),
        }

    def decision_agent(state: ReorderState):
        plan = build_reorder_plan(
            state.get("inventory_snapshot", []),
            state.get("sales_history", []),
            window_days,
            cover_days,
        )
        answer = _format_reorder_plan(plan, state["sales_start"], state["sales_end"])
        return {"reorder_plan": plan, "messages": [AIMessage(content=answer)]}

    builder = StateGraph(ReorderState)
    builder.add_node("inventory_agent", inventory_agent)
    builder.add_node("sales_agent", sales_agent)
    builder.add_node("decision_agent", decision_agent)
    builder.add_edge(START, "inventory_agent")
    builder.add_edge(START, "sales_agent")
    builder.add_edge("inventory_agent", "decision_agent")
    builder.add_edge("sales_agent", "decision_agent")
    builder.add_edge("decision_agent", END)
    return builder.compile()
