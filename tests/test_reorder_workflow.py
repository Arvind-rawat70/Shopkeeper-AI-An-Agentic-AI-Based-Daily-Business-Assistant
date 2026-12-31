import pytest
from langchain_core.messages import HumanMessage

from backend.database.agents.reorder_logic import build_reorder_plan
from backend.database.agents.reorder_workflow import create_reorder_workflow


def test_reorder_plan_uses_sales_velocity_and_target_cover():
    plan = build_reorder_plan(
        products=[
            {
                "product_id": 10,
                "name": "Rice",
                "stock_quantity": 5,
                "purchase_price": 3.5,
                "supplier_id": 8,
            }
        ],
        sales=[{"product_id": 10, "quantity": 30}],
        sales_window_days=30,
        target_cover_days=14,
    )

    line = plan["lines"][0]
    assert line["target_stock"] == 14
    assert line["order_quantity"] == 9
    assert line["estimated_line_cost"] == 31.5
    assert line["supplier_id"] == 8


def test_reorder_plan_includes_available_supplier_details():
    plan = build_reorder_plan(
        products=[
            {
                "product_id": 10,
                "name": "Rice",
                "stock_quantity": 5,
                "purchase_price": 3.5,
                "supplier_id": 8,
            }
        ],
        sales=[{"product_id": 10, "quantity": 30}],
        sales_window_days=30,
        target_cover_days=14,
        supplier_reader=lambda _product_id: [
            {"supplier_id": 8, "name": "Fresh Supply Co", "contact": "9876543210"}
        ],
    )

    line = plan["lines"][0]
    assert line["supplier_name"] == "Fresh Supply Co"
    assert line["supplier_contact"] == "9876543210"


def test_reorder_workflow_uses_requested_month():
    def inventory_reader():
        return [{"product_id": 10, "name": "Rice", "stock_quantity": 5, "purchase_price": 3.5, "supplier_id": 8}]

    def sales_reader(start_date, end_date):
        assert start_date.isoformat() == "2026-08-01"
        assert end_date.isoformat() == "2026-08-31"
        return [{"product_id": 10, "quantity": 31}]

    workflow = create_reorder_workflow(
        inventory_reader=inventory_reader,
        sales_reader=sales_reader,
        supplier_reader=lambda _product_id: [{"name": "Fresh Supply", "contact": "9876543210"}],
    )
    result = workflow.invoke({"messages": [HumanMessage(content="What should I purchase in August 2026?")]})

    assert result["sales_start"] == "2026-08-01"
    assert result["sales_end"] == "2026-08-31"
    assert "Fresh Supply" in result["messages"][-1].content
    assert "9876543210" in result["messages"][-1].content


def test_reorder_plan_skips_products_without_observed_sales():
    plan = build_reorder_plan(
        products=[{"product_id": 10, "name": "Rice", "stock_quantity": 0}],
        sales=[],
        sales_window_days=30,
        target_cover_days=14,
    )

    assert plan["lines"] == []
    assert plan["products_without_sales"] == 1


def test_reorder_plan_rejects_nonpositive_policy_periods():
    with pytest.raises(ValueError, match="must both be positive"):
        build_reorder_plan([], [], sales_window_days=0, target_cover_days=14)


def test_collaborative_workflow_collects_both_domains_and_returns_approval_draft():
    calls = []

    def inventory_reader():
        calls.append("inventory")
        return [
            {
                "product_id": 10,
                "name": "Rice",
                "stock_quantity": 5,
                "purchase_price": 3.5,
                "supplier_id": 8,
            }
        ]

    def sales_reader(start_date, end_date):
        calls.append(("sales", start_date, end_date))
        assert (end_date - start_date).days == 29
        return [{"product_id": 10, "quantity": 30}]

    workflow = create_reorder_workflow(
        inventory_reader=inventory_reader,
        sales_reader=sales_reader,
        supplier_reader=lambda _product_id: [],
        sales_window_days=30,
        target_cover_days=14,
    )
    result = workflow.invoke({"messages": [HumanMessage(content="Prepare a reorder draft")]})
    answer = result["messages"][-1].content

    assert "inventory" in calls
    assert any(call[0] == "sales" for call in calls if isinstance(call, tuple))
    assert "Draft purchase order" in answer
    assert "Rice" in answer
    assert "| 9 |" in answer
    assert "no order was sent" in answer
    assert result["reorder_plan"]["lines"][0]["order_quantity"] == 9