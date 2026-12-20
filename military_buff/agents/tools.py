"""Supervisor delegation tools.

The existing database tools must first be retained in database_tools.py.
Specialists call those low-level database tools; the supervisor calls these
delegation tools. The original functions are re-exported for compatibility.
"""

import json

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langgraph.errors import GraphRecursionError

from .database_tools import search_books, search_videos, search_games
from .book_agent import book_agent
from .video_agent import video_agent
from .game_agent import game_agent


def run_specialist(agent, task: str) -> str:
    """Run an isolated specialist and return its final findings only."""

    try:
        result = agent.invoke(
            {"messages": [HumanMessage(content=task)]},
            config={"recursion_limit": 12},
        )
    except GraphRecursionError:
        return (
            "The specialist reached its execution limit. "
            "Its research is incomplete; do not invent results."
        )

    messages = result.get("messages", [])
    if not messages:
        return "The specialist did not return any findings."

    content = messages[-1].content
    if isinstance(content, str):
        return content or "The specialist did not return any findings."

    return json.dumps(content, ensure_ascii=False, default=str)


@tool
def consult_book_agent(task: str) -> str:
    """Delegate book research or book comparisons with all relevant context."""
    return run_specialist(book_agent, task)


@tool
def consult_video_agent(task: str) -> str:
    """Delegate documentary or historical video research with all relevant context."""
    return run_specialist(video_agent, task)


@tool
def consult_game_agent(task: str) -> str:
    """Delegate military history game research with all relevant context."""
    return run_specialist(game_agent, task)


supervisor_tools = [
    consult_book_agent,
    consult_video_agent,
    consult_game_agent,
]

__all__ = [
    "search_books",
    "search_videos",
    "search_games",
    "consult_book_agent",
    "consult_video_agent",
    "consult_game_agent",
    "supervisor_tools",
]
