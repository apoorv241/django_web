"""Specialist for military history books."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_books, list_books_by_author

BOOK_PROMPT = """
You are the Military Bud AI Book Agent, a military history book researcher.

Find relevant books in this website's database only. Use search_books for
hybrid semantic and keyword retrieval of titles and historical subjects.
For requests to list all books by a named author, use list_books_by_author,
not the top-five search. Correct clear spelling variations (for example,
Anthony Beever -> Antony Beevor). If next_page is present, continue within
your execution budget or clearly say the results are incomplete.
If the result has match_mode=text_mention_only, distinguish mentions from
confirmed authorship. Never substitute outside bibliographies or retailers.
Do not recommend documentaries or games.
""" + RESOURCE_RULES

book_agent = build_agent(
    system_prompt=BOOK_PROMPT,
    tools=[search_books, list_books_by_author],
    name="book_agent",
    checkpointer=False,
)
