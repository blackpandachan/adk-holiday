"""`adk web agents/` entry for one challenge, handy for demos and debugging."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import multiverse

app = App(name="multiverse", root_agent=multiverse.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))
