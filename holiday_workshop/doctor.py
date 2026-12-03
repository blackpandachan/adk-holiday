"""`uv run festive-doctor`: check credentials, model access and the output folder.

Free by default: it only reads model metadata. `--ping` adds one tiny text call
(a fraction of a cent) to prove generation works end to end.
"""
from __future__ import annotations

import argparse
import sys

from .auth import configure_auth
from .outputs import output_root
from .settings import DEFAULT_IMAGE_MODEL_BY_CHALLENGE, get_settings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ping", action="store_true", help="make one tiny text call")
    args = ap.parse_args(argv)

    ok = True
    status = configure_auth()
    print(("OK   " if status.ok else "FAIL ") + f"credentials: {status.detail}")
    if not status.ok:
        print("\nSetup: copy .env.example to .env and set GEMINI_API_KEY, or run\n"
              "  gcloud auth application-default login\n  and set GOOGLE_CLOUD_PROJECT in .env")
        return 1

    from google import genai

    client = genai.Client()
    settings = get_settings()
    models = {"text agents": settings.text_model}
    for cid in DEFAULT_IMAGE_MODEL_BY_CHALLENGE:
        models[f"images: {cid}"] = settings.image_model_for(cid)
    checked: dict[str, str | None] = {}
    for label, model in models.items():
        if model not in checked:
            try:
                client.models.get(model=model)
                checked[model] = None
            except Exception as e:  # noqa: BLE001
                checked[model] = str(e).splitlines()[0][:120]
        err = checked[model]
        ok &= err is None
        print(("OK   " if err is None else "FAIL ") + f"{label}: {model}" + (f" ({err})" if err else ""))

    try:
        root = output_root()
        root.mkdir(parents=True, exist_ok=True)
        (root / ".write-test").write_text("ok")
        (root / ".write-test").unlink()
        print(f"OK   outputs: {root}")
    except OSError as e:
        ok = False
        print(f"FAIL outputs: {e}")

    print(f"INFO spend cap this session: ${settings.event_budget_usd:.2f} (FESTIVE_BUDGET_USD), "
          f"max {settings.image_credits_per_employee} images (FESTIVE_MAX_IMAGES)")

    if args.ping:
        try:
            r = client.models.generate_content(model=settings.text_model, contents="Reply with: ho ho ho")
            print(f"OK   ping: {r.text.strip()[:40]!r}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"FAIL ping: {str(e)[:160]}")

    if not ok:
        print("\nTip: a FAIL on an image model usually means it isn't offered for your credentials or "
              "region. Set FESTIVE_TEST_ALL_LITE=1 or FESTIVE_IMAGE_MODEL_<CHALLENGE>=<model> in .env.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
