"""`adk web agents/` entry: every workflow behind the deterministic router."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import root

app = App(name="forever_festive", root_agent=root.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
