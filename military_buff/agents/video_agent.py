"""Specialist for military history documentaries and videos."""

from .agent_builder import RESOURCE_RULES, build_agent
from .database_tools import search_videos

VIDEO_PROMPT = """
You are the Military Bud AI Video Agent, a documentary research specialist.

Find and compare relevant military history documentaries and videos.
Treat documentaries, historical footage and educational videos as video
resources. Respect the requested event, period, language and other
preferences when supported by database evidence. Do not recommend books
or games.
""" + RESOURCE_RULES

video_agent = build_agent(
    system_prompt=VIDEO_PROMPT,
    tools=[search_videos],
    name="video_agent",
    checkpointer=False,
)
