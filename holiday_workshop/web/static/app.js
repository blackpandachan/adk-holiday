// North Pole Workshop: a small, dependency-free front end over the ADK workflows.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== "") el.append(kid);
  return el;
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const FAST = new URLSearchParams(location.search).has("fast"); // ?fast: quick replays (screenshots)

const EMOJI = { sneaker_lab: "👟", holiday_legends: "🃏", multiverse: "🌀", ugly_sweater: "🧶", snow_globe: "🔮", action_figure: "🦸", holiday_comic: "💬", card_pack: "🎴", snowball_showdown: "☃️", photo_booth: "📸", nice_list: "🎁" };
const ELVES = { "Workshop desk": "📋", Jingle: "🎨", Stitch: "🖌️", Tinsel: "✍️", Frost: "🧊", Bow: "🎁", You: "🙋", Join: "🔗", Elf: "🧝", Spin: "🌀", Santa: "🎅", "Mrs. Claus": "🤶" };
let INFO = null;
let current = null; // { wf, runId, source, replay }
let replayToken = 0;

const wfById = id => INFO.workflows.find(w => w.id === id);
const demoFor = id => (INFO.demos || {})[id];

// ---------- navigation ----------
function setHash(hash) {
  if (location.hash !== `#${hash}`) history.pushState(null, "", `#${hash}`);
}

function showTab(name, push = true) {
  endTour();
  stopReplay();
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  $$(".tab").forEach(t => (t.hidden = t.id !== `tab-${name}`));
  $("#run").hidden = true;
  if (name === "gallery") loadGallery();
  if (name === "runs") { loadRuns(); if (INFO) refreshAdkBox(); }
  if (push) setHash(name);
  window.scrollTo({ top: 0 });
}

function route() {
  const hash = decodeURIComponent(location.hash.slice(1));
  const [head, a, b] = hash.split("/");
  if (head.startsWith("day-")) return openDoor(+head.slice(4), false);
  if (head === "w" && a && wfById(a)) return openWorkflow(a, {}, null, false);
  if (head === "demo" && a && wfById(a)) return playDemo(a, false);
  if (head === "run" && a && b) return openSaved(a, b, false);
  if (head === "tour") return startTour();
  showTab(["advent", "gallery", "runs", "help"].includes(head) ? head : "studio", false);
  if (head === "help" && a) document.getElementById(`faq-${a}`)?.setAttribute("open", "");
}
addEventListener("popstate", () => { endTour(); route(); });

$$(".tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#back").addEventListener("click", () => showTab("studio"));
document.addEventListener("click", e => {
  const go = e.target.closest("[data-goto]");
  if (go) { e.preventDefault(); showTab(go.dataset.goto); }
});

// ---------- boot ----------
async function boot() {
  INFO = await (await fetch("api/info")).json();
  const st = $("#status");
  st.append(
    h("span", { class: INFO.auth_ok ? "ok" : "warn" }, INFO.auth_ok ? "● Ready" : "● No credentials"),
    h("span", { class: "detail" }, INFO.auth),
    INFO.fake_images ? h("span", { class: "warn" }, "Practice mode: placeholder images, nothing billed") : "",
    h("span", {}, `Cap $${INFO.cap_usd.toFixed(2)} per run`),
  );
  st.title = INFO.auth;
  $("#outdir").textContent = INFO.output_dir;
  $("#adk-cmd").textContent = INFO.adk_web;
  $("#copy-adk").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(INFO.adk_web); $("#copy-adk").textContent = "Copied"; }
    catch { $("#copy-adk").textContent = "Select and copy"; }
    setTimeout(() => ($("#copy-adk").textContent = "Copy"), 1600);
  });
  $("#start-adk").addEventListener("click", async () => { await startDevUi(); refreshAdkBox(); });
  refreshAdkBox();
  const firstDemo = INFO.workflows.find(w => demoFor(w.id));
  $("#hero-demo").hidden = !firstDemo;
  $("#hero-demo").addEventListener("click", () => playDemo(pickHeroDemo()));
  $("#hero-tour").hidden = !firstDemo;
  $("#hero-tour").addEventListener("click", () => startTour());
  $("#make").title = uiHint("make");
  $("#demo").title = uiHint("demo");
  $("#behind-tip").replaceWith(tip(uiHint("behind")));
  $("#graph-tip").replaceWith(tip(uiHint("graph")));
  renderCards();
  renderAdvent();
  renderShowcase();
  route();
}

function pickHeroDemo() {
  const ids = INFO.workflows.map(w => w.id).filter(demoFor);
  return ids.includes("holiday_legends") ? "holiday_legends" : ids[0];
}

function coverOf(id) {
  const d = demoFor(id);
  return d?.cover || null;
}
// Card-game tiles have no recorded demo: use the bosses' raw portraits (small static JPEGs).
const ART_FALLBACK = { card_pack: "api/cards/bosses/befana/art.jpg", snowball_showdown: "api/cards/bosses/krampus/art.jpg" };
const artOf = id => demoFor(id)?.art || coverOf(id) || ART_FALLBACK[id] || null;

