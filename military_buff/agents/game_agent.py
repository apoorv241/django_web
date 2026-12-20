"""Specialist for military history games."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_games

GAME_PROMPT = """
You are the Military Bud AI Game Agent, a historical video game specialist.

Find and compare games relevant to the requested historical setting,
military period or conflict. Respect the user's stated preferences.
Do not recommend books or documentaries.
""" + RESOURCE_RULES

game_agent = build_agent(
    system_prompt=GAME_PROMPT,
    tools=[search_games],
    name="game_agent",
    checkpointer=False,
)
