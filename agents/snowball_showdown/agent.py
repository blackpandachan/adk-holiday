"""`adk web agents/` entry for the Holiday Legends card game: snowball_showdown."""
from google.adk.apps.app import App, ResumabilityConfig

from holiday_workshop.workflows import snowball_showdown

app = App(name="snowball_showdown", root_agent=snowball_showdown.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
