"""Your photos as Nano Banana context: reference images, edits and multi-image composition.

Each workflow declares named photo slots (the star, a sidekick, a place, a product...). The
person attaches up to one image per slot; each is saved as a session artifact named
``your-<role>.<ext>`` and handed to the image model with a label saying what it is and what to
keep, following Google's consistent-imagery notebook ("- Image 1: ...", "- Image 2: ...").
Nano Banana 2 / 2.1 accept up to 14 input images; we use at most four per call.

How images reach a workflow:
- Our web app sends the form JSON with ``"photos": ["star", "place"]`` naming the slot of
  each attached image, in order.
- In ``adk web`` you attach images with the paperclip. Without a ``photos`` list they fill the
  slots in the order listed for that workflow (the first image is the first slot, and so on).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from google.genai import types

UPLOAD_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
MAX_UPLOAD_BYTES = 7 * 1024 * 1024
MAX_PHOTOS = 4


@dataclass(frozen=True)
class PhotoSlot:
    role: str  # slot key: "star", "place", ...
    label: str  # short UI label
    hint: str  # one line for the form and the FAQ
    prompt_label: str  # what the image model is told this image is and what to keep

    def public(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k != "prompt_label"}


# Reusable slots. Labels say what to preserve, which is what makes an edit or a composition
# keep the person's pet looking like their pet.
STAR = PhotoSlot(
    "star", "You, a pet or a toy", "A selfie, your pet or a favourite toy becomes the star.",
    "The STAR: a person, pet or toy. Keep their face, markings and likeness clearly recognisable, "
    "restyled to fit the scene.")
SIDEKICK = PhotoSlot(
    "sidekick", "Sidekick", "A pet, a plush or a colleague's mascot to tag along.",
    "The SIDEKICK: a pet, toy or mascot who appears next to the star. Keep their look and "
    "markings recognisable.")
PLACE = PhotoSlot(
    "place", "A place", "Your office, desk, street or hometown, used as the setting.",
    "The PLACE: use this location as the setting. Keep its recognisable layout, architecture and "
    "landmarks, dressed for the holiday.")
PRODUCT = PhotoSlot(
    "product", "A product", "Any product to use instead of a catalog shoe.",
    "The PRODUCT: keep its exact shape, proportions, construction details and materials.")
INSPIRATION = PhotoSlot(
    "inspiration", "Inspiration", "A pattern, a sweater, a photo whose colours you love.",
    "The INSPIRATION: borrow only its colours, patterns and textures. Do not copy its objects, "
    "logos or text into the image.")


FIGURINES = PhotoSlot(
    "figurines", "Figurines", "People or pets who appear as tiny figurines.",
    "The FIGURINES: the people, pets or toys in this photo appear as tiny painted figurines. Keep "
    "each one recognisable (hair, fur, markings, outfit colours).")
WEARER = PhotoSlot(
    "wearer", "Who wears it", "You, your pet or a toy modelling the sweater.",
    "The WEARER: this person, pet or toy wears the sweater. Keep their face, fur, markings and "
    "likeness recognisable; replace only their top with the sweater.")
ACCESSORY = PhotoSlot(
    "accessory", "An accessory", "A real object (your mug, headphones, a plant) made into a toy accessory.",
    "The ACCESSORY: a real object that becomes a tiny toy accessory in the tray. Keep its shape "
    "and colours.")
ACCESSORY_2 = PhotoSlot(
    "accessory_2", "Another accessory", "A second real object to shrink into a tiny toy prop.",
    "The SECOND ACCESSORY: another real object that becomes a tiny toy accessory in the tray. "
    "Keep its shape and colours.")
CAST = [PhotoSlot(
    f"cast_{i}", f"Cast member {i}", "A colleague (with their OK), a pet or a toy to draw in every panel.",
    f"CAST MEMBER {i}: draw this person, pet or toy as a cartoon character who looks the same in "
    "every panel. Keep their recognisable features, hair or fur and outfit colours.")
    for i in (1, 2, 3)]
SOURCE = PhotoSlot(
    "source", "Photo to edit", "Any photo: a pet, a desk, a team picture, or a result from another workflow.",
    "The SOURCE photo to edit. Keep everything not mentioned in the task exactly as it is: "
    "people's faces, pets, composition, framing and lighting.")
ADD = [PhotoSlot(
    f"add_{i}", f"Add this in ({i})", "Something to blend into the photo: a pet, a person, a product, a hat.",
    f"ADD-IN {i}: an element to place into the SOURCE photo. Keep its look recognisable and match "
    "the SOURCE photo's lighting, perspective and grain.")
    for i in (1, 2)]


def public(slots: list[PhotoSlot]) -> list[dict]:
    return [s.public() for s in slots]


def _roles_from(raw: Any) -> list[str] | None:
    if not isinstance(raw, types.Content):
        return None
    text = "".join(p.text or "" for p in (raw.parts or []))
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    roles = data.get("photos") if isinstance(data, dict) else None
    if isinstance(roles, list) and all(isinstance(r, str) for r in roles):
        return roles
    return None


def extract_photos(raw: Any, slots: list[PhotoSlot]) -> dict[str, types.Part]:
    """Attached images by slot role. Raises ValueError with a user-safe message."""
    if not isinstance(raw, types.Content) or not slots:
        return {}
    images = [p for p in (raw.parts or []) if p.inline_data and p.inline_data.data]
    if not images:
        return {}
    if len(images) > min(len(slots), MAX_PHOTOS):
        raise ValueError(f"Attach at most {len(slots)} images here "
                         f"({', '.join(s.label.lower() for s in slots)}).")
    known = {s.role for s in slots}
    roles = _roles_from(raw) or [s.role for s in slots][: len(images)]
    if len(roles) != len(images) or len(set(roles)) != len(roles) or not set(roles) <= known:
        raise ValueError(f"Photo slots must be some of: {', '.join(sorted(known))}.")
    out = {}
    for role, part in zip(roles, images):
        blob = part.inline_data
        if blob.mime_type not in UPLOAD_MIME:
            raise ValueError("Use PNG, JPEG or WebP images.")
        if len(blob.data) > MAX_UPLOAD_BYTES:
            raise ValueError("An attached image is larger than 7 MB.")
        out[role] = part
    return out


def state_key(challenge: str) -> str:
    return f"{challenge}_photos"


async def save_photos(ctx, challenge: str, photos: dict[str, types.Part]) -> dict[str, dict]:
    """Save each photo as ``your-<role>.<ext>`` (local only) and return state-ready refs."""
    from .outputs import save_output

    saved = {}
    for role, part in photos.items():
        blob = part.inline_data
        ref = await save_output(ctx, challenge, f"your-{role}.{UPLOAD_MIME[blob.mime_type]}",
                                blob.data, blob.mime_type)
        saved[role] = ref.model_dump()
    return saved


@dataclass
class References:
    """Image parts plus their labels, in the order the model will see them."""
    parts: list[types.Part]
    labels: list[str]

    def __bool__(self) -> bool:
        return bool(self.parts)

    def add(self, part: types.Part | None, label: str) -> "References":
        if part is not None:
            self.parts.append(part)
            self.labels.append(label)
        return self

    def index_of(self, label_prefix: str) -> int | None:
        """1-based image number of the first label starting with label_prefix."""
        for i, label in enumerate(self.labels, start=1):
            if label.startswith(label_prefix):
                return i
        return None


async def load_references(ctx, challenge: str, slots: list[PhotoSlot],
                          roles: list[str] | None = None) -> References:
    """Load the saved photos for these slots (in slot order) with their labels."""
    saved = ctx.state.get(state_key(challenge)) or {}
    refs = References([], [])
    for slot in slots:
        if roles is not None and slot.role not in roles:
            continue
        ref = saved.get(slot.role)
        if not ref:
            continue
        part = await ctx.load_artifact(ref["filename"], version=ref["version"])
        refs.add(part, slot.prompt_label)
    return refs


def has(ctx_state, challenge: str, role: str) -> bool:
    return role in (ctx_state.get(state_key(challenge)) or {})