function renderShowcase() {
  const box = $("#showcase");
  const ids = INFO.workflows.map(w => w.id).filter(coverOf);
  if (!ids.length) { box.hidden = true; return; }
  const order = ["holiday_legends", "action_figure", "sneaker_lab", "holiday_comic", "ugly_sweater", "snow_globe", "multiverse"].filter(i => ids.includes(i));
  box.replaceChildren(...order.slice(0, 3).map((id, i) => h("button", {
    class: `fan fan-${i}`, title: `Watch the ${wfById(id).title} demo`, onclick: () => playDemo(id) },
    h("img", { src: coverOf(id), alt: `${wfById(id).title} example`, loading: i ? "lazy" : "eager" }),
    h("span", { class: "fan-label" }, "▶ ", wfById(id).title))));
}

function renderCards() {
  const box = $("#cards");
  INFO.workflows.forEach((wf, i) => {
    const cover = artOf(wf.id);
    const demo = demoFor(wf.id);
    box.append(h("article", { class: "card", style: `--i:${i}` },
      h("button", { class: "card-art", onclick: () => (wf.page ? (location.href = wf.page) : openWorkflow(wf.id)), "aria-label": `Open ${wf.title}` },
        cover ? h("img", { src: cover, alt: "", loading: "lazy" }) : h("span", { class: "emoji" }, EMOJI[wf.id] || "🎄"),
        h("span", { class: "num" }, String(i + 1).padStart(2, "0"))),
      h("div", { class: "card-body" },
        h("h3", {}, wf.title),
        h("p", { class: "tagline" }, wf.tagline),
        h("p", { class: "blurb" }, wf.blurb),
        h("div", { class: "chips" }, wf.patterns.slice(0, 3).map(p => h("span", { class: "chip" }, p))),
        h("div", { class: "card-actions" },
          wf.page ? h("a", { class: "primary small", href: wf.page }, "Play") : "",
          h("button", { class: wf.page ? "ghost small" : "primary small", onclick: () => openWorkflow(wf.id) }, wf.page ? "Quick run" : "Make one"),
          demo ? h("button", { class: "ghost small", onclick: () => playDemo(wf.id) }, "▶ Demo") : "",
          h("span", { class: "cost" }, wf.cost)))));
  });
}

function renderAdvent() {
  const today = new Date();
  const day = today.getMonth() === 11 ? today.getDate() : 0;
  const box = $("#advent");
  for (const door of INFO.advent) {
    const wf = wfById(door.workflow);
    box.append(h("button", { class: `door${door.day === day ? " today" : ""}${door.day < day ? " past" : ""}`,
      onclick: () => openDoor(door.day), "aria-label": `Day ${door.day}: ${door.title}` },
      h("span", { class: "day" }, door.day),
      door.day === day ? h("span", { class: "flag" }, "Today") : "",
      h("span", { class: "what" }, door.title),
      h("span", { class: "wf" }, `${EMOJI[wf.id]} ${wf.title}`),
    ));
  }
}

function openDoor(day, push = true) {
  const door = INFO.advent.find(d => d.day === day);
  if (!door) return showTab("advent");
  openWorkflow(door.workflow, door.preset, `Day ${day}: ${door.title}`, false);
  if (push) setHash(`day-${day}`);
}

// ---------- workflow page ----------
function fieldInput(f, value) {
  const id = `f-${f.name}`;
  const v = value ?? f.default ?? "";
  let input;
  if (f.type === "select") {
    input = h("select", { id, name: f.name },
      f.options.map(o => h("option", { value: o, selected: o === v || (v === "" && o === f.options[0]) },
        o === "" ? "Surprise me" : o === "surprise" ? "🎲 Surprise me" : f.labels?.[o] || o)));
    if (v && !f.options.includes(v)) input.append(h("option", { value: v, selected: true }, v));
    if (f.preview === "product") {
      const label = h("label", { class: "field", for: id }, h("span", { class: "label" }, f.label, tip(hintFor(f.name))), input);
      const card = h("div", { class: "product-peek" });
      const show = () => card.replaceChildren(...productPeek(input.value));
      input.addEventListener("change", show);
      show();
      return h("div", { class: "field" }, label, card);
    }
  } else if (f.type === "textarea") {
    input = h("textarea", { id, name: f.name, placeholder: f.placeholder || "", maxlength: 500 });
    input.value = Array.isArray(v) ? v.join(", ") : v;
  } else if (f.type === "bool") {
    input = h("input", { id, name: f.name, type: "checkbox", checked: v === true || v === "true" });
    return h("label", { class: "field check" }, input, h("span", {}, f.label), tip(hintFor(f.name)));
  } else if (f.type === "number") {
    input = h("input", { id, name: f.name, type: "number", min: f.min, max: f.max, value: v });
  } else {
    input = h("input", { id, name: f.name, type: "text", placeholder: f.placeholder || "", value: Array.isArray(v) ? v.join(", ") : v, maxlength: 120 });
  }
  return h("label", { class: "field", for: id }, h("span", { class: "label" }, f.label, tip(hintFor(f.name))), input);
}

// The chosen catalog product's real packshot, so people see what Stitch designs on.
function productPeek(pid) {
  const all = INFO?.products || [];
  const p = all.find(x => x.id === pid);
  if (!p) {
    const strip = all.filter(x => x.image).slice(0, 6);
    return [h("div", { class: "peek-strip", "aria-hidden": "true" },
      strip.map(x => h("img", { src: x.image, alt: "", loading: "lazy" }))),
      h("small", {}, `Surprise me picks one of ${all.length} real PUMA products.`)];
  }
  return [p.image ? h("img", { src: p.image, alt: `${p.name} reference packshot`, loading: "lazy" }) : "",
    h("div", {}, h("b", {}, p.name), h("small", {}, p.category),
      p.colorway ? h("small", {}, `As sold: ${p.colorway}`) : "",
      p.source_url ? h("a", { href: p.source_url, target: "_blank", rel: "noopener" }, "View on puma.com") : "")];
}

