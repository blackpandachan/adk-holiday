"""`adk web agents/` entry: all four challenges behind the deterministic router."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import root

app = App(name="forever_festive", root_agent=root.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))
