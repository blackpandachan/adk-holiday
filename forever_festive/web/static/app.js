// North Pole Workshop: a small, dependency-free front end over the ADK workflows.
const $ = (s, el = document) => el.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) el.append(kid);
  return el;
};

const EMOJI = { sneaker_lab: "👟", holiday_legends: "🃏", multiverse: "🌀", ugly_sweater: "🧶", snow_globe: "🔮" };
const ELVES = { "Workshop desk": "📋", Jingle: "🎨", Stitch: "🖌️", Tinsel: "✍️", Frost: "🧊", Bow: "🎁", You: "🙋", Join: "🔗", Elf: "🧝" };
let INFO = null;
let current = null; // { wf, runId, source }

// ---------- tabs ----------
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach(t => (t.hidden = t.id !== `tab-${name}`));
  $("#run").hidden = true;
  if (name === "gallery") loadGallery();
  history.replaceState(null, "", `#${name}`);
}
document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#back").addEventListener("click", () => showTab("studio"));

// ---------- boot ----------
async function boot() {
  INFO = await (await fetch("api/info")).json();
  const st = $("#status");
  st.append(
    h("span", { class: INFO.auth_ok ? "ok" : "warn" }, `● ${INFO.auth}`),
    INFO.fake_images ? h("span", { class: "warn" }, " · Practice mode: placeholder images, nothing is billed") : "",
    h("span", {}, ` · Spending cap $${INFO.cap_usd.toFixed(2)} per session`),
  );
  $("#outdir").textContent = INFO.output_dir;
  renderCards();
  renderAdvent();
  const tab = location.hash.slice(1);
  if (tab.startsWith("day-")) openDoor(+tab.slice(4));
  else showTab(["advent", "gallery"].includes(tab) ? tab : "studio");
}

function renderCards() {
  const box = $("#cards");
  for (const wf of INFO.workflows) {
    box.append(h("button", { class: "card", onclick: () => openWorkflow(wf.id) },
      h("span", { class: "emoji" }, EMOJI[wf.id] || "🎄"),
      h("h3", {}, wf.title),
      h("p", { class: "tagline" }, wf.tagline),
      h("p", { class: "blurb" }, wf.blurb),
      h("span", { class: "cost" }, wf.cost),
      h("div", { class: "chips" }, wf.patterns.map(p => h("span", { class: "chip" }, p))),
    ));
  }
}

function renderAdvent() {
  const today = new Date();
  const day = today.getMonth() === 11 ? today.getDate() : 0;
  const box = $("#advent");
  for (const door of INFO.advent) {
    const wf = INFO.workflows.find(w => w.id === door.workflow);
    box.append(h("button", { class: `door${door.day === day ? " today" : ""}`, onclick: () => openDoor(door.day),
      "aria-label": `Day ${door.day}: ${door.title}` },
      h("span", { class: "day" }, door.day),
      h("span", { class: "what" }, door.title),
      h("span", { class: "wf" }, `${EMOJI[wf.id]} ${wf.title}`),
    ));
  }
}

function openDoor(day) {
  const door = INFO.advent.find(d => d.day === day);
  if (!door) return showTab("advent");
  openWorkflow(door.workflow, door.preset, `Day ${day}: ${door.title}`);
  history.replaceState(null, "", `#day-${day}`);
}

// ---------- workflow page ----------
function fieldInput(f, value) {
  const id = `f-${f.name}`;
  const v = value ?? f.default ?? "";
  let input;
  if (f.type === "select") {
    input = h("select", { id, name: f.name },
      f.options.map(o => h("option", { value: o, selected: o === v || (v === "" && o === f.options[0]) },
        o === "" ? "Surprise me" : o === "surprise" ? "🎲 Surprise me" : o)));
    if (v && !f.options.includes(v)) input.append(h("option", { value: v, selected: true }, v));
  } else if (f.type === "textarea") {
    input = h("textarea", { id, name: f.name, placeholder: f.placeholder || "", maxlength: 500 });
    input.value = v;
  } else if (f.type === "bool") {
    input = h("input", { id, name: f.name, type: "checkbox", checked: !!v });
    return h("label", { class: "field check" }, input, h("span", {}, f.label));
  } else if (f.type === "number") {
    input = h("input", { id, name: f.name, type: "number", min: f.min, max: f.max, value: v });
  } else {
    input = h("input", { id, name: f.name, type: "text", placeholder: f.placeholder || "", value: Array.isArray(v) ? v.join(", ") : v, maxlength: 120 });
  }
  return h("label", { class: "field", for: id }, h("span", { class: "label" }, f.label), input);
}

