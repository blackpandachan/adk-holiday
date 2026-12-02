// Your photos: one drop tile per slot the workflow declares (registry "photos"), sent as
// photo_<role> fields. Nano Banana sees each one with a label saying what it is and what to keep.
// Also "Edit in Photo Booth": any result image becomes the photo to edit.
const ACCEPT = "image/png,image/jpeg,image/webp";
const MAX_MB = 7;

function photoTile(slot) {
  const input = h("input", { type: "file", accept: ACCEPT, id: `ph-${slot.role}`, "data-role": slot.role, hidden: true });
  const preview = h("img", { class: "ph-preview", alt: "", hidden: true });
  const clear = h("button", { type: "button", class: "ph-clear", title: "Remove photo", hidden: true }, "✕");
  const tile = h("label", { class: "ph-tile", for: input.id, title: slot.hint },
    input, preview,
    h("span", { class: "ph-plus", "aria-hidden": "true" }, "+"),
    h("span", { class: "ph-label" }, slot.label),
    h("small", { class: "ph-hint" }, slot.hint),
    clear);
  const show = file => {
    if (file && file.size > MAX_MB * 1024 * 1024) {
      input.value = "";
      tile.dataset.error = `Larger than ${MAX_MB} MB`;
      return;
    }
    delete tile.dataset.error;
    if (preview.src.startsWith("blob:")) URL.revokeObjectURL(preview.src);
    preview.hidden = clear.hidden = !file;
    tile.classList.toggle("filled", !!file);
    if (file) preview.src = URL.createObjectURL(file);
  };
  input.addEventListener("change", () => show(input.files[0]));
  clear.addEventListener("click", e => { e.preventDefault(); input.value = ""; show(null); });
  tile.addEventListener("dragover", e => { e.preventDefault(); tile.classList.add("drag"); });
  tile.addEventListener("dragleave", () => tile.classList.remove("drag"));
  tile.addEventListener("drop", e => {
    e.preventDefault();
    tile.classList.remove("drag");
    const f = [...e.dataTransfer.files].find(f => ACCEPT.includes(f.type));
    if (f) setPhoto(slot.role, f);
  });
  tile.setFile = f => {
    const dt = new DataTransfer();
    dt.items.add(f);
    input.files = dt.files;
    show(f);
  };
  return tile;
}

function renderPhotoSlots(wf) {
  const box = $("#photo-slots");
  const slots = wf.photos || [];
  box.replaceChildren(...slots.map(photoTile));
  box.hidden = !slots.length;
  // Workflows with an upload but no photo slots (a card file for Snowball Showdown) keep the plain input.
  $("#photo").hidden = !!slots.length;
  const label = slots.length > 1 ? "Your photos (optional)" : "Your photo (optional)";
  $("#upload-label").replaceChildren(label, typeof tip === "function" ? tip(uiHint("photo")) : "");
}

function setPhoto(role, file) {
  const tile = $(`#ph-${role}`)?.closest(".ph-tile");
  if (tile) tile.setFile(file);
}

function appendPhotos(body) {
  const slots = current.wf.photos || [];
  if (!slots.length) {
    const photo = $("#photo").files[0];
    if (photo) body.append("photo", photo);
    return;
  }
  for (const s of slots) {
    const f = $(`#ph-${s.role}`)?.files[0];
    if (f) body.append(`photo_${s.role}`, f);
  }
}

async function editInBooth(url, name = "result.png") {
  const res = await fetch(url);
  if (!res.ok) return;
  const blob = await res.blob();
  const file = new File([blob], name.split("/").pop(), { type: blob.type || "image/png" });
  openWorkflow("photo_booth");
  setPhoto("source", file);
}
