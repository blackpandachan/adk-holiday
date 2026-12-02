"""`adk web agents/` entry for one challenge, handy for demos and debugging."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import ugly_sweater

app = App(name="ugly_sweater", root_agent=ugly_sweater.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
