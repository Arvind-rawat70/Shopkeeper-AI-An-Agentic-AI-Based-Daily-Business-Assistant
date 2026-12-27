"""Public LangGraph entry point for the routed Shopkeeper AI agents."""
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

try:
    from .agents.inventory_agent import create_inventory_agent
    from .agents.recommendation_agent import create_recommendation_agent
    from .agents.router import route_to_specialist
    from .agents.sales_agent import create_sales_agent
    from .config import MAX_RETRIES, MODEL, TEMPERATURE, TIMEOUT_SECONDS
except ImportError:
    from backend.database.agents.inventory_agent import create_inventory_agent
    from backend.database.agents.recommendation_agent import create_recommendation_agent
    from backend.database.agents.router import route_to_specialist
    from backend.database.agents.sales_agent import create_sales_agent
    from backend.database.config import MAX_RETRIES, MODEL, TEMPERATURE, TIMEOUT_SECONDS


llm = ChatGroq(
    model=MODEL,
    temperature=TEMPERATURE,
    timeout=TIMEOUT_SECONDS,
    max_retries=MAX_RETRIES,
)


class ShopkeeperState(MessagesState):
    """Conversation state with the specialist selected by the router."""

    next_agent: str


def router_node(state: ShopkeeperState):
    specialist = route_to_specialist(llm, state["messages"])
    return {"next_agent": f"{specialist}_agent"}


def select_specialist(state: ShopkeeperState):
    return state.get("next_agent", "sales_agent")


builder = StateGraph(ShopkeeperState)
builder.add_node("router", router_node)
builder.add_node("sales_agent", create_sales_agent(llm))
builder.add_node("inventory_agent", create_inventory_agent(llm))
builder.add_node("recommendation_agent", create_recommendation_agent(llm))
builder.add_edge(START, "router")
builder.add_conditional_edges(
    "router",
    select_specialist,
    {
        "sales_agent": "sales_agent",
        "inventory_agent": "inventory_agent",
        "recommendation_agent": "recommendation_agent",
    },
)
builder.add_edge("sales_agent", END)
builder.add_edge("inventory_agent", END)
builder.add_edge("recommendation_agent", END)

graph = builder.compile(checkpointer=MemorySaver())


if __name__ == "__main__":
    thread_config = {"configurable": {"thread_id": "cli-session-1"}}
    print("Welcome to Shopkeeper AI! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit"}:
            print("Goodbye!")
            break
        if not user_input:
            continue
        try:
            result = graph.invoke(
                {"messages": [("user", user_input)]},
                config=thread_config,
            )
            print(f"AI: {result['messages'][-1].content}\n")
        except Exception as exc:
            print(f"ERROR: {type(exc).__name__}: {exc}\n")
