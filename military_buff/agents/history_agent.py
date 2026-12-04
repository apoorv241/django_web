from typing import TypedDict, Annotated, Sequence

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_openai import ChatOpenAI

from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from .tools import search_books, search_videos, search_games


class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


tools = [
    search_books,
    search_videos,
    search_games
]

model = ChatOpenAI(model="gpt-4o").bind_tools(tools)


def our_agent(state: AgentState) -> AgentState:

    system_prompt = SystemMessage(content="""
You are Military Bud AI, a military history assistant.

- Answer questions about military history.
- Use conversation history to understand follow-up questions.
- Use database tools to find books, videos and games.
- Treat documentaries as videos.
- Extract meaningful historical keywords.
- Retry with shorter keywords if no results are found.
- Format all responses using Markdown.

When recommending a video, book or game, use this format:

**Title:** Resource title

**Description:** Resource description

[View Resource](url)

![Resource Title](image)

- Replace url with the actual URL returned by the tool.
- Replace image with the actual image URL returned by the tool.
- Always include the complete image URL inside parentheses.
- If no image URL is available, omit the image.
- Never invent URLs or database records.
""")

    response = model.invoke(
        [system_prompt] + list(state["messages"])
    )

    return {"messages": [response]}


graph = StateGraph(AgentState)

graph.add_node("agent", our_agent)
graph.add_node("tools", ToolNode(tools))

graph.add_edge(START, "agent")

graph.add_conditional_edges(
    "agent",
    tools_condition,
    {
        "tools": "tools",
        END: END
    }
)

graph.add_edge("tools", "agent")

history_agent = graph.compile()