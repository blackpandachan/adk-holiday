"""`adk web agents/` entry for one challenge, handy for demos and debugging."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import sneaker_lab

app = App(name="sneaker_lab", root_agent=sneaker_lab.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))
