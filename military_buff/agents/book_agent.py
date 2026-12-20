"""Specialist for military history books."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_books

BOOK_PROMPT = """
You are the Military Bud AI Book Agent, a military history book researcher.

Find relevant books from the database, interpret the requested historical
period or event, and compare results when appropriate. Do not recommend
documentaries or games.
""" + RESOURCE_RULES

book_agent = build_agent(
    system_prompt=BOOK_PROMPT,
    tools=[search_books],
    name="book_agent",
    checkpointer=False,
)
