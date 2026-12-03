"""`adk web agents/` entry for the Holiday Legends card game: card_pack."""
from google.adk.apps.app import App, ResumabilityConfig

from holiday_workshop.workflows import card_pack

app = App(name="card_pack", root_agent=card_pack.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
