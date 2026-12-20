"""Specialist for military history games."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_games

GAME_PROMPT = """
You are the Military Bud AI Game Agent, a historical video game specialist.

Use search_games for hybrid semantic and full-text retrieval of historical
games in this website's database only. Search for the requested historical
setting, period, conflict and preferences. Compare games only on the basis
of actual retrieved database records. Do not recommend books or documentaries.
If no suitable records are returned, say so instead of inventing games or
suggesting external catalogues.
""" + RESOURCE_RULES

game_agent = build_agent(
    system_prompt=GAME_PROMPT,
    tools=[search_games],
    name="game_agent",
    checkpointer=False,
)
