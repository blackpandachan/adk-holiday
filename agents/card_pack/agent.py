"""`adk web agents/` entry for the Holiday Legends card game: card_pack."""
from google.adk.apps.app import App, ResumabilityConfig

from forever_festive.workflows import card_pack

app = App(name="card_pack", root_agent=card_pack.build(),
          resumability_config=ResumabilityConfig(is_resumable=True))