function openWorkflow(id, preset = {}, heading = null) {
  const wf = INFO.workflows.find(w => w.id === id);
  if (current?.source) current.source.close();
  current = { wf };
  document.querySelectorAll(".tab").forEach(t => (t.hidden = true));
  $("#run").hidden = false;
  $("#run-title").textContent = `${EMOJI[wf.id]} ${heading || wf.title}`;
  $("#run-tagline").textContent = heading ? `${wf.title}: ${wf.tagline}` : wf.tagline;
  $("#run-blurb").textContent = wf.blurb;
  $("#cost").textContent = wf.cost;
  const fields = $("#fields");
  fields.replaceChildren(...wf.fields.map(f => fieldInput(f, preset[f.name])));
  $("#upload-wrap").hidden = !wf.upload;
  $("#upload-hint").textContent = wf.upload || "";
  $("#photo").value = "";
  $("#patterns").replaceChildren(...wf.patterns.map(p => h("li", {}, p)));
  $("#plan").replaceChildren(...wf.steps.map(s => h("li", {}, s)));
  resetLive();
  $("#make").disabled = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetLive() {
  document.body.dataset.run = "";
  if (current?.source) current.source.close();
  $("#timeline").replaceChildren(h("p", { class: "empty" }, "The elves are waiting for your order."));
  $("#trace").replaceChildren();
  $("#spend").textContent = "";
  $("#ask").hidden = true;
  $("#result").hidden = true;
  $("#result").replaceChildren();
}

function readForm() {
  const out = {};
  for (const f of current.wf.fields) {
    const el = $(`#f-${f.name}`);
    if (f.type === "bool") out[f.name] = el.checked;
    else if (f.type === "number") out[f.name] = el.value === "" ? null : Number(el.value);
    else if (f.type === "tags") out[f.name] = el.value.split(",").map(s => s.trim()).filter(Boolean);
    else out[f.name] = el.value.trim();
  }
  return out;
}

$("#form").addEventListener("submit", async e => {
  e.preventDefault();
  resetLive();
  $("#make").disabled = true;
  $("#timeline").replaceChildren(working("Sending your order to the workshop"));
  const body = new FormData();
  body.append("workflow", current.wf.id);
  body.append("form", JSON.stringify(readForm()));
  const photo = $("#photo").files[0];
  if (photo) body.append("photo", photo);
  const res = await fetch("api/runs", { method: "POST", body });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    addEvent({ kind: "error", text: err.detail || "Could not start" });
    $("#make").disabled = false;
    return;
  }
  current.runId = (await res.json()).run_id;
  current.lastSeq = -1;
  listen();
});

function working(text) {
  return h("div", { class: "working", id: "working" }, h("span", {}, "❄️"), h("span", { class: "dots" }, text));
}

function listen() {
  const src = new EventSource(`api/runs/${current.runId}/events?after=${current.lastSeq}`);
  current.source = src;
  src.onmessage = m => {
    const ev = JSON.parse(m.data);
    current.lastSeq = ev.seq;
    addEvent(ev);
  };
  src.addEventListener("status", m => {
    src.close();
    current.source = null;
    const { status } = JSON.parse(m.data);
    $("#working")?.remove();
    if (status !== "waiting") $("#make").disabled = false;
  });
  src.onerror = () => {
    // A dropped connection while the run is still going: pick up where we left off.
    src.close();
    if (current.source === src) setTimeout(() => { if (current.source === src) listen(); }, 1500);
  };
}

function addEvent(ev) {
  const tl = $("#timeline");
  $(".empty", tl)?.remove();
  $("#working")?.remove();
  const row = (who, what, msg, extra = "", cls = "") => h("div", { class: `ev ${cls}` },
    h("span", { class: "avatar" }, ELVES[who] || "🧝"),
    h("div", {}, h("div", {}, h("span", { class: "who" }, who), what ? h("span", { class: "what" }, ` · ${what}`) : ""),
      msg ? h("div", { class: "msg" }, msg) : ""),
    h("span", { class: "ms" }, extra));
  switch (ev.kind) {
    case "message":
      tl.append(row("Workshop desk", "", ev.text, `${ev.t}s`));
      break;
    case "step":
      tl.append(row(ev.who, ev.what, "", `${(ev.ms / 1000).toFixed(1)}s`));
      $("#trace").append(h("details", {}, h("summary", {}, `${ELVES[ev.who] || ""} ${ev.who} · ${ev.node} · ${(ev.ms / 1000).toFixed(1)}s`),
        h("pre", {}, typeof ev.output === "string" ? ev.output : JSON.stringify(ev.output, null, 1))));
      break;
    case "artifact":
      if (!ev.filename.startsWith("your-")) $("#trace").append(h("div", { class: "chip" }, `Saved ${ev.filename} (v${ev.version})`));
      break;
    case "ask":
      showAsk(ev);
      break;
    case "you":
      tl.append(row("You", "your pick", ev.text, `${ev.t}s`, "you"));
      break;
    case "result":
      showResult(ev);
      break;
    case "done":
      document.body.dataset.run = "done";
      $("#spend").textContent = `Spent: ${ev.spend.images} image(s), about $${ev.spend.usd.toFixed(2)}`
        + (ev.spend.models.length ? ` on ${ev.spend.models.join(", ")}` : "") + ".";
      tl.append(row("Bow", "all wrapped", "Done! Everything is also saved in your output folder.", `${ev.t}s`));
      break;
    case "error":
      document.body.dataset.run = "error";
      tl.append(row("Elf", "something went wrong", ev.text, "", "error"));
      break;
  }
  if (!["done", "error", "ask", "result"].includes(ev.kind)) tl.append(working("The elves are working"));
}

