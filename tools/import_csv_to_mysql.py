import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from backend.database.tools import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def numeric_id(value):
    if pd.isna(value):
        return None
    digits = "".join(char for char in str(value) if char.isdigit())
    return int(digits) if digits else None


def import_inventory(connection):
    df = pd.read_csv(DATA_DIR / "inventory.csv")

    for _, row in df.iterrows():
        supplier_id = numeric_id(row["supplier_id"])
        if supplier_id is not None:
            connection.execute(
                text("""
                    INSERT INTO suppliers (supplier_id, name)
                    VALUES (:supplier_id, :name)
                    ON DUPLICATE KEY UPDATE name = VALUES(name)
                """),
                {
                    "supplier_id": supplier_id,
                    "name": f"Supplier {supplier_id}",
                },
            )

        connection.execute(
            text("""
                INSERT INTO products
                    (product_id, name, category, purchase_price,
                     selling_price, stock_quantity, supplier_id)
                VALUES
                    (:product_id, :name, :category, :purchase_price,
                     :selling_price, :stock_quantity, :supplier_id)
                ON DUPLICATE KEY UPDATE
                    name = VALUES(name),
                    category = VALUES(category),
                    purchase_price = VALUES(purchase_price),
                    selling_price = VALUES(selling_price),
                    stock_quantity = VALUES(stock_quantity),
                    supplier_id = VALUES(supplier_id)
            """),
            {
                "product_id": numeric_id(row["product_id"]),
                "name": str(row["product_name"]),
                "category": str(row["category"]),
                "purchase_price": float(row["unit_cost"]),
                "selling_price": float(row["selling_price"]),
                "stock_quantity": int(row["current_stock"]),
                "supplier_id": supplier_id,
            },
        )

    return len(df)


def import_sales(connection, replace):
    df = pd.read_csv(DATA_DIR / "sales.csv")
    if replace:
        connection.execute(text("DELETE FROM sales"))

    imported = 0
    for _, row in df.iterrows():
        product_id = numeric_id(row["product_id"])
        if product_id is None:
            continue

        quantity = int(row["quantity_sold"])
        sale_price = float(row["unit_price"])
        sale_date = pd.to_datetime(row["order_date"], errors="coerce")
        if pd.isna(sale_date):
            continue

        connection.execute(
            text("""
                INSERT INTO sales (product_id, quantity, sale_price, sale_date)
                VALUES (:product_id, :quantity, :sale_price, :sale_date)
            """),
            {
                "product_id": product_id,
                "quantity": quantity,
                "sale_price": sale_price,
                "sale_date": sale_date.to_pydatetime(),
            },
        )
        imported += 1

    return imported


def import_recommendations(connection, replace):
    df = pd.read_csv(DATA_DIR / "recommendations.csv")

    connection.execute(text("""
        CREATE TABLE IF NOT EXISTS recommendations (
            recommendation_id VARCHAR(20) PRIMARY KEY,
            product_or_category VARCHAR(255) NOT NULL,
            category VARCHAR(100),
            total_sales DECIMAL(12,2),
            sales_trend VARCHAR(20),
            recommended_action VARCHAR(20),
            recommendation_reason TEXT,
            generated_date DATE
        )
    """))

    if replace:
        connection.execute(text("DELETE FROM recommendations"))

    for _, row in df.iterrows():
        connection.execute(
            text("""
                INSERT INTO recommendations
                    (recommendation_id, product_or_category, category,
                     total_sales, sales_trend, recommended_action,
                     recommendation_reason, generated_date)
                VALUES
                    (:recommendation_id, :product_or_category, :category,
                     :total_sales, :sales_trend, :recommended_action,
                     :recommendation_reason, :generated_date)
                ON DUPLICATE KEY UPDATE
                    product_or_category = VALUES(product_or_category),
                    category = VALUES(category),
                    total_sales = VALUES(total_sales),
                    sales_trend = VALUES(sales_trend),
                    recommended_action = VALUES(recommended_action),
                    recommendation_reason = VALUES(recommendation_reason),
                    generated_date = VALUES(generated_date)
            """),
            {
                "recommendation_id": str(row["recommendation_id"]),
                "product_or_category": str(row["product_or_category"]),
                "category": str(row["category"]),
                "total_sales": float(row["total_sales"]),
                "sales_trend": str(row["sales_trend"]),
                "recommended_action": str(row["recommended_action"]),
                "recommendation_reason": str(row["recommendation_reason"]),
                "generated_date": pd.to_datetime(row["generated_date"]).to_pydatetime(),
            },
        )

    return len(df)


def main():
    parser = argparse.ArgumentParser(description="Import project CSV files into MySQL")
    parser.add_argument("--replace-sales", action="store_true", help="Delete existing sales before import")
    parser.add_argument("--replace-recommendations", action="store_true", help="Delete existing recommendations before import")
    args = parser.parse_args()

    with engine.begin() as connection:
        inventory_count = import_inventory(connection)
        sales_count = import_sales(connection, args.replace_sales)
        recommendation_count = import_recommendations(connection, args.replace_recommendations)

    print(f"Imported/updated {inventory_count} inventory products")
    print(f"Imported {sales_count} sales rows")
    print(f"Imported/updated {recommendation_count} recommendations")


if __name__ == "__main__":
    main()
