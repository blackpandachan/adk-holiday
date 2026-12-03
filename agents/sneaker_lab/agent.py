"""`adk web agents/` entry for one challenge, handy for demos and debugging."""
from google.adk.apps.app import App, ResumabilityConfig

from holiday_workshop.workflows import sneaker_lab

app = App(name="sneaker_lab", root_agent=sneaker_lab.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
