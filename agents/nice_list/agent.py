"""`adk web agents/` entry for Santa's Gift Check (story, picture, Gemini Decisions API)."""
from google.adk.apps.app import App, ResumabilityConfig

from holiday_workshop.workflows import nice_list

app = App(name="nice_list", root_agent=nice_list.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