function showAsk(ev) {
  const box = $("#ask");
  box.hidden = false;
  const p = ev.payload || {};
  const concepts = p.options?.concepts || [];
  const scores = Object.fromEntries((p.verdicts || []).map(v => [v.concept_id, v]));
  $("#ask-text").textContent = concepts.length ? "Frost has judged the three designs. Pick your champion (no image is made until you do):" : ev.text;
  $("#ask-options").replaceChildren(...concepts.map(c => h("button", { class: "opt", type: "button", onclick: () => reply(c.concept_id) },
    scores[c.concept_id] ? h("span", { class: "score" }, `Ugliness ${scores[c.concept_id].ugliness}/10${p.favourite === c.concept_id ? " ⭐" : ""}`) : "",
    h("b", {}, `${c.concept_id}) ${c.title}`), h("div", {}, c.description),
    scores[c.concept_id] ? h("small", { class: "what" }, `Frost: ${scores[c.concept_id].comment}`) : "")),
    ...(concepts.length ? [h("button", { class: "opt", type: "button", onclick: () => reply("cancel") }, h("b", {}, "Cancel"), h("div", {}, "Stop here. Nothing is spent."))] : []));
  $("#ask-input").focus();
}

$("#ask-form").addEventListener("submit", e => { e.preventDefault(); const v = $("#ask-input").value.trim(); if (v) reply(v); });

async function reply(text) {
  $("#ask").hidden = true;
  $("#ask-input").value = "";
  const res = await fetch(`api/runs/${current.runId}/reply`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
  if (!res.ok) return addEvent({ kind: "error", text: "That answer could not be sent." });
  $("#timeline").append(working("The elves are working"));
  listen();
}

function fileUrl(ref) {
  return `api/runs/${current.runId}/files/${encodeURIComponent(ref.filename)}?version=${ref.version}`;
}

function showResult(ev) {
  const r = ev.result;
  const box = $("#result");
  box.hidden = false;
  const main = fileUrl(r.artwork);
  const extras = (r.extra_artifacts || []).filter(a => a && !a.filename.startsWith("your-"));
  box.replaceChildren(
    h("h3", {}, `✨ ${r.title}`),
    h("a", { href: main, target: "_blank" }, h("img", { class: "hero", src: main, alt: r.title })),
    r.description ? h("p", { class: "blurb" }, r.description) : "",
    extras.length ? h("div", { class: "thumbs" }, extras.map(a => h("a", { href: fileUrl(a), target: "_blank" },
      h("img", { src: fileUrl(a), alt: a.filename, loading: "lazy" }), a.filename))) : "",
    h("div", { class: "downloads" },
      h("a", { href: `${main}&download=1` }, `⬇ Download ${r.artwork.filename}`),
      extras.map(a => h("a", { href: `${fileUrl(a)}&download=1` }, `⬇ ${a.filename}`))),
  );
}

// ---------- gallery ----------
async function loadGallery() {
  const { items } = await (await fetch("api/gallery")).json();
  const box = $("#gallery");
  if (!items.length) return box.replaceChildren(h("p", { class: "empty" }, "Nothing yet. Open a door and make something!"));
  const finals = items.filter(i => i.final);
  box.replaceChildren(...(finals.length ? finals : items).map(i => h("figure", {},
    h("a", { href: i.url, target: "_blank" }, h("img", { src: i.url, alt: i.name, loading: "lazy" })),
    h("figcaption", {}, h("span", {}, `${EMOJI[i.workflow] || ""} ${i.name}`), h("a", { href: i.url, download: "" }, "⬇")))));
}

// ---------- snow ----------
(function snow() {
  const c = $("#snow");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const ctx = c.getContext("2d");
  let flakes = [];
  const resize = () => {
    c.width = innerWidth; c.height = innerHeight;
    flakes = Array.from({ length: Math.min(140, Math.floor(innerWidth / 9)) }, () => ({
      x: Math.random() * c.width, y: Math.random() * c.height, r: 0.6 + Math.random() * 2.2,
      s: 0.3 + Math.random() * 0.9, d: Math.random() * Math.PI * 2 }));
  };
  addEventListener("resize", resize); resize();
  (function tick() {
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.fillStyle = "rgba(255,255,255,.75)";
    for (const f of flakes) {
      f.y += f.s; f.d += 0.01; f.x += Math.sin(f.d) * 0.4;
      if (f.y > c.height) { f.y = -4; f.x = Math.random() * c.width; }
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2); ctx.fill();
    }
    requestAnimationFrame(tick);
  })();
})();

boot();
