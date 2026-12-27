"""Shared runtime for specialist tool-calling agents."""
from langchain_core.messages import SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition


def trim_history(messages, max_chars=12000):
    """Keep recent whole user turns to limit prompt growth."""
    turns = []
    current = []
    for message in messages:
        if message.__class__.__name__ == "HumanMessage" and current:
            turns.append(current)
            current = []
        current.append(message)
    if current:
        turns.append(current)

    kept = []
    total = 0
    for turn in reversed(turns):
        turn_size = sum(
            len(message.content if isinstance(message.content, str) else str(message.content))
            for message in turn
        )
        if total + turn_size > max_chars and kept:
            break
        kept.insert(0, turn)
        total += turn_size
    return [message for turn in kept for message in turn]


def build_tool_agent(llm, tools, system_prompt: str):
    """Build a ReAct-style graph with only the supplied specialist tools."""
    llm_with_tools = llm.bind_tools(tools)

    def assistant_node(state: MessagesState):
        response = llm_with_tools.invoke(
            [SystemMessage(content=system_prompt), *trim_history(state["messages"])]
        )
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("assistant", assistant_node)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "assistant")
    builder.add_conditional_edges(
        "assistant",
        tools_condition,
        {"tools": "tools", END: END},
    )
    builder.add_edge("tools", "assistant")
    return builder.compile()
