// Holiday Legends card game page. Dependency-free; talks to /api/cards/* and /api/runs/*.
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
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
};
const getJSON = async (url, opts) => { const r = await fetch(url, opts); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText); return r.json(); };
const RAR = ["Common", "Rare", "Epic", "Legendary", "Mythic"];
const RCOL = { Common: "#cdcdd2", Rare: "#46a5ff", Epic: "#af64ff", Legendary: "#e8b648", Mythic: "#ff3c78" };
const HGLYPH = { Frost: "❄️", Ember: "🔥", Tinsel: "✨", Evergreen: "🌲" };
const STAT = { festive_spirit: "Festive spirit", sleigh_speed: "Sleigh speed", gift_wrapping: "Gift wrapping", snowball_aim: "Snowball aim" };
const REPLY = { festive_spirit: "spirit", sleigh_speed: "speed", gift_wrapping: "wrapping", snowball_aim: "aim" };
const ELVES = { Referee: "🏁", "Rival coach": "😈", Scoreboard: "📊", "Workshop desk": "📋", Jingle: "🎨", Stitch: "🖌️", Tinsel: "✍️", Frost: "🧊", Bow: "🎁", You: "🙋", Join: "🔗", Elf: "🧝" };
const foilClass = c => ({ holo: "f-holo", "gold foil": "f-gold", "prism foil": "f-prism" }[c.foil] || "");
const cardImg = (id, kind = "png") => id.startsWith("boss-") && kind === "png" && !BINDER?.cards.find(c => c.card_id === id)
  ? `api/cards/bosses/${id.slice(5)}.png` : `api/cards/card/${id}/${kind}`;

let INFO = null, BINDER = null, BOSSES = [], FILTER = "all";

function toast(text, ms = 2600) {
  const t = $("#toast"); t.textContent = text; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), ms);
}
function burst(x, y, n = 26, chars = ["❄", "✦", "★", "❅", "✧"]) {
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, d = 120 + Math.random() * 220;
    const el = h("span", { class: "burst", style: `left:${x}px;top:${y}px;--dx:${Math.cos(a) * d}px;--dy:${Math.sin(a) * d}px;color:hsl(${Math.random() * 360} 90% 75%)` },
      chars[i % chars.length]);
    document.body.append(el); setTimeout(() => el.remove(), 1300);
  }
}

