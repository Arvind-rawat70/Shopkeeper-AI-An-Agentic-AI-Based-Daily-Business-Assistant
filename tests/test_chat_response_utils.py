import pandas as pd

from chat_response_utils import (
    build_direct_assistant_response,
    build_direct_business_answer,
    direct_business_query_kind,
    monthly_profitability_request,
    model_item_id_for_product,
)


def test_assistant_identity_question_is_answered_without_sql():
    answer = build_direct_assistant_response("tell me about yourself what you do")

    assert answer is not None
    assert "Shopkeeper AI" in answer
    assert "products, stock, sales" in answer


def test_assistant_identity_question_handles_common_typo():
    answer = build_direct_assistant_response("tell me about youself")

    assert answer is not None
    assert "Shopkeeper AI" in answer


def test_business_question_is_not_treated_as_assistant_identity():
    assert build_direct_assistant_response("Which products are low in stock?") is None


def test_tech_stack_question_gets_a_friendly_refusal():
    answer = build_direct_assistant_response("Tell me about your tech stack")

    assert answer is not None
    assert answer.startswith("Sorry, I can’t provide internal system")
    assert "Python" not in answer
    assert "Groq" not in answer
    assert "MySQL" not in answer


def test_system_model_question_gets_a_friendly_refusal():
    answer = build_direct_assistant_response("Which LLM model powers your system?")

    assert answer is not None
    assert "can’t provide internal system" in answer


def test_shop_data_question_is_not_mistaken_for_internal_system_question():
    assert build_direct_assistant_response("Which products are low in stock?") is None


def test_low_stock_question_uses_deterministic_database_query():
    assert direct_business_query_kind("Which products are low in stock?") == "low_stock"


def test_todays_sales_question_uses_deterministic_database_query():
    assert direct_business_query_kind("What were today's sales?") == "today_sales"


def test_unrecognized_question_is_not_forced_to_direct_query():
    assert direct_business_query_kind("Compare sales and stock trends for this quarter") is None


def test_monthly_profitability_request_handles_unqualified_highest_month():
    assert monthly_profitability_request("Which month is most profitable?") == ("highest", None)


def test_monthly_profitability_request_extracts_year_and_lowest_direction():
    assert monthly_profitability_request("Which month had the lowest profit in 2025?") == ("lowest", 2025)


def test_monthly_profitability_request_ignores_non_ranking_question():
    assert monthly_profitability_request("Show profit by month") is None


def test_monthly_profitability_request_preserves_lowest_revenue_special_case():
    assert monthly_profitability_request("Which month had the lowest sales and profit in 2025?") is None


def test_forecast_item_id_uses_mapping_for_selected_product():
    assert model_item_id_for_product(56, "12:ITEM_A;56:HOBBIES_1_001") == "HOBBIES_1_001"


def test_forecast_item_id_falls_back_when_no_mapping_exists():
    assert model_item_id_for_product(56, "12:ITEM_A") == "56"


def test_low_stock_name_question_returns_only_targeted_result():
    df = pd.DataFrame([
        {"name": "Rice", "stock_quantity": 15},
        {"name": "Milk", "stock_quantity": 22},
        {"name": "Bread", "stock_quantity": 9},
    ])

    answer = build_direct_business_answer("Give me the name of the lowest stock product", df)

    assert answer == "The product with the lowest stock right now is Bread, with 9 units currently in stock."


def test_low_stock_single_product_question_ignores_extra_rows():
    df = pd.DataFrame([
        {"name": "Tomato", "stock_quantity": 18},
        {"name": "Onion", "stock_quantity": 11},
        {"name": "Potato", "stock_quantity": 7},
    ])

    answer = build_direct_business_answer("What is the name of the lowest stock item?", df)

    assert answer == "The product with the lowest stock right now is Potato, with 7 units currently in stock."