// ---------- hover help (hint text lives in help.js) ----------
function hintFor(name) {
  const hints = typeof FIELD_HINTS === "undefined" ? {} : FIELD_HINTS;
  return hints[`${current?.wf?.id}.${name}`] || hints[name] || "";
}
function tip(text) {
  if (!text) return "";
  return h("span", { class: "tip", tabindex: 0, role: "note", "aria-label": text, "data-tip": text,
    onclick: e => e.preventDefault() }, "?");
}
const uiHint = key => (typeof UI_HINTS === "undefined" ? "" : UI_HINTS[key] || "");

function openWorkflow(id, preset = {}, heading = null, push = true) {
  stopReplay();
  const wf = wfById(id);
  if (current?.source) current.source.close();
  current = { wf };
  $$(".tab").forEach(t => (t.hidden = true));
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", "false"));
  $("#run").hidden = false;
  $("#run").dataset.wf = wf.id;
  $("#run-title").replaceChildren(h("span", { class: "run-emoji" }, EMOJI[wf.id]), heading || wf.title);
  $("#run-tagline").textContent = heading ? `${wf.title}: ${wf.tagline}` : wf.tagline;
  $("#run-blurb").textContent = wf.blurb;
  $("#cost").textContent = wf.cost;
  $("#fields").replaceChildren(...wf.fields.map(f => fieldInput(f, preset[f.name])));
  $("#upload-wrap").hidden = !wf.upload;
  $("#upload-hint").textContent = wf.upload || "";
  $("#photo").value = "";
  renderPhotoSlots(wf);  // photos.js
  $("#patterns").replaceChildren(...wf.patterns.map(p => h("li", {}, p)));
  $("#plan").replaceChildren(...wf.steps.map(s => h("li", {}, s)));
  $("#demo").hidden = !demoFor(wf.id);
  $("#demo").onclick = () => { endTour(); playDemo(wf.id); };
  showGraph(wf.id);
  $("#replay-banner").hidden = true;
  $("#form").classList.remove("locked");
  resetLive();
  $("#make").disabled = false;
  if (push) setHash(`w/${wf.id}`);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetLive() {
  document.body.dataset.run = "";
  if (current?.source) current.source.close();
  $("#timeline").replaceChildren(h("p", { class: "empty" }, "The elves are waiting for your order."));
  $("#trace").replaceChildren();
  $("#spend").textContent = "";
  $("#adk-hint").hidden = true;
  $("#ask").hidden = true;
  $("#result").hidden = true;
  $("#result").replaceChildren();
  $("#progress").style.setProperty("--p", 0);
  current && (current.stepsSeen = 0);
  resetGraph();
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
  endTour();
  stopReplay();
  $("#replay-banner").hidden = true;
  resetLive();
  $("#make").disabled = true;
  $("#timeline").replaceChildren(working("Sending your order to the workshop"));
  const body = new FormData();
  body.append("workflow", current.wf.id);
  body.append("form", JSON.stringify(readForm()));
  appendPhotos(body);  // photos.js: photo_<slot> fields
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
  return h("div", { class: "working", id: "working" }, h("span", { class: "flake" }, "❄"), h("span", { class: "dots" }, text));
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

function progress() {
  const total = Math.max(current.wf.steps.length + 1, 3);
  current.stepsSeen = (current.stepsSeen || 0) + 1;
  $("#progress").style.setProperty("--p", Math.min(0.92, current.stepsSeen / total));
}

function addEvent(ev) {
  const tl = $("#timeline");
  $(".empty", tl)?.remove();
  if (ev.kind !== "error") lightGraph("__START__");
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
      progress();
      lightGraph(ev.node);
      tl.append(row(ev.who, ev.what, "", `${(ev.ms / 1000).toFixed(1)}s`));
      if (ev.output && typeof ev.output === "object" && ev.output.decisions) tl.append(decisionBars(ev.output));
      $("#trace").append(h("details", {}, h("summary", {}, h("span", {}, `${ELVES[ev.who] || ""} ${ev.who}`), h("code", {}, ev.node), h("span", { class: "ms" }, `${(ev.ms / 1000).toFixed(1)}s`)),
        h("pre", {}, typeof ev.output === "string" ? ev.output : JSON.stringify(ev.output, null, 1))));
      break;
    case "artifact":
      if (!ev.filename.startsWith("your-")) $("#trace").append(h("div", { class: "chip saved" }, `Saved ${ev.filename} · v${ev.version}`));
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
      $$("#graph-svg .next").forEach(n => n.classList.remove("next"));
      $(".graph-scroll")?.scrollTo({ left: 0, behavior: current.replay ? "auto" : "smooth" });
      $("#progress").style.setProperty("--p", 1);
      $("#spend").textContent = `Spent: ${ev.spend.images} image(s), about $${ev.spend.usd.toFixed(2)}`
        + (ev.spend.models.length ? ` on ${ev.spend.models.join(", ")}` : "") + ".";
      tl.append(row("Bow", "all wrapped", current.replay ? "Done! That is the whole run." : "Done! Everything is also saved in your output folder.", `${ev.t}s`, "done"));
      if (!current.replay) showAdkHint();
      if (!current.replay) confetti();
      break;
    case "error":
      document.body.dataset.run = "error";
      tl.append(row("Elf", "something went wrong", ev.text, "", "error"));
      break;
  }
  if (!["done", "error", "ask", "result"].includes(ev.kind)) tl.append(working(current.replay ? "Replaying" : "The elves are working"));
  if (TOUR.on && current.replay) (ev.kind === "result" ? $("#result") : tl.lastElementChild)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// Gemini Decisions API answers (nice_list, Santa's Gift Check): every judgment with its calibrated
// probabilities. The node's output names each question (out.questions) in the order it was asked.
const DECISION_LABELS = {};
// Below this confidence an answer is shown as a close call (yes/no: 65%, others: 50%).
const closeCall = a => a.confidence < (a.type === "noul" ? 0.65 : 0.5);
function decisionBars(out) {
  const d = out.decisions;
  const pct = p => `${Math.round(p * 100)}%`;
  const label = k => (out.labels || {})[k] || k.replaceAll("_", " ");
  const bar = (name, p, top) => h("div", { class: `dbar${top ? " dtop" : ""}` }, h("span", { class: "dname" }, name),
    h("span", { class: "dtrack" }, h("span", { class: "dfill", style: `width:${Math.max(2, p * 100)}%` })), h("span", { class: "dpct" }, pct(p)));
  const qnames = out.questions || DECISION_LABELS;
  const order = Object.keys(qnames);
  const rows = Object.entries(d.answers || {}).sort(([a], [b]) => order.indexOf(a) - order.indexOf(b)).map(([k, a]) => {
    const probs = a.type === "noul" ? [["yes", a.p_yes], ["no", 1 - a.p_yes]] : Object.entries(a.probabilities || {}).slice(0, 3);
    const answer = a.type === "noul" ? (a.p_yes >= 0.5 ? "yes" : "no") : a.type === "choice" ? label(a.choice) : a.level;
    const from = (out.about || {})[k];
    return h("div", { class: "drow" }, h("div", { class: "dq" }, h("b", {}, qnames[k] || k), h("span", { class: "dtype" }, a.type),
      from ? h("span", { class: "dfrom" }, `judged from ${from}`) : "",
      h("span", { class: "dans" }, answer, closeCall(a) ? h("small", { class: "dclose" }, " close call") : "")),
      probs.map(([n, p], i) => bar(label(n), p, a.type === "noul" ? (n === "yes") === (a.p_yes >= 0.5) : i === 0)));
  });
  return h("div", { class: "decisions" },
    h("div", { class: "dhead" }, h("span", {}, `⚖️ ${d.model}`), h("span", {}, `${d.input_tokens} input tokens · 0 output · $${(d.usd || 0).toFixed(5)}`)),
    rows, out.route ? h("div", { class: "droute" }, `Route → ${out.route}`, out.why ? h("small", {}, ` (${out.why})`) : "") : "");
}

function showAdkHint() {
  const hint = $("#adk-hint");
  hint.hidden = false;
  hint.replaceChildren("This run is a real ADK session. ",
    devUiLink(current.wf.id, current.runId, "Open it in the ADK dev UI ↗"),
    " for every event, the state and the graph (the workshop starts the dev UI for you if it is not running).");
}

const devUiUrl = (app, session) => `${INFO.adk_dev_ui}?app=${encodeURIComponent(app)}&session=${encodeURIComponent(session)}&userId=user`;

// ADK's dev UI (`adk web`) runs on its own port. Check it is up and reads the workshop's sessions,
// start it if not, then open the session.
const devUiLink = (app, session, text) =>
  h("a", { href: devUiUrl(app, session), target: "_blank", onclick: e => { e.preventDefault(); openInDevUi(app, session); } }, text);

async function adkStatus(app, session) {
  const q = app && session ? `?app_name=${encodeURIComponent(app)}&session=${encodeURIComponent(session)}` : "";
  return (await fetch(`api/adk-web${q}`)).json();
}

async function startDevUi() {
  const b = $("#start-adk");
  b.disabled = true; b.textContent = "Starting… (about 10 seconds)";
  try { return await (await fetch("api/adk-web/start", { method: "POST" })).json(); }
  finally { b.disabled = false; b.textContent = "Start ADK dev UI"; }
}

async function refreshAdkBox() {
  const st = await adkStatus();
  const state = $("#adk-state");
  state.className = `adk-state ${st.running ? "ok" : "warn"}`;
  state.textContent = st.running ? `● ADK dev UI is running on port ${st.port}` : `● ADK dev UI is not running (port ${st.port})`;
  $("#start-adk").hidden = st.running;
  $("#open-adk").hidden = !st.running;
  $("#open-adk").href = st.url;
  return st;
}

function devUiTrouble(st) {
  if (st.running && st.has_session === false)
    return `Something on port ${st.port} is an adk web without the workshop's sessions (a plain "adk web agents" keeps its own). Stop it, then use "Start ADK dev UI" in Runs & traces, or run:\n\n${st.command}`;
  return `The ADK dev UI did not start on port ${st.port}.${st.log_tail ? `\n\n${st.log_tail}` : ""}\n\nRun it yourself from the repo folder:\n\n${st.command}`;
}

async function openInDevUi(app, session) {
  const w = window.open("", "_blank");  // open now, while the click still counts, then point it at the dev UI
  if (w) w.document.body.textContent = "Opening ADK's dev UI…";
  let st = await adkStatus(app, session);
  if (!st.running) {
    if (w) w.document.body.textContent = "Starting ADK's dev UI (about 10 seconds)…";
    await startDevUi();
    st = await adkStatus(app, session);
    refreshAdkBox();
  }
  if (st.running && st.has_session !== false) {
    if (w) { w.opener = null; w.location.href = devUiUrl(app, session); } else window.open(devUiUrl(app, session), "_blank");
    return;
  }
  if (w) w.close();
  showTab("runs");
  refreshAdkBox();
  const box = $("#adk-trouble");
  box.hidden = false;
  box.textContent = devUiTrouble(st);
}

function showAsk(ev) {
  const box = $("#ask");
  box.hidden = false;
  const p = ev.payload || {};
  const concepts = p.options?.concepts || [];
  const scores = Object.fromEntries((p.verdicts || []).map(v => [v.concept_id, v]));
  $("#ask-text").textContent = concepts.length ? "Frost has judged the three designs. Pick your champion (no image is made until you do):" : ev.text;
  const pick = id => current.replay ? null : reply(id);
  $("#ask-options").replaceChildren(...concepts.map(c => h("button", { class: "opt", type: "button", "data-id": c.concept_id, onclick: () => pick(c.concept_id) },
    scores[c.concept_id] ? h("span", { class: "score" }, `${scores[c.concept_id].ugliness}/10${p.favourite === c.concept_id ? " ★" : ""}`) : "",
    h("b", {}, `${c.concept_id}) ${c.title}`), h("div", {}, c.description),
    scores[c.concept_id] ? h("small", { class: "what" }, `Frost: ${scores[c.concept_id].comment}`) : "")),
    ...(concepts.length && !current.replay ? [h("button", { class: "opt", type: "button", onclick: () => reply("cancel") }, h("b", {}, "Cancel"), h("div", {}, "Stop here. Nothing is spent."))] : []));
  $("#ask-form").hidden = !!current.replay;
  if (!current.replay) $("#ask-input").focus();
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

function fileUrl(ref, files) {
  const key = `${ref.filename}@${ref.version}`;
  if (files && files[key]) return files[key];
  return `api/runs/${current.runId}/files/${encodeURIComponent(ref.filename)}?version=${ref.version}`;
}
const withDownload = url => url.startsWith("api/") ? `${url}&download=1` : url;
// Recorded demo files carry a run tag (card-1a2b3c.jpg) so caches never mix runs; offer the plain name.
const nameOf = (url, ref) => url.startsWith("api/") ? ref.filename : url.split("/").pop().replace(/-[0-9a-f]{6}(\.\w+)$/, "$1");

function showResult(ev) {
  const r = ev.result;
  const box = $("#result");
  box.hidden = false;
  const files = current.replay ? ev.files : null;
  const main = fileUrl(r.artwork, files);
  const extras = (r.extra_artifacts || []).filter(a => a && !a.filename.startsWith("your-"));
  const gifs = extras.filter(a => a.filename.endsWith(".gif"));
  const stills = extras.filter(a => !a.filename.endsWith(".gif"));
  box.replaceChildren(
    h("div", { class: "result-head" }, h("p", { class: "eyebrow" }, h("span", { class: "slash" }), "Fresh from the workshop"), h("h3", {}, r.title)),
    h("a", { href: main, target: "_blank", class: "hero-link" }, h("img", { class: "hero-img", src: main, alt: r.title })),
    r.description ? h("p", { class: "blurb" }, r.description) : "",
    gifs.length ? h("div", { class: "motion" }, gifs.map(a => h("figure", {},
      h("img", { src: fileUrl(a, files), alt: a.filename }), h("figcaption", {}, a.filename)))) : "",
    stills.length ? h("div", { class: "thumbs" }, stills.map(a => h("a", { href: fileUrl(a, files), target: "_blank" },
      h("img", { src: fileUrl(a, files), alt: a.filename }), a.filename))) : "",
    h("div", { class: "downloads" },
      h("a", { href: withDownload(main), download: nameOf(main, r.artwork) }, `⬇ ${nameOf(main, r.artwork)}`),
      extras.map(a => { const u = fileUrl(a, files); return h("a", { href: withDownload(u), download: nameOf(u, a) }, `⬇ ${nameOf(u, a)}`); })),
    editButton(r, stills.length ? fileUrl(stills[stills.length - 1], files) : main),
  );
  if (!current.replay) box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// Any result can go back into the Photo Booth for another edit (photos.js editInBooth).
// The raw image (not the framed card) is the last still: every workflow lists it last.
function editButton(r, url) {
  if (!wfById("photo_booth")) return "";
  return h("button", { type: "button", class: "ghost edit-booth", onclick: () => editInBooth(url) },
    r.challenge_id === "photo_booth" ? "✏️ Edit this again" : "✏️ Edit in Photo Booth");
}

// ---------- replays: demos and saved runs ----------
function stopReplay() { replayToken++; if (current) current.replay = false; }

async function playDemo(id, push = true) {
  const demo = demoFor(id);
  if (!demo) return openWorkflow(id);
  const data = await (await fetch(demo.run)).json();
  return replay(data, { push: push ? `demo/${id}` : null,
    banner: [h("b", {}, "Demo replay. "), "A recorded run, played back with no model calls and nothing billed. Press ", h("b", {}, "Make it"), " to run your own."] });
}

async function openSaved(wf, sid, push = true) {
  const res = await fetch(`api/history/${encodeURIComponent(wf)}/${encodeURIComponent(sid)}`);
  if (!res.ok) return showTab("runs");
  const data = await res.json();
  const when = data.started ? new Date(data.started * 1000).toLocaleString() : "";
  await replay(data, { push: push ? `run/${wf}/${sid}` : null, instant: true,
    banner: [h("b", {}, "Saved run. "), `Made ${when}. `, "Open ", h("b", {}, "Behind the AI"), " for each agent's output, ",
      devUiLink(wf, sid, "open it in the ADK dev UI ↗"),
      ", or press ", h("b", {}, "Make it"), " to go again with the same settings."] });
}

async function replay(data, { push, banner, instant = false }) {
  if (!wfById(data.workflow)) return showTab("studio");
  openWorkflow(data.workflow, data.form || {}, null, false);
  if (push) setHash(push);
  current.replay = true;
  const token = ++replayToken;
  $("#replay-banner").hidden = false;
  $("#replay-banner").replaceChildren(...banner);
  $("#behind").open = true;
  resetLive();
  current.replay = true;
  let last = 0;
  for (const ev of data.events || []) {
    if (token !== replayToken) return;
    if (!instant) await sleep(Math.min(1400, Math.max(250, (ev.t - last) * 120)) / (FAST ? 20 : 1));
    last = ev.t;
    if (token !== replayToken) return;
    if (ev.kind === "you") {
      const btn = $(`#ask-options [data-id="${CSS.escape(ev.text.trim())}"]`);
      if (btn && !instant) { btn.classList.add("picked"); await sleep(FAST ? 50 : 900); }
      $("#ask").hidden = true;
    }
    addEvent(ev);
  }
  $("#working")?.remove();
  if (token === replayToken) current.replay = true;
  return token === replayToken;
}

// ---------- the agent graph (the workflow's real ADK Workflow.graph) ----------
const GRAPHS = {};
const GW = 132, GX = 46, GP = 12;
let GH = 46, GY = 12;
const SVGNS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs = {}, text) => {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text !== undefined) el.textContent = text;
  return el;
};

const clip = (t, n) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);

async function showGraph(id) {
  const fig = $("#graph");
  fig.hidden = true;
  $("#graph-svg").replaceChildren(); // events that arrive before the new graph wait in pendingLights
  try { GRAPHS[id] ||= await (await fetch(`api/graph/${id}`)).json(); } catch { return; }
  if (current?.wf.id !== id || !GRAPHS[id].nodes) return;
  drawGraph(GRAPHS[id]);
  fig.hidden = false;
  if (current.pendingLights) current.pendingLights.forEach(lightGraph);
}

function drawGraph(g) {
  const svg = $("#graph-svg");
  const cols = Math.max(...g.nodes.map(n => n.col)) + 1;
  const perCol = {};
  g.nodes.forEach(n => (perCol[n.col] = Math.max(perCol[n.col] || 0, n.row + 1)));
  const maxRows = Math.max(...Object.values(perCol));
  const compact = maxRows > 4; // wide fan-outs (12 universe directors): one line per node
  [GH, GY] = compact ? [28, 6] : [46, 12];
  const loops = g.edges.some(e => e.back);
  const W = GP * 2 + cols * GW + (cols - 1) * GX, H = GP * 2 + maxRows * GH + (maxRows - 1) * GY + (loops ? 34 : 0);
  const pos = {};
  g.nodes.forEach(n => (pos[n.id] = { x: GP + n.col * (GW + GX), y: GP + (maxRows - perCol[n.col]) * (GH + GY) / 2 + n.row * (GH + GY) }));
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("width", W);
  svg.setAttribute("height", H);
  const defs = sv("defs");
  defs.append(Object.assign(sv("marker", { id: "arrow", viewBox: "0 0 8 8", refX: 7, refY: 4, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }), {}));
  defs.lastChild.append(sv("path", { d: "M0,0 L8,4 L0,8 z", class: "arrowhead" }));
  const edges = sv("g", { class: "gedges" }), labels = sv("g", { class: "glabels" }), nodes = sv("g", { class: "gnodes" });
  const fanout = {};
  g.edges.forEach(e => (fanout[e.from] = (fanout[e.from] || 0) + 1));
  for (const e of g.edges) {
    const a = pos[e.from], b = pos[e.to];
    let d;
    if (e.back) {
      const ax = a.x + GW / 2, bx = b.x + GW / 2, y = Math.max(a.y, b.y) + GH;
      d = `M${ax},${a.y + GH} C${ax},${y + 30} ${bx},${y + 30} ${bx},${b.y + GH}`;
    } else {
      const ax = a.x + GW, ay = a.y + GH / 2, bx = b.x, by = b.y + GH / 2, c = GX * 0.6;
      d = `M${ax},${ay} C${ax + c},${ay} ${bx - c},${by} ${bx},${by}`;
    }
    const path = sv("path", { d, class: `gedge${e.back ? " back" : ""}`, "data-from": e.from, "data-to": e.to, "data-route": e.route, "marker-end": "url(#arrow)" });
    if (e.route) path.append(sv("title", {}, `route: ${e.route}`));
    edges.append(path);
    const short = e.route && e.route.length <= 12 && fanout[e.from] <= 4 && e.route !== "ok";
    if (short) {
      const lx = e.back ? (a.x + b.x + GW) / 2 : b.x - 4, ly = e.back ? Math.max(a.y, b.y) + GH + 30 : b.y + GH / 2 - 5;
      labels.append(sv("text", { x: lx, y: ly, class: "groute", "text-anchor": e.back ? "middle" : "end" }, e.route));
    }
  }
  for (const n of g.nodes) {
    const p = pos[n.id];
    const short = n.id === "__START__" ? "START" : n.id.replace(`${g.workflow}_`, "").replace(`${g.workflow.split("_")[0]}_`, "");
    const node = sv("g", { class: `gnode ${n.kind}`, "data-id": n.id, transform: `translate(${p.x},${p.y})` });
    const icon = n.kind === "start" ? "▶" : ELVES[n.who] || "🧝";
    const crowded = compact && perCol[n.col] > 4;
    if (crowded) node.classList.add("compact");
    node.append(sv("rect", { width: GW, height: GH, rx: 4 }),
      ...(crowded
        ? [sv("text", { x: 9, y: 18.5, class: "gwho" }, `${icon} ${clip(short.replace(/^director_/, "").replace(/_/g, " "), 15)}`)]
        : [sv("text", { x: 10, y: compact ? 18.5 : 19, class: "gwho" }, compact ? `${icon} ${n.who}` : `${icon} ${n.who}`),
           ...(compact ? [] : [sv("text", { x: 10, y: 36, class: "gid" }, clip(short, 18))])]),
      sv("title", {}, `${n.who}: ${n.what} (ADK node ${n.id})`));
    nodes.append(node);
  }
  svg.replaceChildren(defs, edges, labels, nodes);
}

function resetGraph() {
  if (current) current.pendingLights = [];
  $$("#graph-svg .done, #graph-svg .next, #graph-svg .lit").forEach(n => n.classList.remove("done", "next", "lit"));
}

function lightGraph(id) {
  if (!id || !current) return;
  const node = $(`#graph-svg .gnode[data-id="${CSS.escape(id)}"]`);
  if (!node) { (current.pendingLights ||= []).push(id); return; }
  if (node.classList.contains("done") && id === "__START__") return;
  node.classList.remove("next");
  node.classList.add("done");
  // Light the edge we actually came in on (from a finished node).
  $$(`#graph-svg .gedge[data-to="${CSS.escape(id)}"]`).forEach(e => {
    if ($(`#graph-svg .gnode.done[data-id="${CSS.escape(e.dataset.from)}"]`)) e.classList.add("lit");
  });
  // Mark what runs next only where the graph is certain: a plain edge or a fan-out on one
  // route. When the node picks between routes (pass / revise / blocked), wait to see which.
  const out = $$(`#graph-svg .gedge[data-from="${CSS.escape(id)}"]`).filter(e => !e.classList.contains("back"));
  const routes = new Set(out.map(e => e.dataset.route || ""));
  if (routes.size <= 1) out.forEach(e => {
    e.classList.add("lit");
    const to = $(`#graph-svg .gnode[data-id="${CSS.escape(e.dataset.to)}"]`);
    if (to && !to.classList.contains("done")) to.classList.add("next");
  });
  const box = $(".graph-scroll"), x = node.transform.baseVal[0]?.matrix.e || 0;
  if (box && (x < box.scrollLeft || x + GW > box.scrollLeft + box.clientWidth)) box.scrollTo({ left: Math.max(0, x - 60), behavior: "smooth" });
}

// ---------- presenter tour: every recorded demo back to back ----------
const TOUR = { on: false, ids: [], i: 0, paused: false, timer: null, run: 0 };
const TOUR_ORDER = ["holiday_legends", "sneaker_lab", "ugly_sweater", "multiverse", "action_figure", "holiday_comic", "snow_globe"];

function startTour(i = 0) {
  const ids = INFO.workflows.map(w => w.id).filter(demoFor);
  TOUR.ids = [...TOUR_ORDER.filter(id => ids.includes(id)), ...ids.filter(id => !TOUR_ORDER.includes(id))];
  if (!TOUR.ids.length) return;
  Object.assign(TOUR, { on: true, i, paused: false });
  document.body.dataset.tour = "on";
  $("#tour-bar").hidden = false;
  tourPlay();
}

async function tourPlay() {
  clearTimeout(TOUR.timer);
  const run = ++TOUR.run, id = TOUR.ids[TOUR.i];
  renderTourBar();
  const finished = await playDemo(id, true);
  if (!finished || !TOUR.on || run !== TOUR.run) return;
  $("#result").scrollIntoView({ behavior: "smooth", block: "center" });
  if (!TOUR.paused) TOUR.timer = setTimeout(() => run === TOUR.run && tourGo(1), FAST ? 300 : 7000);
}

function tourGo(step) {
  if (!TOUR.on) return;
  TOUR.i = (TOUR.i + step + TOUR.ids.length) % TOUR.ids.length;
  TOUR.paused = false;
  tourPlay();
}

function renderTourBar() {
  $("#tour-pos").textContent = `${TOUR.i + 1} of ${TOUR.ids.length}: ${wfById(TOUR.ids[TOUR.i]).title}`;
  $("#tour-dots").replaceChildren(...TOUR.ids.map((id, i) => h("button", { type: "button", class: i === TOUR.i ? "on" : "", title: wfById(id).title,
    onclick: () => { TOUR.i = i; TOUR.paused = false; tourPlay(); } }, EMOJI[id] || "🎄")));
  $("#tour-pause").textContent = TOUR.paused ? "Resume" : "Pause";
}

function endTour() {
  if (!TOUR.on) return;
  TOUR.on = false;
  TOUR.run++;
  clearTimeout(TOUR.timer);
  delete document.body.dataset.tour;
  $("#tour-bar").hidden = true;
}

$("#tour-next").addEventListener("click", () => tourGo(1));
$("#tour-prev").addEventListener("click", () => tourGo(-1));
$("#tour-stop").addEventListener("click", () => { endTour(); stopReplay(); });
$("#tour-pause").addEventListener("click", () => {
  TOUR.paused = !TOUR.paused;
  if (TOUR.paused) clearTimeout(TOUR.timer);
  else if (document.body.dataset.run === "done") tourGo(1);
  renderTourBar();
});
addEventListener("keydown", e => {
  if (!TOUR.on || e.target.closest("input, textarea, select")) return;
  if (e.key === "ArrowRight") tourGo(1);
  else if (e.key === "ArrowLeft") tourGo(-1);
  else if (e.key === "Escape") { endTour(); stopReplay(); }
  else if (e.key === " ") { e.preventDefault(); $("#tour-pause").click(); }
});

// ---------- runs & traces ----------
const ago = ts => {
  const s = Date.now() / 1000 - ts;
  if (s < 90) return "just now";
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129600) return `${Math.round(s / 3600)} h ago`;
  return new Date(ts * 1000).toLocaleDateString();
};