// ---------------------------------------------------------------- tabs
function showTab(name) {
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  $$(".tab").forEach(t => (t.hidden = t.id !== `tab-${name}`));
  history.replaceState(null, "", `#${name}`);
  if (name === "showdown") renderShowdownSetup();
}
$$(".tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
addEventListener("hashchange", () => showTab(location.hash.slice(1) || "binder"));

// ---------------------------------------------------------------- runs (same API as the workshop)
async function startRun(workflow, form, file) {
  const body = new FormData();
  body.append("workflow", workflow);
  body.append("form", JSON.stringify(form));
  if (file) body.append("photo", file);
  return (await getJSON("api/runs", { method: "POST", body })).run_id;
}
function stream(run, onEvent) {
  return new Promise(resolve => {
    const src = new EventSource(`api/runs/${run.id}/events?after=${run.seq ?? -1}`);
    src.onmessage = m => { const ev = JSON.parse(m.data); run.seq = ev.seq; onEvent(ev); };
    src.addEventListener("status", m => { src.close(); resolve(JSON.parse(m.data).status); });
    src.onerror = () => { src.close(); setTimeout(() => stream(run, onEvent).then(resolve), 1500); };
  });
}
async function replyRun(run, text) {
  await getJSON(`api/runs/${run.id}/reply`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
}
const runFile = (run, ref) => `api/runs/${run.id}/files/${encodeURIComponent(ref.filename)}?version=${ref.version}`;

// A compact live timeline plus "Behind the AI" (pattern, steps and each node's output).
function runPanel(box, workflowId) {
  const wf = INFO.workflows.find(w => w.id === workflowId);
  const tl = h("div", { class: "tl" });
  const trace = h("div", {});
  const spend = h("p", { class: "note" });
  box.replaceChildren(tl, h("details", { class: "behind" },
    h("summary", {}, "Behind the AI: the ADK graph and every step's output"),
    h("div", { class: "chips" }, wf.patterns.map(p => h("span", { class: "chip" }, p))),
    h("ol", {}, wf.steps.map(s => h("li", {}, s))),
    trace, spend,
    h("p", { class: "note" }, `Open the same workflow in the ADK dev UI for full traces: `, h("code", {}, "uv run adk web agents"), ` and pick `, h("code", {}, workflowId), ".")));
  const working = h("div", { class: "working" }, "The elves are working");
  tl.append(working);
  const row = (who, what, msg, ms = "", cls = "") => h("div", { class: `ev ${cls}` },
    h("span", {}, ELVES[who] || "🧝"),
    h("div", {}, h("span", { class: "who" }, who), what ? h("span", { class: "what" }, ` · ${what}`) : "", msg ? h("div", {}, msg) : ""),
    h("span", { class: "ms" }, ms));
  return ev => {
    working.remove();
    if (ev.kind === "step") {
      tl.append(row(ev.who, ev.what, "", `${(ev.ms / 1000).toFixed(1)}s`));
      trace.append(h("details", {}, h("summary", {}, `${ELVES[ev.who] || ""} ${ev.who} · ${ev.node} · ${(ev.ms / 1000).toFixed(1)}s`),
        h("pre", {}, typeof ev.output === "string" ? ev.output : JSON.stringify(ev.output, null, 1))));
    } else if (ev.kind === "message") tl.append(row("Workshop desk", "", ev.text, `${ev.t}s`));
    else if (ev.kind === "you") tl.append(row("You", "your call", ev.text, `${ev.t}s`));
    else if (ev.kind === "error") tl.append(row("Elf", "something went wrong", ev.text, "", "error"));
    else if (ev.kind === "done") {
      spend.textContent = `Spent: ${ev.spend.images} image(s), about $${ev.spend.usd.toFixed(2)}` + (ev.spend.models.length ? ` on ${ev.spend.models.join(", ")}` : "") + ". Text calls cost a fraction of a cent.";
      return;
    }
    if (!["done", "error", "ask", "result"].includes(ev.kind)) tl.append(working);
  };
}

// ---------------------------------------------------------------- binder
async function loadBinder() {
  BINDER = await getJSON("api/cards/binder");
  renderMe(); renderBinder();
}

function renderMe() {
  const me = $("#me");
  const name = BINDER.collector;
  const input = h("input", { value: name, placeholder: "Your name", maxlength: 30, "aria-label": "Collector name" });
  input.addEventListener("change", async () => { await getJSON("api/cards/collector", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: input.value }) }); toast("Collector name saved"); loadBinder(); });
  me.replaceChildren(h("div", { class: "small" }, "Collector"), input,
    h("div", { class: "small" }, `${BINDER.cards.length} cards · ${BINDER.record.wins}W ${BINDER.record.played - BINDER.record.wins}L`));
}

