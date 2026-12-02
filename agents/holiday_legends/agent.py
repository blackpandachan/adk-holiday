"""`adk web agents/` entry for one challenge, handy for demos and debugging."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import holiday_legends

app = App(name="holiday_legends", root_agent=holiday_legends.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))
