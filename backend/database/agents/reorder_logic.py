"""Deterministic reorder policy shared by the collaborating shop agents."""
from math import ceil, isfinite
from typing import Any, Callable


def build_reorder_plan(
    products: list[dict[str, Any]],
    sales: list[dict[str, Any]],
    sales_window_days: int,
    target_cover_days: int,
    supplier_reader: Callable[[int], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Build a reviewable purchase draft from observed sales and stock only."""
    if sales_window_days < 1 or target_cover_days < 1:
        raise ValueError("Sales-window and target-cover days must both be positive.")

    units_sold_by_product: dict[str, int] = {}
    for sale in sales:
        try:
            product_key = str(sale["product_id"])
            quantity = int(sale["quantity"])
        except (KeyError, TypeError, ValueError):
            continue
        if quantity > 0:
            units_sold_by_product[product_key] = (
                units_sold_by_product.get(product_key, 0) + quantity
            )

    lines = []
    products_without_sales = 0
    for product in products:
        try:
            product_key = str(product["product_id"])
            current_stock = int(product["stock_quantity"])
            units_sold = units_sold_by_product.get(product_key, 0)
        except (KeyError, TypeError, ValueError):
            continue

        if current_stock < 0:
            continue
        if units_sold <= 0:
            products_without_sales += 1
            continue

        average_daily_sales = units_sold / sales_window_days
        target_stock = ceil(average_daily_sales * target_cover_days)
        order_quantity = max(0, target_stock - current_stock)
        if order_quantity <= 0:
            continue

        try:
            unit_cost = float(product["purchase_price"])
            if not isfinite(unit_cost) or unit_cost < 0:
                unit_cost = None
        except (KeyError, TypeError, ValueError):
            unit_cost = None

        supplier_name = None
        supplier_contact = None
        if supplier_reader is not None:
            try:
                suppliers = supplier_reader(int(product_key))
                if suppliers:
                    supplier_name = suppliers[0].get("name")
                    supplier_contact = suppliers[0].get("contact")
            except Exception:
                supplier_name = None
                supplier_contact = None

        line = {
            "product_id": product_key,
            "product_name": str(product.get("name") or f"Product {product_key}"),
            "current_stock": current_stock,
            "units_sold": units_sold,
            "average_daily_sales": average_daily_sales,
            "target_stock": target_stock,
            "order_quantity": order_quantity,
            "supplier_id": product.get("supplier_id"),
            "supplier_name": supplier_name,
            "supplier_contact": supplier_contact,
            "unit_cost": unit_cost,
            "estimated_line_cost": order_quantity * unit_cost if unit_cost is not None else None,
        }
        lines.append(line)

    return {
        "lines": sorted(lines, key=lambda line: (-line["units_sold"], line["product_name"].lower())),
        "products_without_sales": products_without_sales,
        "products_considered": len(products),
        "sales_window_days": sales_window_days,
        "target_cover_days": target_cover_days,
    }
