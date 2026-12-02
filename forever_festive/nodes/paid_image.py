"""The only code path that spends image credits.

Order of operations (docs/03 "Image generation service"):
  1. reserve employee credit + event budget in one transaction (idempotent key)
  2. if that key already completed, return the saved artifact (resume/replay safe)
  3. mark dispatched, call the provider once, no automatic retry
  4. save bytes as an ADK artifact, then settle the ledger
"""
from __future__ import annotations

import logging

from google.adk import Context
from google.genai import types

from ..art_direction import UNBRANDED
from ..images import AmbiguousImageOutcome, ImagePolicyBlock, ImageProviderError
from ..ledger import QuotaExceeded
from ..schemas.contracts import ArtifactReference, CreativeBrief
from ..outputs import save_output
from ..photos import References
from ..services import get_services
from ..settings import IMAGE_PRICE_USD

log = logging.getLogger(__name__)

# Live runs showed stray captions, product lettering and Olympic-style rings. Text and approved
# marks are drawn later by the renderer, so every image prompt ends with this guard, phrased
# positively first as Google's prompting guide recommends (see art_direction.py).
NO_MARKS = UNBRANDED
TEXT_ONLY_MARKS = ("The only lettering in the image is the exact words given in quotes, spelled "
                   "exactly; clothing, shoes and props are plain and unbranded, with no logos, "
                   "wordmarks, badges or watermarks.")

_EXT_BY_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
_MIME_BY_EXT = {v: k for k, v in _EXT_BY_MIME.items()}


class FriendlyStop(Exception):
    """Base for errors whose message is safe and useful to show the person."""


class NeedsReconciliation(FriendlyStop):
    """A previous attempt with this key may have been billed. An operator must decide."""


class ImageNotGenerated(FriendlyStop):
    """Raised with a user-safe message; the run fails without spending a credit."""


def operation_key(ctx: Context, slot: str, attempt: int) -> str:
    return f"{ctx.session.id}/{slot}/{attempt}"


def _user_id(ctx: Context) -> str:
    return ctx.get_invocation_context().user_id


async def generate_artwork(
    ctx: Context,
    brief: CreativeBrief,
    *,
    slot: str = "artwork",
    attempt: int = 1,
    challenge_id: str,
    references: "list[types.Part] | References | None" = None,
    reference_labels: list[str] | None = None,
    marks: str = NO_MARKS,
    keep_aspect: bool = False,
) -> ArtifactReference:
    """One paid image, settled in the ledger. `marks` is the brand guard appended to the
    prompt; workflows that print their own words in the image (comics, toy boxes) pass
    TEXT_ONLY_MARKS so the quoted words are allowed but logos still are not.

    `references` is a list of image parts (labelled as approved product references) or a
    photos.References with its own labels. `keep_aspect` sends no aspect ratio, so an edit
    keeps the shape of the input photo."""
    if isinstance(references, References):
        reference_labels = references.labels
        references = references.parts or None
    svc = get_services()
    model = svc.settings.image_model_for(challenge_id)
    key = operation_key(ctx, slot, attempt)
    user_id = _user_id(ctx)
    svc.ledger.ensure_wallet(user_id, svc.default_image_limit)
    try:
        op = svc.ledger.reserve(
            operation_key=key, employee_id=user_id, creation_id=ctx.session.id,
            attempt=attempt, model=model, price_usd=IMAGE_PRICE_USD.get(model, 0.067),
        )
    except QuotaExceeded as e:
        raise ImageNotGenerated("This session hit its spending cap (FESTIVE_BUDGET_USD) or image limit (FESTIVE_MAX_IMAGES). Raise it in .env and restart to keep going.") from e

    if op.status == "completed":
        log.info("reusing completed image operation %s", key)
        return ArtifactReference(filename=op.artifact_filename, version=op.artifact_version,
                                 mime_type=_MIME_BY_EXT[op.artifact_filename.rsplit(".", 1)[-1]])
    if op.status in ("dispatched", "uncertain"):
        raise NeedsReconciliation(f"An earlier attempt at this image ({op.status}) may have been "
                                  "charged, so it was not sent again.")
    if op.status in ("failed_no_charge", "failed_billable"):
        raise ImageNotGenerated(f"Image attempt {attempt} already failed ({op.status}).")

    svc.ledger.mark_dispatched(key)
    try:
        result = await svc.images.generate(
            prompt=f"{brief.image_prompt.strip()} {marks}",
            aspect_ratio=None if keep_aspect else brief.aspect_ratio, model=model,
            operation_key=key, references=references, reference_labels=reference_labels,
        )
    except ImagePolicyBlock as e:
        svc.ledger.billed_failure(key, f"policy_block: {e}")
        raise ImageNotGenerated("The image request was blocked by the safety filter. Try a "
                                "different description; no retry was attempted.") from e
    except ImageProviderError as e:
        (svc.ledger.billed_failure if e.billed else svc.ledger.release)(key, str(e))
        log.warning("image call failed for %s on %s: %s", key, model, e)
        raise ImageNotGenerated(_explain(str(e), model)) from e
    except AmbiguousImageOutcome as e:
        svc.ledger.mark_uncertain(key, str(e))
        log.warning("image call outcome unknown for %s on %s: %s", key, model, e)
        raise NeedsReconciliation(
            "The image service didn't answer in time. It may still have charged for the "
            "request, so I didn't retry automatically. Run the challenge again if you like.") from e

    # Gemini image models return JPEG; keep the real type in the filename.
    filename = f"{slot}.{_EXT_BY_MIME[result.mime_type]}"
    ref = await save_output(ctx, challenge_id, filename, result.data, result.mime_type,
                            custom_metadata={"operation_key": key, "model": model})
    svc.ledger.complete(key, filename=filename, version=ref.version,
                        provider_request_id=result.provider_request_id)
    return ref


def _explain(err: str, model: str) -> str:
    """Turn a provider error into something a person can act on."""
    low = err.lower()
    if "not found" in low or "404" in low or "not supported" in low:
        return (f"The image model '{model}' isn't available with your credentials. Set "
                "FESTIVE_TEST_ALL_LITE=1 or a FESTIVE_IMAGE_MODEL_<CHALLENGE> override in .env.")
    if "permission" in low or "403" in low or "api key" in low or "401" in low:
        return "Your credentials were refused by the image service. Run `uv run festive-doctor`."
    if "no image in response" in low:
        return ("The model answered without an image (this happens with some prompts). "
                "Try again with a different description.")
    return "The image service could not create this image. Try again in a moment."
