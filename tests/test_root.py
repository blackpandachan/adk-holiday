from holiday_workshop.workflows import root
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages
from tests.test_holiday_legends import ANSWERS


async def test_routes_by_challenge_id():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=ANSWERS)
    h = Harness(root.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"challenge_id": "holiday_legends", "display_name": "Ivy"}'))
    assert result["challenge_id"] == "holiday_legends" and result["title"] == "Ivy"
    assert len(svc.images.calls) == 1


async def test_unknown_challenge_rejected():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers={})
    h = Harness(root.build(model_for=lambda r: llm))
    events = await h.start('{"challenge_id": "time_machine"}')
    assert final_output(events) is None and llm.calls == []
    assert any("Challenges:" in m for m in messages(events))


AGENTS_DIR = __import__("pathlib").Path(__file__).resolve().parents[1] / "agents"


def _load_like_adk_web(folder):
    """{app folder: App.name} for every app in `folder`, loaded in a fresh interpreter.

    ADK's AgentLoader puts the folder first on sys.path, so an agent folder named like a real
    package (agents/forever_festive once did, before the package was renamed) shadows it and
    every app fails to import. Importing `agents.<name>.agent` from pytest would not catch that,
    hence the subprocess.
    """
    import json, subprocess, sys
    code = (
        "import json, sys\n"
        "from google.adk.apps.app import App\n"
        "from google.adk.cli.utils.agent_loader import AgentLoader\n"
        "loader = AgentLoader(sys.argv[1])\n"
        "out = {}\n"
        "for name in loader.list_agents():\n"
        "    app = loader.load_agent(name)\n"
        "    out[name] = app.name if isinstance(app, App) else None\n"
        "print(json.dumps(out))\n"
    )
    env = {**__import__("os").environ, "FESTIVE_FAKE_IMAGES": "1"}
    res = subprocess.run([sys.executable, "-c", code, str(folder)], capture_output=True,
                         text=True, env=env, cwd="/", timeout=120)
    assert res.returncode == 0, res.stderr[-2000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_adk_web_discovers_and_loads_every_app():
    """`uv run adk web agents` lists exactly these apps, and each one imports cleanly."""
    apps = _load_like_adk_web(AGENTS_DIR)
    assert set(apps) == {"north_pole", *root.BUILDERS}
    # Each folder exports an App whose name matches the folder, so sessions line up in adk web.
    assert all(apps[n] == n for n in apps), apps


def test_adk_web_loads_the_playground():
    """`uv run adk web playground` (the starter workflow in docs/developer-guide.md)."""
    apps = _load_like_adk_web(AGENTS_DIR.parent / "playground")
    assert apps == {"elf_postcard": "elf_postcard"}


def test_every_workflow_is_wired_everywhere():
    """A new workflow needs an entry in each of these places (docs/developer-guide.md#add-a-new-workflow).

    root.BUILDERS is the source of truth; this names whatever was forgotten.
    """
    from typing import get_args
    from holiday_workshop.schemas.contracts import ChallengeId
    from holiday_workshop.settings import DEFAULT_IMAGE_MODEL_BY_CHALLENGE
    from holiday_workshop.workflows.registry import WORKFLOWS

    ids = set(root.BUILDERS)
    places = {
        "agents/<id>/ folder (adk web)": {p.name for p in AGENTS_DIR.iterdir() if (p / "agent.py").exists()} - {"north_pole"},
        "registry.WORKFLOWS (web app form)": {w["id"] for w in WORKFLOWS},
        "contracts.ChallengeId": set(get_args(ChallengeId)),
        "settings.DEFAULT_IMAGE_MODEL_BY_CHALLENGE": set(DEFAULT_IMAGE_MODEL_BY_CHALLENGE),
    }
    problems = [f"{place}: missing {sorted(ids - got)}, extra {sorted(got - ids)}"
                for place, got in places.items() if got != ids]
    assert not problems, "\n".join(problems)


def test_agent_folders_follow_adk_layout():
    """ADK convention: <app>/__init__.py does `from . import agent`; agent.py has app + root_agent."""
    import importlib
    for folder in sorted(p for p in AGENTS_DIR.iterdir() if (p / "agent.py").exists()):
        assert "from . import agent" in (folder / "__init__.py").read_text()
        mod = importlib.import_module(f"agents.{folder.name}.agent")
        assert mod.app.name == folder.name and mod.root_agent is mod.app.root_agent
