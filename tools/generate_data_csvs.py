from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_CSV = PROJECT_ROOT / "data" / "supermart_grocery_sales.csv"
OUTPUT_DIR = PROJECT_ROOT / "data"


df = pd.read_csv(SOURCE_CSV)
df["Order Date"] = pd.to_datetime(df["Order Date"])

# Sales columns: fields not present in the source are explicitly synthetic.
# quantity_sold is synthetic as 1 unit per transaction, and payment_method is synthetic.
product_lookup = (
    df[["Sub Category", "City"]]
    .dropna()
    .drop_duplicates()
    .sort_values(["City", "Sub Category"])
    .reset_index(drop=True)
)
product_lookup["product_id"] = [f"PROD-{i + 1:04d}" for i in range(len(product_lookup))]
product_lookup["product_name"] = (
    product_lookup["Sub Category"] + " - " + product_lookup["City"]
)

sales = df.merge(
    product_lookup,
    on=["Sub Category", "City"],
    how="left",
    validate="many_to_one",
)

# Quantity and unit price are synthetic because source rows are transaction totals,
# not unit-level order lines.
sales["quantity_sold"] = 1
sales["unit_price"] = sales["Sales"] / sales["quantity_sold"]
median_cost_ratio = 0.70
sales["cost_price"] = (sales["Sales"] * median_cost_ratio).round(2)
sales["payment_method"] = sales["Order ID"].map(
    lambda order_id: "UPI"
    if sum(ord(char) for char in order_id) % 3 == 0
    else ("Card" if sum(ord(char) for char in order_id) % 3 == 1 else "Cash")
)

sales_output = pd.DataFrame(
    {
        "order_id": sales["Order ID"],
        "order_date": sales["Order Date"].dt.strftime("%Y-%m-%d"),
        "product_id": sales["product_id"],
        "product_name": sales["product_name"],
        "category": sales["Category"],
        "sub_category": sales["Sub Category"],
        "quantity_sold": sales["quantity_sold"],
        "unit_price": sales["unit_price"].round(2),
        "sales_amount": sales["Sales"],
        "discount": sales["Discount"],
        "cost_price": sales["cost_price"],
        "profit": sales["Profit"],
        "payment_method": sales["payment_method"],
        "city": sales["City"],
        "region": sales["Region"],
    }
)
sales_path = OUTPUT_DIR / "sales.csv"
sales_output.to_csv(sales_path, index=False)

# Build inventory for every Sub Category + City product combination.
category_lookup = df.groupby("Sub Category", dropna=True)["Category"].agg(
    lambda values: values.mode().iloc[0]
)
perishable_subcats = {
    "Fresh Fruits", "Fresh Vegetables", "Organic Fruits", "Organic Vegetables",
    "Chicken", "Eggs", "Fish", "Mutton",
}

inventory_rows = []
for _, lookup_row in product_lookup.iterrows():
    subcat = lookup_row["Sub Category"]
    city = lookup_row["City"]
    product_id = lookup_row["product_id"]
    product_name = lookup_row["product_name"]

    grouped = df[(df["Sub Category"] == subcat) & (df["City"] == city)]
    category = category_lookup[subcat]
    median_sales = grouped["Sales"].median()
    unit_cost = round(float(median_sales * 0.70), 2)
    selling_price = round(float(median_sales), 2)

    current_stock = int(round(grouped.sort_values("Order Date").tail(30)["Sales"].count() * 1.5))
    reorder_level = int(round(max(5, len(grouped) / 10)))
    maximum_stock = max(reorder_level * 4, 100)

    supplier_id = f"SUP-{(sum(map(ord, category + city)) % 20) + 1:03d}"
    lead_time_days = 7 + (sum(map(ord, subcat + city)) % 15)
    last_purchase_date = df["Order Date"].max() - pd.Timedelta(days=lead_time_days)

    if current_stock <= 0:
        stock_status = "Out of Stock"
    elif current_stock <= reorder_level:
        stock_status = "Low Stock"
    else:
        stock_status = "In Stock"

    expiry_date = ""
    if subcat in perishable_subcats:
        expiry_date = (df["Order Date"].max() + pd.Timedelta(days=30)).strftime("%Y-%m-%d")

    inventory_rows.append(
        {
            "product_id": product_id,
            "product_name": product_name,
            "category": category,
            "sub_category": subcat,
            "current_stock": current_stock,
            "reorder_level": reorder_level,
            "maximum_stock": maximum_stock,
            "unit_cost": unit_cost,
            "selling_price": selling_price,
            "supplier_id": supplier_id,
            "lead_time_days": lead_time_days,
            "last_purchase_date": last_purchase_date.strftime("%Y-%m-%d"),
            "last_updated": df["Order Date"].max().strftime("%Y-%m-%d"),
            "expiry_date": expiry_date,
            "stock_status": stock_status,
        }
    )

inventory = pd.DataFrame(inventory_rows)
inventory_path = OUTPUT_DIR / "inventory.csv"
inventory.to_csv(inventory_path, index=False)

# Build sales-derived recommendations only. Inventory quantities, demand forecasts,
# safety stock, and reorder quantities are omitted because the source CSV has no inventory data.
recommendation_rows = []
generated_date = df["Order Date"].max().strftime("%Y-%m-%d")

for _, lookup_row in product_lookup.iterrows():
    subcat = lookup_row["Sub Category"]
    city = lookup_row["City"]
    grouped = df[(df["Sub Category"] == subcat) & (df["City"] == city)].sort_values("Order Date")

    total_sales = grouped["Sales"].sum()

    split = max(1, len(grouped) // 2)
    old_average = grouped.iloc[:split]["Sales"].mean()
    new_average = grouped.iloc[split:]["Sales"].mean()
    change = (new_average - old_average) / old_average if old_average else 0.0

    if change > 0.05:
        sales_trend = "Increasing"
        recommended_action = "PROMOTE"
        reason = "Sales revenue is trending upward based on the available transaction history."
    elif change < -0.05:
        sales_trend = "Decreasing"
        recommended_action = "MONITOR"
        reason = "Sales revenue is trending downward based on the available transaction history."
    else:
        sales_trend = "Stable"
        recommended_action = "MONITOR"
        reason = "Sales revenue is stable based on the available transaction history."

    recommendation_rows.append(
        {
            "recommendation_id": f"REC-{len(recommendation_rows) + 1:04d}",
            "product_or_category": f"{subcat} - {city}",
            "category": category_lookup[subcat],
            "total_sales": round(float(total_sales), 2),
            "sales_trend": sales_trend,
            "recommended_action": recommended_action,
            "recommendation_reason": reason,
            "generated_date": generated_date,
        }
    )

recommendations = pd.DataFrame(recommendation_rows)
recommendations_path = OUTPUT_DIR / "recommendations.csv"
recommendations.to_csv(recommendations_path, index=False)

print(f"Created {sales_path} ({len(sales_output)} rows)")
print(f"Created {inventory_path} ({len(inventory)} rows)")
print(f"Created {recommendations_path} ({len(recommendations)} rows)")