function renderBinder() {
  const b = BINDER;
  const pct = Math.round(100 * b.set_progress.owned / b.set_progress.total);
  const best = b.cards.reduce((m, c) => (!m || RAR.indexOf(c.rarity) > RAR.indexOf(m.rarity) ? c : m), null);
  $("#statbar").replaceChildren(
    h("div", { class: "stat" }, h("b", {}, `${b.set_progress.owned}/${b.set_progress.total}`), h("span", {}, "Series 1 collected"), h("div", { class: "bar" }, h("i", { style: `width:${pct}%` }))),
    h("div", { class: "stat" }, h("b", {}, b.cards.length), h("span", {}, "Cards in binder")),
    h("div", { class: "stat", style: best ? `border-color:${RCOL[best.rarity]}` : "" }, h("b", {}, best ? best.rarity : "-"), h("span", {}, best ? `Best pull: ${best.name}` : "Best pull")),
    h("div", { class: "stat" }, h("b", {}, `${b.record.wins}-${b.record.played - b.record.wins}`), h("span", {}, "Showdown record"),
      h("div", { class: "badges" }, b.badges.map(x => h("span", { class: "badge" }, x)))),
  );
  $("#houses").replaceChildren(...Object.entries(b.houses).map(([name, hs]) => h("div", { class: "house", style: `--hc:${hs.colour}` },
    h("b", {}, `${hs.glyph} ${name}`), h("p", {}, `${hs.motto}. ${name} ${hs.verb} ${hs.beats}.`))));
  $("#set-progress").textContent = `${pct}% complete`;
  $("#slots").replaceChildren(...b.slots.map(s => s.owned
    ? h("div", { class: "slot owned", title: s.archetype, onclick: () => openCard(s.best) }, h("img", { src: cardImg(s.best), alt: s.archetype, loading: "lazy" }))
    : h("div", { class: "slot" }, h("span", { class: "glyph" }, HGLYPH[s.house]), h("span", { class: "t" }, s.archetype), h("span", { class: "t", style: "opacity:.6" }, `${s.house} House`))));
  const filters = ["all", ...RAR, "Frost", "Ember", "Tinsel", "Evergreen", "trade"];
  $("#filters").replaceChildren(...filters.map(f => h("button", { class: f === FILTER ? "on" : "", onclick: () => { FILTER = f; renderBinder(); } },
    f === "all" ? "All" : f === "trade" ? "Traded in" : (HGLYPH[f] ? `${HGLYPH[f]} ${f}` : f))));
  const shown = b.cards.filter(c => FILTER === "all" || c.rarity === FILTER || c.house === FILTER || (FILTER === "trade" && c.source === "trade"));
  $("#card-count").textContent = `${shown.length} shown`;
  $("#all-cards").replaceChildren(...(shown.length ? shown.map(cardThumb)
    : [h("div", { class: "empty" }, b.cards.length ? "No cards match that filter." : "Your binder is empty. Open your daily pack, make a Holiday Trading Card in the workshop, or import a card a coworker sent you.",
      h("div", { class: "actions" }, h("button", { class: "primary", onclick: () => showTab("packs") }, "Open a pack")))]));
  $("#battles").replaceChildren(...(b.battles.length ? b.battles.map(x => h("div", { class: "battle" },
    h("span", { class: `res ${x.winner}` }, x.winner === "you" ? "Win" : x.winner === "rival" ? "Loss" : "Draw"),
    h("span", {}, `${b.cards.find(c => c.card_id === x.card)?.name || "A borrowed card"} vs ${x.rival_name}`),
    h("span", { class: "note" }, `${x.score} · ${x.at.replace("T", " ").slice(0, 16)}`)))
    : [h("div", { class: "empty" }, "No snowballs thrown yet.")]));
}

function cardThumb(c) {
  const el = h("div", { class: `tcard ${foilClass(c)} r-${c.rarity}`, onclick: () => openCard(c.card_id), title: `${c.rarity} ${c.name}` },
    h("img", { src: cardImg(c.card_id), alt: `${c.name}, ${c.rarity}`, loading: "lazy" }),
    h("span", { class: "tag", style: `color:${RCOL[c.rarity]}` }, `${HGLYPH[c.house] || ""} ${c.rarity}${c.wins ? ` · ${c.wins}W` : ""}`));
  tilt(el);
  return el;
}
function tilt(el, max = 14) {
  el.addEventListener("pointermove", e => {
    const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    el.style.setProperty("--mx", `${x * 100}%`); el.style.setProperty("--my", `${y * 100}%`);
    el.style.setProperty("--ry", `${(x - 0.5) * max}deg`); el.style.setProperty("--rx", `${(0.5 - y) * max}deg`);
  });
  el.addEventListener("pointerleave", () => { el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); });
}

