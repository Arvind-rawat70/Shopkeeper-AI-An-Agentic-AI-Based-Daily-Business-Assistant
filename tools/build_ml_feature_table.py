"""Build a model-ready feature table from the existing MySQL business tables.

This script creates and fills a dedicated table called `ml_feature_table` that
matches the feature engineering used by the forecast model. It reads from the
existing `products` and `sales` tables, aggregates weekly sales per product,
and adds lag / rolling / price / calendar features needed by the API.

Usage:
    python tools/build_ml_feature_table.py

Then set these environment variables before running the API:
    FORECAST_HISTORY_TABLE=ml_feature_table
    FORECAST_HISTORY_ITEM_ID_COL=item_id
    FORECAST_HISTORY_WEEK_COL=week
    FORECAST_HISTORY_SALES_COL=sales
    FORECAST_HISTORY_PRICE_COL=sell_price
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("PYTHONPATH", str(PROJECT_ROOT))

from database.database import engine  # noqa: E402


TABLE_NAME = "ml_feature_table"


def _ensure_ml_table() -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    item_id VARCHAR(100) NOT NULL,
                    product_id INT NOT NULL,
                    week DATE NOT NULL,
                    sales DECIMAL(12,2) NULL,
                    sell_price DECIMAL(12,2) NULL,
                    lag_1 DECIMAL(12,2) NULL,
                    lag_2 DECIMAL(12,2) NULL,
                    lag_4 DECIMAL(12,2) NULL,
                    lag_8 DECIMAL(12,2) NULL,
                    rolling_mean_4 DECIMAL(12,2) NULL,
                    rolling_std_4 DECIMAL(12,2) NULL,
                    rolling_mean_8 DECIMAL(12,2) NULL,
                    rolling_std_8 DECIMAL(12,2) NULL,
                    month INT NULL,
                    week_of_year INT NULL,
                    year INT NULL,
                    price_change DECIMAL(12,2) NULL,
                    price_lag_1 DECIMAL(12,2) NULL,
                    PRIMARY KEY (product_id, week)
                )
                """
            )
        )


def _build_ml_dataframe() -> pd.DataFrame:
    sales_sql = """
        SELECT s.product_id, s.quantity, s.sale_price, s.sale_date
        FROM sales s
        WHERE s.sale_date IS NOT NULL
        ORDER BY s.product_id, s.sale_date
    """
    sales_df = pd.read_sql(sales_sql, engine)

    if sales_df.empty:
        raise ValueError("No sales rows found in the sales table. Add sales before building the ML table.")

    sales_df = sales_df.copy()
    sales_df["sale_date"] = pd.to_datetime(sales_df["sale_date"])
    sales_df["week"] = sales_df["sale_date"].dt.to_period("W").apply(lambda x: x.start_time)

    weekly_df = (
        sales_df.groupby(["product_id", "week"], as_index=False)
        .agg(
            sales=("quantity", "sum"),
            sell_price=("sale_price", "mean"),
        )
        .sort_values(["product_id", "week"])
        .reset_index(drop=True)
    )

    if weekly_df.empty:
        raise ValueError("No weekly sales aggregates were created. Check the sales table data.")

    for lag in [1, 2, 4, 8]:
        weekly_df[f"lag_{lag}"] = weekly_df.groupby("product_id")["sales"].transform(lambda s: s.shift(lag))

    for window in [4, 8]:
        weekly_df[f"rolling_mean_{window}"] = weekly_df.groupby("product_id")["sales"].transform(
            lambda s: s.shift(1).rolling(window).mean()
        )
        weekly_df[f"rolling_std_{window}"] = weekly_df.groupby("product_id")["sales"].transform(
            lambda s: s.shift(1).rolling(window).std()
        )

    weekly_df["month"] = weekly_df["week"].dt.month
    weekly_df["week_of_year"] = weekly_df["week"].dt.isocalendar().week.astype(int)
    weekly_df["year"] = weekly_df["week"].dt.year
    weekly_df["price_change"] = weekly_df.groupby("product_id")["sell_price"].transform(lambda s: s.diff())
    weekly_df["price_lag_1"] = weekly_df.groupby("product_id")["sell_price"].transform(lambda s: s.shift(1))

    # Keep only rows where the engineered features have values.
    required_cols = [
        "lag_1", "lag_2", "lag_4", "lag_8",
        "rolling_mean_4", "rolling_std_4",
        "rolling_mean_8", "rolling_std_8",
        "price_change", "price_lag_1",
    ]
    weekly_df = weekly_df.dropna(subset=required_cols).reset_index(drop=True)

    weekly_df["item_id"] = weekly_df["product_id"].astype(str).map(lambda pid: f"PRODUCT_{pid}")
    weekly_df = weekly_df[
        [
            "item_id",
            "product_id",
            "week",
            "sales",
            "sell_price",
            "lag_1",
            "lag_2",
            "lag_4",
            "lag_8",
            "rolling_mean_4",
            "rolling_std_4",
            "rolling_mean_8",
            "rolling_std_8",
            "month",
            "week_of_year",
            "year",
            "price_change",
            "price_lag_1",
        ]
    ]
    return weekly_df


def _write_ml_table(df: pd.DataFrame) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DELETE FROM {TABLE_NAME}"))
        df.to_sql(TABLE_NAME, connection, if_exists="append", index=False)


def build_ml_feature_table() -> pd.DataFrame:
    _ensure_ml_table()
    df = _build_ml_dataframe()
    _write_ml_table(df)
    print(f"Built {len(df)} rows in `{TABLE_NAME}`.")
    print("Set environment variables:")
    print("FORECAST_HISTORY_TABLE=ml_feature_table")
    print("FORECAST_HISTORY_ITEM_ID_COL=item_id")
    print("FORECAST_HISTORY_WEEK_COL=week")
    print("FORECAST_HISTORY_SALES_COL=sales")
    print("FORECAST_HISTORY_PRICE_COL=sell_price")
    return df


if __name__ == "__main__":
    build_ml_feature_table()
