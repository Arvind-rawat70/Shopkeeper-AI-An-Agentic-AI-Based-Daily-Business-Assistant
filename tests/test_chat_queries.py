import sqlglot

from backend.database.chat_queries import build_common_shop_query


def test_common_shop_query_catalog_handles_low_stock():
    kind, sql = build_common_shop_query("Which products are low in stock?")

    assert kind == "low_stock"
    assert "stock_quantity <= 10" in sql


def test_common_shop_query_catalog_handles_today_sales():
    kind, sql = build_common_shop_query("What were today's sales?")

    assert kind == "today_sales"
    assert "CURDATE()" in sql


def test_supplier_mapping_query_joins_products_to_suppliers():
    kind, sql = build_common_shop_query("Which supplier provides each product?")

    assert kind == "supplier_mapping"
    assert "LEFT JOIN suppliers" in sql
    assert "s.supplier_id = p.supplier_id" in sql


def test_top_sellers_respects_requested_limit():
    kind, sql = build_common_shop_query("Show the top 10 selling products")

    assert kind == "top_sellers"
    assert "LIMIT 10" in sql


def test_monthly_expenses_and_profit_have_deterministic_queries():
    expense_kind, expense_sql = build_common_shop_query("What were my expenses this month?")
    profit_kind, profit_sql = build_common_shop_query("Calculate estimated profit this month")

    assert expense_kind == "monthly_expenses"
    assert profit_kind == "monthly_profit"
    assert "MONTH(CURDATE())" in expense_sql
    assert "estimated_net_profit" in profit_sql


def test_catalog_queries_are_valid_mysql_selects():
    questions = [
        "Which products are low in stock?",
        "What were today's sales?",
        "Which supplier provides each product?",
        "Show the top 10 selling products",
        "What were my expenses this month?",
        "Calculate estimated profit this month",
    ]

    for question in questions:
        _, sql = build_common_shop_query(question)
        parsed = sqlglot.parse_one(sql, read="mysql")
        assert parsed is not None