function openCard(id) {
  const c = BINDER.cards.find(x => x.card_id === id);
  if (!c) return;
  const big = h("div", { class: `tcard ${foilClass(c)} r-${c.rarity}` }, h("img", { src: cardImg(id), alt: c.name }));
  tilt(big, 18);
  const show = kind => { big.querySelector("img").src = cardImg(id, kind) + (kind === "png" ? "" : `?t=${Date.now()}`); };
  $("#modal-body").replaceChildren(h("div", { class: "mgrid" }, big, h("div", {},
    h("h2", {}, c.name),
    h("div", { class: "meta" }, `${c.rarity} · ${c.foil} · ${HGLYPH[c.house]} ${c.house} House · ${c.archetype}${c.department ? ` · ${c.department}` : ""}`),
    h("p", {}, c.origin, c.catchphrase ? h("i", {}, ` “${c.catchphrase}”`) : ""),
    ...Object.entries(STAT).map(([k, label]) => h("div", { class: "statrow", style: `--rc:${RCOL[c.rarity]}` }, h("span", {}, label), h("i", {}, h("b", { style: `width:${c.stats[k]}%` })), h("span", {}, c.stats[k]))),
    h("p", { class: "note" }, `Power ${Object.values(c.stats).reduce((a, b) => a + b, 0)} · Special: ${c.special || "none"} · Record ${c.wins || 0}W ${c.losses || 0}L`),
    h("div", { class: "owners" }, `Minted by ${c.minted_by || "someone"} · owners: ${(c.owners || []).join(" → ") || "you"} · ${c.source}`),
    h("div", { class: "acts" },
      h("button", { class: "main", onclick: () => { $("#modal").close(); PRESELECT = id; showTab("showdown"); } }, "⚔ Battle with this card"),
      h("a", { href: `${cardImg(id)}?download=1`, download: "" }, "⬇ Download card file (to trade)"),
      h("button", { onclick: () => show("reveal") }, "▶ Play reveal"),
      h("button", { onclick: () => show("holo") }, "✦ Foil GIF"),
      h("a", { href: `${cardImg(id, "reveal")}?download=1`, download: "" }, "⬇ Reveal GIF"),
      h("button", { onclick: async () => { if (!confirmRemove(c)) return; await fetch(`api/cards/card/${id}`, { method: "DELETE" }); $("#modal").close(); toast(`${c.name} left the binder`); loadBinder(); } }, "Remove"),
    ))));
  $("#modal").showModal();
}
let removeArmed = null;
function confirmRemove(c) {  // two clicks instead of a browser dialog
  if (removeArmed === c.card_id) { removeArmed = null; return true; }
  removeArmed = c.card_id; toast(`Press Remove again to drop ${c.name} from your binder`); return false;
}
$("#modal-close").addEventListener("click", () => $("#modal").close());
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") $("#modal").close(); });

// ---------------------------------------------------------------- packs
function setupPacks() {
  const fill = (sel, opts) => sel.replaceChildren(...opts.map(o => h("option", { value: o }, o === "surprise" ? "🎲 Surprise me" : o)));
  const legends = INFO.workflows.find(w => w.id === "card_pack");
  fill($("#pack-style"), legends.fields.find(f => f.name === "art_style").options);
  fill($("#pack-season"), legends.fields.find(f => f.name === "season").options);
  $$(".pack").forEach(p => p.addEventListener("click", () => openPack(p.dataset.pack, p)));
}
function refreshPackButtons() {
  $(".pack.booster").disabled = false;
  const daily = $(".pack.daily");
  daily.disabled = BINDER.daily_claimed;
  $(".pack.daily .pack-kicker").textContent = BINDER.daily_claimed ? "Opened today · back tomorrow" : "Free roll, once a day";
}