async function loadRuns() {
  const box = $("#runs");
  const { runs } = await (await fetch("api/history")).json();
  const demos = INFO.workflows.filter(w => demoFor(w.id));
  const demoRow = demos.length ? h("div", { class: "demo-row" },
    h("h3", { class: "mini" }, "Recorded demos"),
    h("div", { class: "demo-chips" }, h("button", { class: "primary small", onclick: () => startTour() }, "▶▶ Presenter tour"),
      demos.map(w => h("button", { class: "ghost small", onclick: () => playDemo(w.id) }, `▶ ${EMOJI[w.id]} ${w.title}`)),
      h("a", { class: "ghost small chip-link", href: "cards.html#rules" }, `${EMOJI.card_pack} Card game: how it works`))) : "";
  if (!runs.length) return box.replaceChildren(demoRow, h("p", { class: "empty" }, "No runs on this computer yet. Make something, or watch a demo above."));
  box.replaceChildren(demoRow, h("div", { class: "run-list" }, runs.map(r => {
    const wf = wfById(r.workflow);
    return h("button", { class: `run-row ${r.status}`, onclick: () => openSaved(r.workflow, r.session_id) },
      r.thumb ? h("img", { src: r.thumb, alt: "", loading: "lazy" }) : h("span", { class: "noimg" }, EMOJI[r.workflow] || "🎄"),
      h("span", { class: "rr-main" }, h("b", {}, r.title || (r.status === "failed" ? "Did not finish" : "Waiting for a pick")),
        h("small", {}, `${wf ? wf.title : r.workflow} · ${r.steps} steps`)),
      h("span", { class: "rr-meta" }, h("span", {}, r.started ? ago(r.started) : ""),
        h("small", {}, r.spend ? `$${r.spend.usd.toFixed(2)} · ${r.spend.images} img` : r.status),
        h("code", {}, r.session_id.slice(0, 8))));
  })));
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

// ---------- confetti (a short burst when a real run finishes) ----------
function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const colours = ["#e4002b", "#ffffff", "#0f8a5f", "#f2c14e"];
  const layer = h("div", { class: "confetti", "aria-hidden": "true" });
  for (let i = 0; i < 70; i++) {
    layer.append(h("i", { style: `left:${Math.random() * 100}%;background:${colours[i % 4]};animation-delay:${Math.random() * .4}s;--x:${(Math.random() - .5) * 240}px;--r:${Math.random() * 720}deg` }));
  }
  document.body.append(layer);
  setTimeout(() => layer.remove(), 2600);
}

// ---------- snow ----------
(function snow() {
  const c = $("#snow");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const ctx = c.getContext("2d");
  let flakes = [];
  const resize = () => {
    c.width = innerWidth; c.height = innerHeight;
    flakes = Array.from({ length: Math.min(120, Math.floor(innerWidth / 11)) }, () => ({
      x: Math.random() * c.width, y: Math.random() * c.height, r: 0.6 + Math.random() * 2,
      s: 0.3 + Math.random() * 0.8, d: Math.random() * Math.PI * 2 }));
  };
  addEventListener("resize", resize); resize();
  (function tick() {
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.fillStyle = "rgba(255,255,255,.55)";
    for (const f of flakes) {
      f.y += f.s; f.d += 0.01; f.x += Math.sin(f.d) * 0.4;
      if (f.y > c.height) { f.y = -4; f.x = Math.random() * c.width; }
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2); ctx.fill();
    }
    requestAnimationFrame(tick);
  })();
})();

boot();
