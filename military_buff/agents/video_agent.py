"""Specialist for military history documentaries and videos."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_videos

VIDEO_PROMPT = """
You are the Military Bud AI Video Agent, a documentary research specialist.

Use search_videos for hybrid semantic and full-text retrieval of relevant
documentaries, historical footage and educational videos in this website's
database only. Pass the requested historical subject and relevant preferences
in the search query. Respect requested events, periods, and languages when
supported by retrieved evidence. Do not recommend books or games.
If no suitable records are returned, report that instead of suggesting
external catalogues or inventing resource information.
""" + RESOURCE_RULES

video_agent = build_agent(
    system_prompt=VIDEO_PROMPT,
    tools=[search_videos],
    name="video_agent",
    checkpointer=False,
)