async function openPack(kind, btn) {
  const form = Object.fromEntries(new FormData($("#pack-form")));
  form.pack = kind;
  if (BINDER.collector) form.collector = BINDER.collector;
  $$(".pack").forEach(p => (p.disabled = true));
  btn.classList.add("shake");
  const stage = $("#pack-stage"); stage.hidden = false;
  $("#pack-title").textContent = "Tearing the foil…";
  $("#reveal-hint").textContent = "Jingle is writing three cards while Stitch paints their portraits (about 30 seconds).";
  const row = $("#reveal-row");
  row.replaceChildren(...[0, 1, 2].map(() => h("div", { class: "flip waiting" }, h("div", { class: "face back" }, h("img", { src: "api/cards/back.png", alt: "Card back" })))));
  let run;
  try { run = { id: await startRun("card_pack", form) }; }
  catch (e) { toast(e.message); btn.classList.remove("shake"); refreshPackButtons(); return; }
  const log = runPanel($("#pack-run"), "card_pack");
  let errored = null;
  const status = await stream(run, ev => { log(ev); if (ev.kind === "error") errored = ev.text; if (ev.kind === "message" && /already open|Invalid/.test(ev.text)) errored = ev.text; });
  btn.classList.remove("shake");
  await loadBinder(); refreshPackButtons();
  const ids = [0, 1, 2].map(i => (run.id.slice(0, 8) + i).toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 12));
  const cards = ids.map(id => BINDER.cards.find(c => c.card_id === id)).filter(Boolean);
  if (status !== "done" || cards.length < 3) {
    $("#pack-title").textContent = "The pack wouldn't open";
    $("#reveal-hint").textContent = errored || "Something went wrong; check the timeline below.";
    row.replaceChildren();
    return;
  }
  $("#pack-title").textContent = "Click a card to flip it";
  $("#reveal-hint").replaceChildren("Rarest card flips last if you use ", h("button", { class: "ghost", onclick: () => flipAll(row, cards) }, "Flip all"));
  row.replaceChildren(...cards.map(c => {
    const f = h("div", { class: `flip r-${c.rarity}`, title: "Click to flip" },
      h("div", { class: "face back" }, h("img", { src: "api/cards/back.png", alt: "Card back" })),
      h("div", { class: "face front" }, h("img", { src: cardImg(c.card_id), alt: c.name })),
      h("div", { class: "rar", style: `color:${RCOL[c.rarity]}` }, `${c.rarity} · ${c.house}`));
    f.addEventListener("click", e => flipOne(f, c, e)); return f;
  }));
}
function flipOne(f, c, e) {
  if (f.classList.contains("open")) return openCard(c.card_id);
  f.classList.add("open");
  const r = f.getBoundingClientRect();
  if (RAR.indexOf(c.rarity) >= 2) setTimeout(() => burst(r.left + r.width / 2, r.top + r.height / 2, c.rarity === "Mythic" ? 60 : 30), 450);
  if (c.rarity === "Mythic") setTimeout(() => toast("MYTHIC PULL! ✦"), 700);
  else if (c.rarity === "Legendary") setTimeout(() => toast("Legendary!"), 700);
  if ($$(".flip").every(x => x.classList.contains("open"))) $("#pack-title").textContent = "In your binder! Click a card for details";
}
function flipAll(row, cards) {
  const flips = $$(".flip", row);
  const order = cards.map((c, i) => i).sort((a, b) => RAR.indexOf(cards[a].rarity) - RAR.indexOf(cards[b].rarity));
  order.forEach((i, k) => setTimeout(() => flipOne(flips[i], cards[i]), k * 900));
}

