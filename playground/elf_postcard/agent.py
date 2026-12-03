"""`adk web playground` entry. Same shape as every folder in agents/ (see docs/developer-guide.md)."""
from google.adk.apps.app import App, ResumabilityConfig

from .workflow import build

app = App(name="elf_postcard", root_agent=build(),
          resumability_config=ResumabilityConfig(is_resumable=True))

# ADK convention: tools such as `adk eval` and `adk deploy` look for `root_agent`.
root_agent = app.root_agent
