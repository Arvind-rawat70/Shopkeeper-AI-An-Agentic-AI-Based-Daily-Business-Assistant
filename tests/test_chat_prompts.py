from backend.database.prompts.chat_prompts import (
    make_business_answer_prompt,
    make_sql_prompt,
)


def test_sql_prompt_is_structured_and_keeps_read_only_constraints():
    prompt = make_sql_prompt("Which products have low stock?")

    assert "## Role" in prompt
    assert "## Allowed schema" in prompt
    assert "## Query rules" in prompt
    assert "Return only the SQL statement" in prompt
    assert "Which products have low stock?" in prompt
    assert "Never use INSERT, UPDATE, DELETE" in prompt


def test_answer_prompt_is_warm_grounded_and_includes_query_result():
    prompt = make_business_answer_prompt(
        "Which product has the lowest stock?",
        ["name", "stock_quantity"],
        [{"name": "Rice", "stock_quantity": 12}],
    )

    assert "welcoming and practical assistant" in prompt
    assert "using only the database query result" in prompt
    assert "Do not invent" in prompt
    assert "Rice" in prompt
    assert "Rows returned: 1" in prompt