// ---------------------------------------------------------------- showdown
let PRESELECT = null, SD = { mine: "", rival: "random" };
async function renderShowdownSetup() {
  if (!BINDER) return;
  $("#sd-setup").hidden = false;
  BOSSES = (await getJSON("api/cards/bosses")).bosses;
  if (PRESELECT) { SD.mine = PRESELECT; PRESELECT = null; }
  const mine = [...BINDER.cards].sort((a, b) => Object.values(b.stats).reduce((x, y) => x + y) - Object.values(a.stats).reduce((x, y) => x + y));
  if (!SD.mine && mine.length) SD.mine = mine[0].card_id;
  const pick = (id, img, cap, on, onclick, extra) => h("button", { class: `pick ${on ? "on" : ""}`, onclick }, h("img", { src: img, alt: cap, loading: "lazy" }), extra || "", h("span", { class: "cap" }, cap));
  $("#sd-mine").replaceChildren(...(mine.length ? mine.map(c => pick(c.card_id, cardImg(c.card_id), `${c.name} · ${c.rarity}`, SD.mine === c.card_id, () => { SD.mine = c.card_id; renderShowdownSetup(); }))
    : [h("div", { class: "empty" }, "No cards yet, so you'll borrow a boss card for this match. Open a pack to play with your own.")]));
  const rivals = [
    h("button", { class: `pick random ${SD.rival === "random" ? "on" : ""}`, onclick: () => { SD.rival = "random"; renderShowdownSetup(); } }, "?"),
    ...BOSSES.map(b => pick(b.boss_id, b.image, `${b.name} · ${b.rarity} boss`, SD.rival === b.boss_id, () => { SD.rival = b.boss_id; renderShowdownSetup(); }, b.beaten ? h("span", { class: "beat" }, "BEATEN") : "")),
    ...BINDER.cards.filter(c => c.card_id !== SD.mine && !c.boss).map(c => pick(c.card_id, cardImg(c.card_id), `${c.name} · ${c.source === "trade" ? "traded" : "yours"}`, SD.rival === c.card_id, () => { SD.rival = c.card_id; renderShowdownSetup(); })),
  ];
  $("#sd-rivals").replaceChildren(...rivals);
  $("#sd-go").disabled = false;
}
$("#sd-go").addEventListener("click", startShowdown);

