# Getting started: your first run on a fresh machine

A step-by-step checklist for someone who has never run this repo. It takes about 10 minutes,
most of it waiting for downloads. Everything up to step 6 is free.

## 1. Prerequisites

| You need | Why | Check |
|---|---|---|
| **git** | to clone the repo | `git --version` |
| **uv** ([install](https://docs.astral.sh/uv/getting-started/installation/)) | installs Python 3.13 and every dependency into `.venv/`; you do not need to install Python yourself | `uv --version` |
| **One credential**: a Gemini API key *or* a Google Cloud project with Vertex AI | the workflows call Gemini | see step 3 |
| A browser | for the workshop web app and the ADK dev UI | |

Install uv on macOS or Linux with `curl -LsSf https://astral.sh/uv/install.sh | sh`, or on Windows
with `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
For the Vertex option you also need the [gcloud CLI](https://cloud.google.com/sdk/docs/install).

The kit is developed and tested on Linux. macOS should behave the same. On Windows, if anything
misbehaves, run it under WSL.

## 2. Clone and install

```bash
git clone https://github.com/blackpandachan/adk-holiday
cd adk-holiday
uv sync                       # creates .venv/ with Python 3.13 and the pinned packages
cp .env.example .env          # your local settings; .env is git-ignored
```

`uv sync` installs the versions pinned in `uv.lock` (google-adk 2.15.1, google-genai 2.34.0),
so everyone runs exactly the same code. Prefix every command with `uv run` (or activate `.venv`).

## 3. Credentials: pick ONE

**A. Gemini API key (simplest).** Create a key at
[aistudio.google.com/apikey](https://aistudio.google.com/apikey) and put it in `.env`:

```bash
GEMINI_API_KEY=your-key-here
```

Santa's Gift Check uses the Decisions API, which only exists on the API key route; with Vertex it
falls back to an emulation and says so in its trace.

**B. Google Cloud with Application Default Credentials (ADC).** Use this when your company gives
you a Google Cloud project instead of an API key.

```bash
gcloud auth application-default login     # opens a browser to sign in
```

Then in `.env`, leave `GEMINI_API_KEY` empty and set:

```bash
GOOGLE_CLOUD_PROJECT=your-project-id
# GOOGLE_CLOUD_LOCATION=global            # the default; the newest image models live there
```

The project needs the Vertex AI API enabled and your account needs permission to call it
(the *Vertex AI User* role). With no API key, the kit finds ADC by itself and switches to
Vertex. To force one route, set `FESTIVE_AUTH=api_key` or `FESTIVE_AUTH=vertex`.

## 4. Check everything with the doctor (free)

```bash
uv run festive-doctor          # credentials, every model, the output folder
uv run festive-doctor --ping   # plus one tiny text call (a fraction of a cent)
```

Every line should start with `OK`. A `FAIL` on an image model usually means your credentials or
region do not offer it; the doctor prints the setting to change (for example
`FESTIVE_TEST_ALL_LITE=1`, or `FESTIVE_IMAGE_MODEL_<WORKFLOW>=<model>` in `.env`).

## 5. Run the offline tests (free, about a minute)

```bash
uv run pytest
```

Expect about 160 passed and 1 skipped. The offline suite fakes every model, so it needs no
credentials and spends nothing. If it fails on a fresh clone, that is a bug in the repo.

## 6. Open the workshop web app (free to look around)

```bash
uv run festive-web             # opens http://127.0.0.1:8080
```

Press **Watch a demo run** or **Presenter tour**: they replay recorded real runs and spend
nothing. Ctrl+C stops the server.

## 7. Make your first real image (about 3 cents)

In the web app, open **Snow Globe Maker**, press **Surprise me**, then **Make it**. You should see
the graph light up, a card appear and a download button. Files land in
`out/snow_globe/<session>/`.

To try without paying for images, set `FESTIVE_FAKE_IMAGES=1` in `.env`: text agents still call
Gemini (fractions of a cent), and images become placeholders.

## 8. Try the same workflows in ADK's own dev UI

```bash
uv run adk web agents          # then open http://127.0.0.1:8000
```

Pick an app (top left), for example `snow_globe`, and type `a snow globe for the IT team`. The
dev UI shows every event, the session state, the graph and the saved images (Artifacts tab).
That plain `adk web agents` keeps its own sessions, so it does not list runs you made in the web
app. To open those, press **open it in the ADK dev UI** on any run in the web app (or **Start
ADK dev UI** on the **Runs & traces** tab). The web app starts `adk web` for you on port 8000,
pointed at its own session and artifact stores, and opens that session. You can also start both
at once with `uv run festive-web --with-adk-web`, or copy the command shown on **Runs & traces**
(it uses `file:///` URIs that work on Windows, macOS and Linux). If a plain `adk web` is already
on port 8000, stop it first: the web app says so instead of opening an empty session.

## 9. Open the starter workflow (for developers)

```bash
uv run adk web playground      # the Elf Postcard: a small, commented workflow to copy
```

Then read the [developer guide](developer-guide.md): how the code fits together, how to change a
workflow and how to add your own.

## Spend guards

Each run of the app stops itself at `FESTIVE_BUDGET_USD` (default $1) or `FESTIVE_MAX_IMAGES`
(default 40). Image calls are never retried automatically. Demo replays, the doctor without
`--ping`, the offline tests and screenshots are free. See [models and cost](models-and-cost.md).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `festive-doctor`: "No credentials found" | `.env` is missing or `GEMINI_API_KEY` is empty, or ADC was never set up (step 3). `.env` must sit in the repo root. |
| "ADC found but no project" | set `GOOGLE_CLOUD_PROJECT` in `.env`. |
| 403 / permission denied on Vertex | enable the Vertex AI API on the project and ask for the Vertex AI User role. |
| An image model fails with "not found" | it is not offered for your credentials or region: `FESTIVE_TEST_ALL_LITE=1` in `.env`, or override that one workflow. |
| `adk web` shows no apps or an import error | run it from the repo root as `uv run adk web agents` (not from inside `agents/`). |
| Port 8080 or 8000 already in use | `uv run festive-web --port 8081 --adk-port 8001` (or `FESTIVE_ADK_WEB_PORT=8001` in `.env`); the links and the command follow the new port. |
| "file:// artifact URIs must reference the local filesystem" | an old `adk web` command with a Windows path. Use the one on **Runs & traces** (it is now `file:///C:/...`), or let the web app start the dev UI for you. |
| "hit its spending cap" | raise `FESTIVE_BUDGET_USD` or `FESTIVE_MAX_IMAGES` in `.env` and restart. |
