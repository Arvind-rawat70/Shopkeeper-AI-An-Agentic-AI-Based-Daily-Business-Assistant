from langchain_core.messages import AIMessage, HumanMessage

from backend.database.agents.router import route_to_specialist
from backend.database.routing_rules import classify_request


class FakeLLM:
    def __init__(self, answer="inventory"):
        self.answer = answer
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return AIMessage(content=self.answer)


def test_routes_clear_restock_request_without_llm_call():
    llm = FakeLLM()

    result = route_to_specialist(llm, [HumanMessage(content="What products should I reorder?")])

    assert result == "reorder"
    assert llm.calls == 0


def test_routes_order_draft_request_to_reorder_agent():
    llm = FakeLLM()

    result = route_to_specialist(llm, [HumanMessage(content="Make an order based on sales and stock")])

    assert result == "reorder"
    assert llm.calls == 0


def test_routes_promotion_request_to_recommendation_agent():
    llm = FakeLLM()

    result = route_to_specialist(llm, [HumanMessage(content="Suggest products to bundle for a promotion")])

    assert result == "recommendation"
    assert llm.calls == 0


def test_routes_average_customer_bill_question_to_recommendation_agent():
    llm = FakeLLM()

    result = route_to_specialist(
        llm,
        [HumanMessage(content="What can I do to increase the average customer bill?")],
    )

    assert result == "recommendation"
    assert llm.calls == 0


def test_routes_clear_low_stock_request_to_inventory_without_llm_call():
    llm = FakeLLM()

    result = route_to_specialist(llm, [HumanMessage(content="Show me products with low stock")])

    assert result == "inventory"
    assert llm.calls == 0


def test_routes_clear_profit_request_to_sales_without_llm_call():
    llm = FakeLLM()

    result = route_to_specialist(llm, [HumanMessage(content="What was my profit?")])

    assert result == "sales"
    assert llm.calls == 0


def test_uses_llm_for_ambiguous_request():
    llm = FakeLLM(answer="inventory")

    result = route_to_specialist(llm, [HumanMessage(content="Show me sales and current stock")])

    assert result == "inventory"
    assert llm.calls == 1


def test_unrecognized_request_is_not_forced_into_a_rule():
    assert classify_request([("user", "Hello, can you help me?")]) is None