async function startShowdown() {
  $("#sd-go").disabled = true;
  $("#sd-result").hidden = true;
  let run;
  try { run = { id: await startRun("snowball_showdown", { card_id: SD.mine, opponent: SD.rival }) }; }
  catch (e) { toast(e.message); $("#sd-go").disabled = false; return; }
  $("#sd-setup").hidden = true;
  $("#sd-arena").hidden = false;
  $("#sd-feed").replaceChildren(); $("#sd-score").innerHTML = "0 <span>–</span> 0"; $("#sd-round").textContent = "Dealing…";
  $("#sd-you-img").src = SD.mine ? cardImg(SD.mine) : "api/cards/back.png";
  $("#sd-rival-img").src = "api/cards/back.png";
  $("#sd-edge").textContent = ""; $("#sd-special").checked = false;
  const moves = $("#sd-moves");
  moves.replaceChildren(); moves.classList.remove("live");
  const log = runPanel($("#sd-run"), "snowball_showdown");
  const feed = (text, cls = "") => { $("#sd-feed").prepend(h("div", { class: `line ${cls}` }, text)); };
  const onEvent = ev => {
    log(ev);
    if (ev.kind === "artifact" && ev.filename === "you.png") $("#sd-you-img").src = ev.url;
    if (ev.kind === "artifact" && ev.filename === "rival.png") $("#sd-rival-img").src = ev.url;
    if (ev.kind === "message") {
      const t = ev.text;
      if (t.startsWith("SNOWBALL SHOWDOWN")) { feed(t, "big"); const m = t.match(/\.\s([A-Z][a-z]+ (melts|freezes|outlasts|outshines) .*)$/); $("#sd-edge").textContent = m ? m[1] : "No house edge this time."; }
      else if (t.startsWith("🎙️")) { feed(t.replace("🎙️ Frost: ", "🎙️ "), "frost"); const s = t.match(/\[(\d+)-(\d+)\]/); if (s) $("#sd-score").innerHTML = `${s[1]} <span>–</span> ${s[2]}`; }
      else if (t.includes("Round ")) {
        const taunt = t.match(/^💬 (.*?)” /); if (taunt) feed(taunt[1] + "”", "taunt");
        const res = t.replace(/^💬 .*?” /, "");
        feed(res);
        hitLoser(res);
      } else feed(t, "");
    }
    if (ev.kind === "ask") showMoves(run, ev.payload || {}, feed);
    if (ev.kind === "you") feed(`You call ${ev.text}`, "you");
    if (ev.kind === "result") showShowdownResult(run, ev.result);
    if (ev.kind === "error") feed(ev.text, "taunt");
  };
  let status = await stream(run, onEvent);
  run._on = onEvent;
  SD.run = run;
  if (status !== "waiting") endShowdown(status);
}
function hitLoser(text) {
  const youWon = /: (.+) wins it!$/.exec(text);
  if (!youWon) return;
  const winnerName = youWon[1];
  const youName = BINDER.cards.find(c => c.card_id === SD.mine)?.name;
  const side = winnerName === youName ? ".side.rival" : ".side.you";
  const el = $(side); el.classList.remove("hit"); void el.offsetWidth; el.classList.add("hit");
}
function showMoves(run, p, feed) {
  const moves = $("#sd-moves");
  $("#sd-round").textContent = `Round ${p.round || "?"}: your call`;
  $("#sd-special").disabled = !p.special_left;
  if (!p.special_left) $("#sd-special").checked = false;
  moves.classList.add("live");
  moves.replaceChildren(...Object.entries(STAT).map(([k, label]) => h("button", {
    onclick: async () => {
      $$("button", moves).forEach(b => (b.disabled = true)); moves.classList.remove("live");
      const special = $("#sd-special").checked;
      $("#sd-round").textContent = `Round ${p.round}: snowballs flying…`;
      await replyRun(run, `${REPLY[k]}${special ? " special" : ""}`);
      if (special) { $("#sd-special").checked = false; $("#sd-special").disabled = true; }
      const status = await stream(run, run._on || (() => {}));
      if (status !== "waiting") endShowdown(status);
    },
  }, h("b", {}, p.stats ? p.stats[k] : "?"), h("span", {}, label))));
}
function endShowdown(status) {
  $("#sd-moves").classList.remove("live");
  $$("#sd-moves button").forEach(b => (b.disabled = true));
  $("#sd-round").textContent = status === "done" ? "Full time" : "Match over";
  loadBinder();
}
function showShowdownResult(run, r) {
  const box = $("#sd-result"); box.hidden = false;
  const won = /wins the Snowball/.test(r.title);
  box.replaceChildren(h("h2", {}, r.title),
    h("img", { src: runFile(run, r.artwork), alt: "Showdown replay" }),
    h("div", { class: "actions" },
      h("button", { class: "primary", onclick: () => { box.hidden = true; $("#sd-arena").hidden = true; $("#sd-run").replaceChildren(); renderShowdownSetup(); } }, "Play again"),
      h("a", { href: `${runFile(run, r.artwork)}&download=1` }, "⬇ Replay GIF"),
      ...(r.extra_artifacts || []).map(a => h("a", { href: `${runFile(run, a)}&download=1` }, `⬇ ${a.filename}`))));
  if (won) { const rr = box.getBoundingClientRect(); burst(innerWidth / 2, Math.max(120, rr.top), 70); }
  box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------------------------------------------------------------- trade
function setupTrade() {
  const drop = $("#drop"), input = $("#import-file");
  drop.addEventListener("click", e => { if (e.target !== input) input.click(); });
  input.addEventListener("change", () => input.files[0] && importFile(input.files[0]));
  ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => e.dataTransfer.files[0] && importFile(e.dataTransfer.files[0]));
}
async function importFile(file) {
  const box = $("#import-result");
  const body = new FormData(); body.append("file", file);
  try {
    const { card, already_had } = await getJSON("api/cards/import", { method: "POST", body });
    await loadBinder();
    box.replaceChildren(h("img", { src: cardImg(card.card_id, "reveal") + `?t=${Date.now()}`, alt: card.name }),
      h("div", {}, h("h2", { class: "section" }, already_had ? `${card.name} again!` : `${card.name} joined your binder`),
        h("p", {}, `${card.rarity} · ${card.house} House · from ${card.owners.slice(-2, -1)[0] || "a coworker"}`),
        h("button", { class: "primary", onclick: () => { SD.rival = card.card_id; showTab("showdown"); } }, "Challenge it to a showdown")));
    const r = box.getBoundingClientRect(); burst(r.left + 150, r.top + 200, 30);
  } catch (e) {
    box.replaceChildren(h("p", { class: "err" }, `❄ ${e.message}`));
  }
}

// ---------------------------------------------------------------- rules
async function renderRules() {
  const rules = await getJSON("api/cards/rules");
  const houses = BINDER.houses;
  const cyc = ["Ember", "Frost", "Evergreen", "Tinsel", "Ember"];
  const flow = (id) => INFO.workflows.find(w => w.id === id);
  $("#rules").replaceChildren(
    h("div", { class: "panel" }, h("h3", {}, "Houses"),
      h("p", {}, "Every archetype belongs to a house. Houses beat each other in a cycle; the house with the edge gets +" + rules.house_edge + " in every round."),
      h("div", { class: "cycle" }, cyc.flatMap((x, i) => [h("b", { style: `--hc:${houses[x].colour}` }, `${houses[x].glyph} ${x}`), i < cyc.length - 1 ? h("span", {}, ` ${houses[x].verb} `) : null]))),
    h("div", { class: "panel" }, h("h3", {}, "Rarity and foil"),
      h("table", { class: "rar" }, Object.entries(rules.rarity_budget).map(([r, b]) => h("tr", {}, h("td", { style: `color:${RCOL[r]}` }, r), h("td", {}, `${b} stat points`), h("td", {}, rules.foil[r])))),
      h("p", { class: "note" }, "Stats are rescaled to the rarity's budget, so a Mythic is stronger but a lucky Common can still win a round. Each pack's third card is Rare or better.")),
    h("div", { class: "panel" }, h("h3", {}, "Snowball Showdown"),
      h("ol", {}, h("li", {}, "Best of three. You call rounds 1 and 3, the rival's AI coach calls round 2."),
        h("li", {}, "Each round: the called stat + a snow-flurry roll (1-12) + house edge."),
        h("li", {}, `Play your special once per match for +${rules.special_boost}. The rival can answer with theirs.`),
        h("li", {}, "Beat all four North Pole Bosses for the North Pole Champion badge. Beat a boss to win their card."))),
    ...["card_pack", "snowball_showdown"].map(id => h("div", { class: "panel" }, h("h3", {}, `Behind the AI: ${flow(id).title}`),
      h("p", {}, flow(id).blurb), h("div", { class: "chips", style: "display:flex;gap:6px;flex-wrap:wrap" }, flow(id).patterns.map(p => h("span", { class: "chip" }, p))),
      h("ol", {}, flow(id).steps.map(s => h("li", {}, s))),
      h("p", { class: "note" }, "Traces: run ", h("code", {}, "uv run adk web agents"), ", pick ", h("code", {}, id), " and open the Trace and Events tabs."))),
  );
}

// ---------------------------------------------------------------- snow + boot
(function snow() {
  const c = $("#snow");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const ctx = c.getContext("2d"); let flakes = [];
  const resize = () => { c.width = innerWidth; c.height = innerHeight;
    flakes = Array.from({ length: Math.min(110, Math.floor(innerWidth / 12)) }, () => ({ x: Math.random() * c.width, y: Math.random() * c.height, r: 0.6 + Math.random() * 2, s: 0.3 + Math.random() * 0.8, d: Math.random() * 6 })); };
  addEventListener("resize", resize); resize();
  (function tick() { ctx.clearRect(0, 0, c.width, c.height); ctx.fillStyle = "rgba(255,255,255,.6)";
    for (const f of flakes) { f.y += f.s; f.d += 0.01; f.x += Math.sin(f.d) * 0.4; if (f.y > c.height) { f.y = -4; f.x = Math.random() * c.width; }
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2); ctx.fill(); }
    requestAnimationFrame(tick); })();
})();

(async function boot() {
  INFO = await getJSON("api/info");
  await loadBinder();
  setupPacks(); refreshPackButtons(); setupTrade(); renderRules();
  showTab(location.hash.slice(1) || "binder");
})();
