// Creatures of the North Pole: the card game page. Dependency-free; talks to /api/cards/* and /api/runs/*.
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
const getJSON = async (url, opts) => {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
};
const post = (url, body) => getJSON(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const RAR = ["Common", "Rare", "Epic", "Legendary", "Mythic", "Secret"];
const RCOL = { Common: "#cdcdd2", Rare: "#46a5ff", Epic: "#af64ff", Legendary: "#e8b648", Mythic: "#ff3c78", Secret: "#78ffdc" };
const HGLYPH = { Frost: "❄️", Ember: "🔥", Tinsel: "✨", Evergreen: "🌲" };
const BEATS = { Ember: "Frost", Frost: "Evergreen", Evergreen: "Tinsel", Tinsel: "Ember" };
const ELVES = { Referee: "🏁", "Rival coach": "😈", Scorekeeper: "📊", "Workshop desk": "📋", Jingle: "🎨", Stitch: "🖌️",
  Tinsel: "✍️", Frost: "🎙️", Bow: "🎁", You: "🙋", Join: "🔗", Press: "🖨️", Elf: "🧝" };
const rank = r => RAR.indexOf(r);

let INFO = null, BINDER = null, RULES = null, SET = null, BOSSES = [], FILTER = "all", SORT = "new";

const mine = id => BINDER?.cards.find(c => c.card_id === id);
const thumbFor = (id, legendId) => mine(id) ? `api/cards/card/${id}/thumb`
  : legendId?.startsWith("boss-") ? `api/cards/bosses/${legendId.slice(5)}/thumb.jpg`
  : legendId && legendId !== "custom" ? `api/cards/legend/${legendId}/thumb.jpg` : "api/cards/back.png";

function toast(text, ms = 2800) {
  const t = $("#toast"); t.textContent = text; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), ms);
}
function burst(x, y, n = 26, chars = ["❄", "✦", "★", "❅", "✧"]) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, d = 120 + Math.random() * 260;
    const el = h("span", { class: "burst", style: `left:${x}px;top:${y}px;--dx:${Math.cos(a) * d}px;--dy:${Math.sin(a) * d}px;color:hsl(${Math.random() * 360} 90% 75%)` },
      chars[i % chars.length]);
    document.body.append(el); setTimeout(() => el.remove(), 1300);
  }
}
const centre = el => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
const loadImg = src => new Promise(res => { const i = new Image(); i.onload = i.onerror = () => res(i); i.src = src; });

// ---------------------------------------------------------------- tabs
function showTab(name) {
  if (!$(`#tab-${name}`)) name = "packs";
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  $$(".tab").forEach(t => (t.hidden = t.id !== `tab-${name}`));
  history.replaceState(null, "", `#${name}`);
  if (name === "showdown") renderShowdownSetup();
  if (name === "binder") renderBinder();
}
$$(".tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
addEventListener("hashchange", () => showTab(location.hash.slice(1) || "packs"));

// ---------------------------------------------------------------- runs (same API as the workshop)
async function startRun(workflow, form, file) {
  const body = new FormData();
  body.append("workflow", workflow);
  body.append("form", JSON.stringify(form));
  if (file) body.append("photo", file);
  return { id: (await getJSON("api/runs", { method: "POST", body })).run_id, workflow };
}
function stream(run, onEvent) {
  return new Promise(resolve => {
    const src = new EventSource(`api/runs/${run.id}/events?after=${run.seq ?? -1}`);
    src.onmessage = m => { const ev = JSON.parse(m.data); run.seq = ev.seq; onEvent(ev); };
    src.addEventListener("status", m => { src.close(); resolve(JSON.parse(m.data).status); });
    src.onerror = () => { src.close(); setTimeout(() => stream(run, onEvent).then(resolve), 1500); };
  });
}
// The event stream closes while a run waits for an answer; follow() picks it up again after each reply.
async function follow(run, onEvent) {
  for (;;) {
    const status = await stream(run, onEvent);
    if (status !== "waiting") return status;
    await new Promise(res => (run.wake = res));
  }
}
async function replyRun(run, text) {
  await post(`api/runs/${run.id}/reply`, { text });
  const w = run.wake; run.wake = null; w?.();
}
const parseOut = o => { try { return typeof o === "string" ? JSON.parse(o) : o; } catch { return null; } };

// A compact live timeline plus "Behind the AI" (pattern, steps and each node's output).
function runPanel(box, workflowId) {
  const wf = INFO.workflows.find(w => w.id === workflowId);
  const tl = h("div", { class: "tl" });
  const trace = h("div", {});
  const spend = h("p", { class: "note" });
  box.replaceChildren(h("details", { class: "behind", open: false },
    h("summary", {}, `Behind the AI: ${wf.title}, its ADK graph and every step's output`),
    h("div", { class: "chips" }, wf.patterns.map(p => h("span", { class: "chip" }, p))),
    h("ol", {}, wf.steps.map(s => h("li", {}, s))),
    tl, trace, spend,
    h("p", { class: "note" }, "Full traces: ", h("a", { href: `./#runs` }, "the workshop's Runs & traces page"),
      " opens any run in ADK's own dev UI (it starts the dev UI for you).")));
  const row = (who, what, msg, ms = "", cls = "") => h("div", { class: `ev ${cls}` },
    h("span", {}, ELVES[who] || "🧝"),
    h("div", {}, h("span", { class: "who" }, who), what ? h("span", { class: "what" }, ` · ${what}`) : "", msg ? h("div", {}, msg) : ""),
    h("span", { class: "ms" }, ms));
  return ev => {
    if (ev.kind === "step") {
      tl.append(row(ev.who, ev.what, "", `${(ev.ms / 1000).toFixed(1)}s`));
      trace.append(h("details", {}, h("summary", {}, `${ELVES[ev.who] || ""} ${ev.who} · ${ev.node} · ${(ev.ms / 1000).toFixed(1)}s`),
        h("pre", {}, typeof ev.output === "string" ? ev.output : JSON.stringify(ev.output, null, 1))));
    } else if (ev.kind === "message") tl.append(row("Workshop desk", "", ev.text, `${ev.t}s`));
    else if (ev.kind === "you") tl.append(row("You", "your move", ev.text, `${ev.t}s`));
    else if (ev.kind === "error") tl.append(row("Elf", "something went wrong", ev.text, "", "error"));
    else if (ev.kind === "done" && ev.spend)
      spend.textContent = `Spent: ${ev.spend.images} image(s), about $${ev.spend.usd.toFixed(2)}` + (ev.spend.models.length ? ` on ${ev.spend.models.join(", ")}` : "") + ". Text calls cost a fraction of a cent.";
  };
}

// ---------------------------------------------------------------- wallet and binder data
async function loadBinder() {
  const before = BINDER;
  BINDER = await getJSON("api/cards/binder");
  renderWallet(before);
  renderPackHome();
  if (!$("#tab-binder").hidden) renderBinder();
}

function renderWallet(before) {
  const b = BINDER;
  const input = h("input", { value: b.collector, placeholder: "Your name", maxlength: 30, "aria-label": "Collector name" });
  input.addEventListener("change", async () => { await post("api/cards/collector", { name: input.value }); toast("Collector name saved"); loadBinder(); });
  const coin = (val, label, key, extra = {}) => h("div", { class: `coin ${before && before[key] !== b[key] ? "pop" : ""}`, ...extra }, h("b", {}, val), h("span", {}, label));
  $("#wallet").replaceChildren(
    h("div", { class: "coin me" }, input, h("span", {}, "Collector")),
    coin(`🎟 ${b.tickets}`, "Pack tickets", "tickets", { title: "Open a pack with one ticket" }),
    coin(`❄ ${b.snow}`, "Snowflakes", "snow", { title: `${b.snow_per_ticket} buy a ticket; they also polish cards` }),
    coin(b.score.toLocaleString(), `Score · ${b.rank}`, "score", { title: "Binder score: the sum of your best copy of every card, plus set bonuses" }),
  );
}

// ---------------------------------------------------------------- packs
function renderPackHome() {
  const b = BINDER;
  $("#open-pack").textContent = b.tickets ? `Open a pack · 🎟 1 of ${b.tickets}` : "No tickets left";
  $("#open-pack").disabled = !b.tickets;
  const daily = $("#claim-daily");
  daily.disabled = !b.daily_ready;
  daily.textContent = b.daily_ready ? "Claim today's free ticket 🎁" : "Daily ticket claimed ✓";
  const left = b.pity.every - b.pity.since;
  $("#pity").replaceChildren(h("span", {}, left <= 1 ? "Next pack: Legendary or better guaranteed!" : `Legendary or better guaranteed within ${left} packs`),
    h("div", { class: "bar" }, h("i", { style: `width:${100 * b.pity.since / b.pity.every}%` })));
  if (RULES) {
    const hit = RULES.pack_slots.at(-1), tot = Object.values(hit).reduce((a, x) => a + x, 0);
    $("#odds").replaceChildren(h("span", { style: "--rc:#888;border-color:#555;color:#bbb" }, "Last card:"),
      ...Object.entries(hit).map(([r, w]) => h("span", { style: `--rc:${RCOL[r]}` }, `${r} ${(100 * w / tot).toFixed(1)}%`)));
  }
  if (b.snow >= b.snow_per_ticket && !$("#buy-ticket")) {
    $(".pack-cta").append(h("button", { class: "ghost", id: "buy-ticket", onclick: buyTicket }, `Buy a ticket · ❄ ${b.snow_per_ticket}`));
  } else if (b.snow < b.snow_per_ticket) $("#buy-ticket")?.remove();
}
async function buyTicket() {
  try { await post("api/cards/buy-ticket"); toast("+1 pack ticket"); loadBinder(); } catch (e) { toast(e.message); }
}
$("#claim-daily").addEventListener("click", async e => {
  try { await post("api/cards/daily"); burst(...centre(e.target), 18, ["🎟", "❄", "✦"]); toast("+1 pack ticket. See you tomorrow!"); loadBinder(); }
  catch (err) { toast(err.message); }
});
$("#open-pack").addEventListener("click", openPack);
$("#pack-btn").addEventListener("click", openPack);

const OPEN = { busy: false };
async function openPack() {
  if (OPEN.busy) return;
  if (!BINDER.tickets) { toast("No tickets: claim your daily ticket, win a Showdown or melt duplicates."); return; }
  OPEN.busy = true;
  const ov = $("#opening"), stage = $("#opening-stage"), title = $("#opening-title"), hint = $("#opening-hint"), done = $("#opening-done");
  ov.hidden = false; done.hidden = true; done.replaceChildren();
  title.textContent = "Tear the foil"; hint.textContent = "Tap the pack";
  const pack = $("#pack-btn").cloneNode(true); pack.removeAttribute("id");
  const big = h("button", { class: "big-pack", "aria-label": "Tear the pack open" }, pack);
  stage.hidden = false;
  stage.replaceChildren(big);
  const state = { ids: null, isNew: [], hype: null, torn: false, error: null, alt: false };
  let run;
  try { run = await startRun("card_pack", {}); }
  catch (e) { title.textContent = "The press jammed"; hint.textContent = e.message; addClose(done); OPEN.busy = false; return; }
  const panel = runPanel($("#pack-run"), "card_pack");
  stream(run, ev => {
    panel(ev);
    if (ev.kind === "message" && /Alt Art/.test(ev.text)) state.alt = true;
    if (ev.kind === "message" && /No pack tickets|Nothing was spent/.test(ev.text)) state.error = ev.text;
    if (ev.kind === "step" && ev.node.endsWith("_assemble")) { const o = parseOut(ev.output); state.ids = o?.card_ids; state.isNew = o?.new || []; }
    if (ev.kind === "step" && ev.node.endsWith("_announcer")) state.hype = parseOut(ev.output);
    if (ev.kind === "error") state.error = ev.text;
  }).then(() => { if (!state.ids && !state.error) state.error = "The pack didn't finish. Check the timeline below."; });
  await new Promise(res => big.addEventListener("click", res, { once: true }));
  big.classList.add("torn"); burst(...centre(big), 14, ["✦", "❄"]);
  await sleep(500);
  big.classList.add("shake");
  for (let i = 0; !state.ids && !state.error; i++) {
    title.textContent = state.alt ? "Painting an Alt Art…" : "The press is printing…";
    hint.textContent = state.alt ? "A one-of-a-kind picture is being painted for your best card" : ["Shuffling the deck", "Checking the foil", "Sealing the cards"][i % 3];
    await sleep(400);
  }
  if (state.error) { title.textContent = "No pack this time"; hint.textContent = state.error; addClose(done); OPEN.busy = false; loadBinder(); return; }
  await loadBinder();
  const cards = state.ids.map((id, i) => ({ ...mine(id), isNew: state.isNew[i] }));
  hint.textContent = "Getting the cards ready…";
  await Promise.all(cards.map(c => loadImg(`api/cards/card/${c.card_id}/png`)));
  big.classList.add("gone"); await sleep(400);
  await revealStack(stage, cards, title, hint);
  stage.hidden = true;
  title.textContent = state.hype?.headline || "Pack opened!";
  hint.textContent = "";
  done.hidden = false;
  done.replaceChildren(packSummary(cards));
  OPEN.busy = false;
}

function addClose(box) {
  box.hidden = false;
  box.append(h("div", { class: "actions" }, h("button", { class: "primary", onclick: closeOpening }, "Close")));
}
function closeOpening() { $("#opening").hidden = true; $("#opening-stage").replaceChildren(); $("#opening-stage").hidden = false; loadBinder(); }

async function revealStack(stage, cards, title, hint) {
  const tray = h("div", { class: "tray" });
  const stack = h("div", { class: "stack" });
  stage.replaceChildren(stack); stage.after(tray); stage._tray?.remove(); stage._tray = tray;
  const els = cards.map((c, i) => {
    const shiny = ["holo", "prism", "alt_art", "gold"].includes(c.variant);
    const el = h("div", { class: "scard", style: `--rc:${RCOL[c.rarity]};z-index:${10 - i};transform:translate(${i * 3}px, ${i * -3}px)` },
      h("div", { class: "in" },
        h("div", { class: "backf" }, h("img", { src: "api/cards/back.png", alt: "Card back" })),
        h("div", { class: "face" }, h("img", { src: `api/cards/card/${c.card_id}/png`, alt: c.name }),
          shiny ? h("div", { class: `holo-sheen ${c.variant === "gold" ? "gold" : ""}` }) : null)));
    stack.append(el);
    return el;
  });
  let skip = false;
  const skipBtn = h("button", { class: "ghost", onclick: () => { skip = true; skipBtn.remove(); } }, "Reveal all");
  hint.after(skipBtn);
  for (let i = 0; i < cards.length; i++) {
    const c = cards[i], el = els[i];
    title.textContent = `Card ${i + 1} of ${cards.length}`;
    el.style.transform = "none";
    if (rank(c.rarity) >= 1) el.classList.add("tell");
    hint.textContent = skip ? "" : rank(c.rarity) >= 3 ? "This one is glowing…" : "Tap to flip";
    if (!skip) await new Promise(res => { el.addEventListener("click", res, { once: true }); document.addEventListener("keydown", res, { once: true }); });
    el.classList.remove("tell");
    if (rank(c.rarity) >= 3 && !skip) { el.classList.add("suspense"); hint.textContent = "…"; await sleep(900); el.classList.remove("suspense"); }
    el.classList.add("flipped");
    await sleep(380);
    if (rank(c.rarity) >= 4) { const f = $("#flash"); f.className = `flash go ${c.rarity === "Secret" ? "secret" : ""}`; setTimeout(() => (f.className = "flash"), 1300); }
    if (rank(c.rarity) >= 2) burst(...centre(el), rank(c.rarity) >= 4 ? 70 : rank(c.rarity) >= 3 ? 44 : 20);
    el.append(h("div", { class: "pull-tag" },
      h("span", { class: "pill rar", style: `--rc:${RCOL[c.rarity]}` }, c.rarity),
      c.variant !== "normal" ? h("span", { class: "pill" }, c.variant_label) : null,
      h("span", { class: `pill ${c.isNew ? "new" : "dupe"}` }, c.isNew ? "New!" : "Duplicate")));
    title.textContent = `${c.name} · ${c.grade_name} ${c.grade}`;
    hint.textContent = skip ? "" : i < cards.length - 1 ? "Tap for the next card" : "Tap to see your pack";
    if (!skip) await new Promise(res => { el.addEventListener("click", res, { once: true }); document.addEventListener("keydown", res, { once: true }); });
    else await sleep(500);
    el.classList.add("gone");
    tray.append(h("img", { src: `api/cards/card/${c.card_id}/thumb`, alt: c.name, style: `--rc:${RCOL[c.rarity]}` }));
  }
  skipBtn.remove();
  tray.remove();
}

function packSummary(cards) {
  const dupes = cards.filter(c => !c.isNew);
  const wrap = h("div", {});
  const grid = h("div", { class: "summary" }, cards.map(c => {
    const best = BINDER.cards.filter(x => x.legend_id === c.legend_id && x.card_id !== c.card_id).sort((a, b) => b.score - a.score)[0];
    const act = h("div", { class: "act" });
    if (best) {
      act.append(h("button", { class: "ghost", title: `Feed it to your best ${c.name}: +60 XP, keeps the better finish and grade`,
        onclick: async e => { try { const r = await post("api/cards/merge", { target: best.card_id, fodder: c.card_id }); e.target.closest(".sc").style.opacity = .4; act.replaceChildren(h("span", { class: "pill" }, r.levelled ? `Level ${r.card.level}!` : `+XP`)); toast(`Merged into ${c.name}${r.levelled ? `: now level ${r.card.level}!` : ""}`); loadBinder(); } catch (err) { toast(err.message); } } }, "Merge"));
      act.append(h("button", { class: "ghost", title: "Melt into snowflakes",
        onclick: async e => { try { const r = await post("api/cards/melt", { card_id: c.card_id }); e.target.closest(".sc").style.opacity = .4; act.replaceChildren(h("span", { class: "pill" }, `+${r.snow} ❄`)); loadBinder(); } catch (err) { toast(err.message); } } }, `Melt +${c.melt}❄`));
    }
    return h("div", { class: "sc", style: `--rc:${RCOL[c.rarity]}` },
      h("div", { class: "pull-tag" }, h("span", { class: `pill ${c.isNew ? "new" : "dupe"}` }, c.isNew ? "New" : "Dupe")),
      h("img", { src: `api/cards/card/${c.card_id}/thumb`, alt: c.name, onclick: () => openCard(c.card_id) }), act);
  }));
  const again = h("button", { class: "primary", onclick: () => { closeOpening(); setTimeout(openPack, 60); } }, `Open another · 🎟 ${BINDER.tickets} left`);
  again.disabled = !BINDER.tickets;
  wrap.append(h("div", { class: "summary-head" },
    h("span", { class: "hype" }, `${dupes.length ? `${dupes.length} duplicate${dupes.length > 1 ? "s" : ""}: merge to level up, or melt into snowflakes` : "All new cards!"} · Set ${BINDER.set_owned}/${BINDER.set_size}`),
    h("div", { class: "actions", style: "margin:0" }, again, h("button", { class: "ghost", onclick: () => { closeOpening(); showTab("binder"); } }, "To my binder"),
      h("button", { class: "ghost", onclick: closeOpening }, "Close"))), grid);
  return wrap;
}

// ---------------------------------------------------------------- binder
function renderBinder() {
  if (!BINDER) return;
  const b = BINDER;
  const ranks = RULES?.ranks || [];
  const next = ranks.find(([need]) => need > b.score);
  const prev = [...ranks].reverse().find(([need]) => need <= b.score) || [0];
  const pct = next ? 100 * (b.score - prev[0]) / (next[0] - prev[0]) : 100;
  $("#score-board").replaceChildren(
    h("div", { class: "stat rank" }, h("b", {}, b.rank), h("span", {}, next ? `${(next[0] - b.score).toLocaleString()} points to ${next[1]}` : "Top rank!"), h("div", { class: "bar" }, h("i", { style: `width:${pct}%` }))),
    h("div", { class: "stat" }, h("b", {}, b.score.toLocaleString()), h("span", {}, `Binder score${b.bonus ? ` (incl. ${b.bonus} bonus)` : ""}`)),
    h("div", { class: "stat" }, h("b", {}, `${b.set_owned}/${b.set_size}`), h("span", {}, "Set collected"), h("div", { class: "bar" }, h("i", { style: `width:${100 * b.set_owned / b.set_size}%` }))),
    h("div", { class: "stat", style: "border-color:var(--secret)" }, h("b", {}, `${b.bosses_beaten.length}/4`), h("span", {}, "Bosses beaten")),
    h("div", { class: "stat" }, h("b", {}, b.cards.length), h("span", {}, `Cards · ${b.packs_opened} packs opened`)),
    h("div", { class: "badges" }, (b.badges.length ? b.badges : ["No badges yet: win a Showdown, finish a House, beat the Gauntlet"]).map(x => h("span", { class: "badge" }, `🏅 ${x}`))),
    h("div", { class: "binder-acts" },
      h("a", { class: "ghost", href: "api/cards/poster.png", target: "_blank", style: "text-decoration:none;padding:9px 16px;border:1px solid var(--line);font-family:var(--label);font-weight:700;text-transform:uppercase;letter-spacing:.06em" }, "Share poster"),
      h("button", { class: "ghost", onclick: meltDupes }, "Melt all duplicates"),
    ));
  // showcase
  const show = b.showcase.map(mine).filter(Boolean);
  $("#showcase").replaceChildren(...[0, 1, 2].map(i => show[i]
    ? h("img", { src: `api/cards/card/${show[i].card_id}/thumb`, alt: show[i].name, onclick: () => openCard(show[i].card_id) })
    : h("div", { class: "slot" }, "Open a card and press Showcase")));
  // the set
  $("#set-progress").textContent = `${b.set_owned} of ${b.set_size} creatures · ${b.bosses_beaten.length} of 4 secret bosses`;
  $("#set-grid").replaceChildren(...b.slots.map(s => {
    const secret = s.legend_id.startsWith("boss-");
    const src = s.best ? `api/cards/card/${s.best}/thumb` : secret ? `api/cards/bosses/${s.legend_id.slice(5)}/thumb.jpg` : `api/cards/legend/${s.legend_id}/thumb.jpg`;
    return h("div", { class: `sslot ${s.owned ? "" : "missing"} ${secret ? "secret" : ""}`, style: `--hc:${b.houses[s.house].colour}`,
      title: s.owned ? `${s.name} the ${s.species}` : secret ? "Secret rare: beat this boss in the Gauntlet, or pull it from a pack" : `${s.rarity} · ${s.house} House`,
      onclick: () => s.best ? openCard(s.best) : null },
      h("img", { src, alt: s.owned ? s.name : "Not collected yet", loading: "lazy" }),
      h("span", { class: "no" }, `#${String(s.no).padStart(2, "0")}`),
      s.copies > 1 ? h("span", { class: "copies" }, `×${s.copies}`) : null,
      s.owned ? null : h("div", { class: "q" }, h("b", {}, "?"), secret ? "Secret" : s.rarity));
  }));
  // all cards
  $("#card-count").textContent = `${b.cards.length} cards`;
  const filters = [["all", "All"], ["dupes", "Duplicates"], ...Object.keys(b.houses).map(x => [x, `${HGLYPH[x]} ${x}`]), ...RAR.slice(1).map(r => [r, r]), ["custom", "My cards"]];
  $("#filters").replaceChildren(...filters.map(([k, label]) => h("button", { "aria-pressed": FILTER === k, onclick: () => { FILTER = k; renderBinder(); } }, label)),
    h("button", { "aria-pressed": false, onclick: () => { SORT = { new: "rating", rating: "score", score: "new" }[SORT]; renderBinder(); } }, `Sort: ${{ new: "newest", rating: "rating", score: "score" }[SORT]}`));
  let list = b.cards.filter(c => FILTER === "all" || (FILTER === "dupes" ? c.copies > 1 : FILTER === "custom" ? c.legend_id === "custom" : c.house === FILTER || c.rarity === FILTER));
  if (SORT === "rating") list = [...list].sort((x, y) => y.rating - x.rating);
  if (SORT === "score") list = [...list].sort((x, y) => y.score - x.score);
  $("#all-cards").replaceChildren(...(list.length ? list.map(tile) : [h("p", { class: "empty" }, b.cards.length ? "No cards match this filter." : "Your binder is empty. Open a pack!")]));
  // battles
  $("#battles").replaceChildren(...(b.battles.length ? b.battles.map(x => h("div", { class: `battle ${x.won ? "won" : "lost"}` },
    h("span", {}, `${x.won ? "Won" : "Lost"} vs ${x.rival}${x.mode === "gauntlet" ? ` · Gauntlet, ${x.bosses.length} boss${x.bosses.length === 1 ? "" : "es"} beaten` : ""}`),
    h("span", { class: "note" }, `${x.score} · ${x.at.replace("T", " ").slice(0, 16)}`))) : [h("p", { class: "note" }, "No battles yet.")]));
}
const tile = c => h("button", { class: "tile", onclick: () => openCard(c.card_id), title: `${c.name}: ${c.rarity} ${c.variant_label}, ${c.grade_name}` },
  h("img", { src: `api/cards/card/${c.card_id}/thumb`, alt: c.name, loading: "lazy", style: `box-shadow:0 0 ${rank(c.rarity) * 5}px ${RCOL[c.rarity]}` }),
  h("span", { class: "cap" }, h("span", {}, `${c.rating} · Lv ${c.level}`), h("span", {}, c.copies > 1 ? `×${c.copies}` : c.variant !== "normal" ? c.variant_label : `G${c.grade}`)));

async function meltDupes() {
  const n = BINDER.cards.filter(c => c.copies > 1).length;
  if (!n) { toast("No duplicates to melt."); return; }
  const r = await post("api/cards/melt-duplicates");
  toast(`Melted ${r.melted} duplicate${r.melted === 1 ? "" : "s"} for ${r.snow} ❄ (kept your best copy of each).`);
  loadBinder();
}

// ---------------------------------------------------------------- card modal
function tiltable(src, variant) {
  const glare = h("div", { class: `glare ${variant === "normal" ? "normal" : ""}`, style: `--o:${{ normal: .2, holo: .45, gold: .4, prism: .6, alt_art: .5 }[variant] || .3}` });
  const card = h("div", { class: "card3d" }, h("img", { src, alt: "" }), glare);
  const wrap = h("div", { class: "tilt" }, card);
  wrap.addEventListener("pointermove", e => {
    const r = wrap.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    card.style.transform = `rotateY(${(x - .5) * 22}deg) rotateX(${(.5 - y) * 22}deg)`;
    glare.style.setProperty("--x", `${x * 100}%`); glare.style.setProperty("--y", `${y * 100}%`); glare.style.setProperty("--a", 90 + x * 60);
  });
  wrap.addEventListener("pointerleave", () => (card.style.transform = ""));
  return wrap;
}

function openCard(id) {
  const c = mine(id);
  if (!c) return;
  const dupes = BINDER.cards.filter(x => x.legend_id === c.legend_id && x.card_id !== c.card_id && c.legend_id !== "custom");
  const polish = c.grade >= 9 ? null : 15 * (c.grade + 1);
  const inShow = BINDER.showcase.includes(id);
  const lvlPct = c.next_level_xp ? 100 * c.xp / c.next_level_xp : 100;
  const msg = h("div", {});
  const act = async (fn, ok) => { try { const r = await fn(); if (ok) toast(ok(r)); await loadBinder(); mine(id) ? openCard(id) : $("#modal").close(); } catch (e) { toast(e.message); } };
  const confirmTrade = () => msg.replaceChildren(h("div", { class: "confirm" }, h("span", {}, `Trade ${c.name} away? It leaves your binder and downloads as a card file to send.`),
    h("button", { class: "primary", onclick: async () => {
      const r = await fetch(`api/cards/card/${id}/trade`, { method: "POST" });
      if (!r.ok) { toast((await r.json()).detail); return; }
      const blob = await r.blob(), a = h("a", { href: URL.createObjectURL(blob), download: `${c.name.replace(/ /g, "-")}-${c.rarity}-${id}.png` });
      document.body.append(a); a.click(); a.remove();
      toast("Card file downloaded. Send it to a coworker! +5 ❄"); $("#modal").close(); loadBinder();
    } }, "Trade away"), h("button", { class: "ghost", onclick: () => msg.replaceChildren() }, "Keep it")));
  const stat = (label, v, max = 99) => h("div", { class: "statrow" }, h("span", {}, label), h("i", {}, h("b", { style: `width:${100 * v / max}%` })), h("span", {}, v));
  $("#modal-body").replaceChildren(h("div", { class: "mgrid", style: `--rc:${RCOL[c.rarity]}` },
    tiltable(`api/cards/card/${id}/png`, c.variant),
    h("div", {},
      h("div", { class: "meta" }, `${c.number} · ${HGLYPH[c.house]} ${c.house} House · ${c.rarity}${c.lucky ? " · Lucky" : ""}`),
      h("h2", {}, c.name),
      h("div", { class: "meta" }, c.title || c.species),
      h("p", {}, h("i", {}, c.flavour)),
      h("div", { class: "statrow" }, h("span", {}, "Rating"), h("i", {}, h("b", { style: `width:${c.rating}%;background:var(--rc)` })), h("span", {}, c.rating)),
      stat("Cheer (HP)", c.stats.cheer), stat("Throw (damage)", c.stats.throw, 50), stat("Dash (speed)", c.stats.dash),
      h("p", {}, h("b", {}, `Ability · ${c.ability_name}: `), c.ability_text),
      h("div", { class: "meta" }, `Level ${c.level} · ${c.xp} XP${c.next_level_xp ? ` / ${c.next_level_xp}` : " (max)"}`), h("div", { class: "xp" }, h("i", { style: `width:${lvlPct}%` })),
      h("dl", { class: "kv" },
        h("dt", {}, "Finish"), h("dd", {}, `${c.variant_label}${c.variant !== "normal" ? ` (×${RULES?.variants[c.variant].score_mult} score)` : ""}`),
        h("dt", {}, "Condition"), h("dd", {}, `${c.grade}/10 ${c.grade_name}`),
        h("dt", {}, "Binder score"), h("dd", {}, c.score),
        h("dt", {}, "Record"), h("dd", {}, `${c.wins || 0}W ${c.losses || 0}L`),
        h("dt", {}, "Copies"), h("dd", {}, dupes.length ? `${dupes.length + 1} (duplicates can be merged)` : "1"),
        h("dt", {}, "Owners"), h("dd", {}, (c.owners || []).join(" → ") || "-")),
      h("div", { class: "acts" },
        dupes.length ? h("button", { class: "main", title: "Feed your weakest duplicate into this card", onclick: () => act(() => post("api/cards/merge", { target: id, fodder: [...dupes].sort((a, b) => a.score - b.score)[0].card_id }), r => r.levelled ? `Level up! ${c.name} is now level ${r.card.level}` : "+XP: merged a duplicate") }, `Merge a duplicate (+${RULES?.xp.merge} XP)`) : null,
        h("button", { onclick: () => act(() => post("api/cards/showcase", { ids: inShow ? BINDER.showcase.filter(x => x !== id) : [id, ...BINDER.showcase].slice(0, 3) }), () => inShow ? "Removed from showcase" : "In your showcase") }, inShow ? "Remove from showcase" : "Showcase"),
        polish ? h("button", { disabled: BINDER.snow < polish, title: `Raise the condition to ${c.grade + 1}`, onclick: () => act(() => post("api/cards/polish", { card_id: id }), r => `Polished to ${r.card.grade_name}`) }, `Polish · ❄ ${polish}`) : null,
        h("button", { onclick: () => act(() => post("api/cards/melt", { card_id: id }), r => `Melted for ${r.snow} ❄`) }, `Melt · +${c.melt} ❄`),
        h("button", { onclick: confirmTrade }, "Trade away"),
        h("a", { href: `api/cards/card/${id}/holo?download=1` }, "Foil GIF"),
        h("a", { href: `api/cards/card/${id}/png?download=1` }, "Download PNG")),
      msg)));
  if (!$("#modal").open) $("#modal").showModal();
}
$("#modal-close").addEventListener("click", () => $("#modal").close());
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") $("#modal").close(); });

// ---------------------------------------------------------------- showdown
const SD = { mode: "friendly", opp: "random", team: [], run: null, board: null };
$$("#sd-modes .mode").forEach(b => b.addEventListener("click", () => { SD.mode = b.dataset.mode; renderShowdownSetup(); }));

function renderShowdownSetup() {
  if (!BINDER) return;
  $$("#sd-modes .mode").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === SD.mode));
  $("#sd-opp-wrap").hidden = SD.mode === "gauntlet";
  const traded = BINDER.cards.filter(c => (c.owners || []).length > 1).length;
  const opt = (key, el) => { el.classList.toggle("on", SD.opp === key); el.addEventListener("click", () => { SD.opp = key; renderShowdownSetup(); }); return el; };
  $("#sd-rivals").replaceChildren(
    opt("random", h("button", { class: "pick wild" }, "Wild team", h("small", {}, "3 creatures near your strength"))),
    opt("binder", h("button", { class: "pick wild", disabled: traded < 3 }, "Trade pile", h("small", {}, traded >= 3 ? "your coworkers' traded cards" : `needs 3 traded cards (${traded})`))),
    ...BOSSES.map(b => opt(b.boss_id, h("button", { class: "pick", title: `${b.name}: ${b.species}, ${b.house} House, Rating ${b.rating}` },
      h("img", { src: b.thumb, alt: b.name }), b.beaten ? h("span", { class: "beat" }, "Beaten") : null,
      h("span", { class: "cap" }, `${b.name} · ${b.rating}`)))));
  const cards = [...BINDER.cards].sort((a, b) => b.rating - a.rating);
  SD.team = SD.team.filter(mine);
  $("#sd-team-note").textContent = cards.length >= 3 ? "tap up to three cards; empty picks your best three" : "you'll borrow starter cards until your binder has three";
  $("#sd-mine").replaceChildren(...(cards.length ? cards.slice(0, 40).map(c => {
    const i = SD.team.indexOf(c.card_id);
    return h("button", { class: `pick ${i >= 0 ? "on" : ""}`, onclick: () => {
      SD.team = i >= 0 ? SD.team.filter(x => x !== c.card_id) : [...SD.team, c.card_id].slice(-3); renderShowdownSetup(); } },
      h("img", { src: `api/cards/card/${c.card_id}/thumb`, alt: c.name, loading: "lazy" }), i >= 0 ? h("span", { class: "order" }, i + 1) : null,
      h("span", { class: "cap" }, `${HGLYPH[c.house]} ${c.name} · ${c.rating}`));
  }) : [h("p", { class: "note" }, "No cards yet: open a pack first, or play with borrowed starters.")]));
  $("#sd-go").textContent = SD.mode === "gauntlet" ? "Enter the Gauntlet ❄" : "Start the showdown ❄";
}

$("#sd-go").addEventListener("click", async () => {
  const form = { mode: SD.mode, team: SD.team.join(",") };
  if (SD.mode === "friendly") form.opponent = SD.opp;
  let run;
  try { run = await startRun("snowball_showdown", form); } catch (e) { toast(e.message); return; }
  SD.run = run; SD.board = null;
  $("#sd-setup").hidden = true; $("#sd-result").hidden = true; $("#sd-arena").hidden = false;
  $("#sd-feed").replaceChildren(); $("#sd-moves").replaceChildren(h("p", { class: "note" }, "Dealing the teams…"));
  $("#sd-title").textContent = SD.mode === "gauntlet" ? "The North Pole Gauntlet" : "Snowball Showdown";
  const panel = runPanel($("#sd-run"), "snowball_showdown");
  let lastMsg = "";
  const queue = [];
  let busy = false;
  const pump = async () => { if (busy) return; busy = true; while (queue.length) await queue.shift()(); busy = false; };
  follow(run, ev => {
    panel(ev);
    if (ev.kind === "message") { lastMsg = ev.text; queue.push(() => feedMessage(ev.text)); }
    if (ev.kind === "ask") queue.push(() => onAsk(ev.payload || {}));
    if (ev.kind === "result") queue.push(() => showResult(ev, lastMsg));
    if (ev.kind === "error") queue.push(async () => feed(ev.text, "rival"));
    pump();
  });
});

function feed(text, cls = "") {
  const f = $("#sd-feed");
  f.prepend(h("div", { class: `line ${cls}` }, text));
}
async function feedMessage(text) {
  const m = text.match(/^💬 (.+?): “(.+?)” ?(.*)$/s);
  if (m) {
    const t = $("#sd-taunt"); t.textContent = `${m[1]}: “${m[2]}”`; t.hidden = false;
    clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 4200);
    feed(`${m[1]}: “${m[2]}”`, "rival");
    if (m[3]) feed(m[3]);
  } else if (/^(SNOWBALL|THE NORTH POLE)/.test(text) || /^🎁/.test(text)) feed(text, "big");
  else if (!/^Rewards|Replay saved/.test(text)) feed(text.split("\n")[0]);
}

function fighterImg(f) { return thumbFor(f.card_id, f.legend_id); }
function hpBar(f) {
  const p = f.max ? f.cheer / f.max : 0;
  return h("div", { class: "hp" }, h("i", { class: p < .3 ? "low" : p < .6 ? "mid" : "", style: `width:${100 * p}%` }));
}
function renderBoard(b) {
  SD.board = b;
  $("#sd-turn").textContent = `${b.fights > 1 ? `Fight ${b.fight} of ${b.fights} · ` : ""}Turn ${b.turn} · vs ${b.rival_name}`;
  const mini = (f, i, s) => h("div", { class: `mini ${i === s.active ? "active" : ""} ${f.ko ? "ko" : ""}`, title: `${f.name}: ${f.ability_name}, ${f.ability_text}` },
    h("b", {}, `${HGLYPH[f.house]} ${f.name}`), hpBar(f), h("span", { class: "note" }, f.ko ? "Snowed under" : `${f.cheer}/${f.max}`));
  $("#sd-rival-row").replaceChildren(...b.rival.team.map((f, i) => mini(f, i, b.rival)));
  $("#sd-you-row").replaceChildren(...b.you.team.map((f, i) => mini(f, i, b.you)));
  const big = (f, s, el) => el.replaceChildren(
    h("img", { src: fighterImg(f), alt: f.name }),
    h("div", {}, h("div", { class: "nm" }, f.name), h("div", { class: "sub2" }, `${HGLYPH[f.house]} ${f.house} · ${f.rarity} · Rating ${f.rating}`),
      hpBar(f), h("div", { class: "hpn" }, `${f.cheer} / ${f.max} Cheer`),
      h("div", { class: "sub2" }, `Throw ${f.throw + s.boost + f.throw_mod} · Dash ${f.dash + s.dash_boost} · ${f.ability_name}${f.uses_left ? "" : " (used)"}`)));
  big(b.rival.team[b.rival.active], b.rival, $("#sd-rival-active"));
  big(b.you.team[b.you.active], b.you, $("#sd-you-active"));
}

async function animateLog(log) {
  for (const e of log) {
    const from = e.who === "you" ? $("#sd-you-active") : $("#sd-rival-active");
    const to = e.who === "you" ? $("#sd-rival-active") : $("#sd-you-active");
    if (e.kind === "hit" || e.kind === "blocked") {
      const [x1, y1] = centre(from.querySelector("img")), [x2, y2] = centre(to.querySelector("img"));
      const ball = h("div", { class: "snowball", style: `left:${x1}px;top:${y1}px;position:fixed` });
      document.body.append(ball);
      await ball.animate([{ transform: "translate(-50%,-50%) scale(.6)" }, { transform: `translate(calc(${x2 - x1}px - 50%), calc(${y2 - y1}px - 50%)) scale(1.2)`, offset: 1 }],
        { duration: 420, easing: "cubic-bezier(.3,.6,.4,1)" }).finished.catch(() => {});
      ball.remove();
      if (e.kind === "hit") {
        to.classList.remove("hit"); void to.offsetWidth; to.classList.add("hit");
        to.append(h("div", { class: `dmg ${e.crit ? "crit" : ""}` }, `-${e.damage}${e.super ? "!" : ""}`));
        if (e.super || e.crit) burst(x2, y2, 12, ["❄", "✦"]);
      } else to.append(h("div", { class: "dmg heal" }, "Blocked"));
      setTimeout(() => $$(".dmg").forEach(d => d.remove()), 1000);
      await sleep(380);
    } else if (e.kind === "heal") {
      from.classList.remove("heal"); void from.offsetWidth; from.classList.add("heal"); await sleep(500);
    } else if (e.kind === "ko") {
      await sleep(250);
    }
  }
}

async function onAsk(p) {
  const box = $("#sd-moves");
  if (p.gifts) {
    renderBoard(p.board);
    box.classList.remove("live");
    box.replaceChildren(h("div", { style: "width:100%" },
      h("h3", { class: "section", style: "margin:6px 0" }, `Pick a gift before ${p.next_boss.name} (${HGLYPH[p.next_boss.house]} ${p.next_boss.house})`),
      h("div", { class: "gifts" }, p.gifts.map(g => h("button", { class: "gift", onclick: async () => {
        box.replaceChildren(h("p", { class: "note" }, `${g.name}!`)); await replyRun(SD.run, g.id); } }, h("b", {}, `🎁 ${g.name}`), g.text)))));
    return;
  }
  if (p.log?.length) await animateLog(p.log);
  renderBoard(p);
  const me = p.you.team[p.you.active], foe = p.rival.team[p.rival.active];
  const send = async (text, label) => { box.classList.remove("live"); $$("button", box).forEach(b => (b.disabled = true)); feed(`You: ${label}`); await replyRun(SD.run, text); };
  const pv = p.preview.you;
  const moves = [h("button", { class: "throw", onclick: () => send("throw", "Throw!") },
    h("b", {}, "❄ Throw"), h("span", {}, `about ${pv.damage} damage${pv.super ? " · super effective!" : pv.resisted ? " · resisted house" : ""}`))];
  moves.push(h("button", { disabled: !me.uses_left, title: me.ability_text, onclick: () => send("ability", me.ability_name) },
    h("b", {}, `★ ${me.ability_name}`), h("span", {}, me.uses_left ? me.ability_text : "Used this fight")));
  p.you.team.forEach((f, i) => {
    if (i === p.you.active || f.ko) return;
    const good = BEATS[f.house] === foe.house, bad = BEATS[foe.house] === f.house;
    moves.push(h("button", { onclick: () => send(`switch ${i + 1}`, `Switch to ${f.name}`) },
      h("b", {}, `⇄ ${f.name}`), h("span", {}, `${f.cheer}/${f.max} Cheer${good ? " · good matchup" : bad ? " · bad matchup" : ""}`)));
  });
  moves.push(h("button", { class: "forfeit", onclick: () => send("forfeit", "Forfeit") }, h("span", {}, "Forfeit")));
  box.replaceChildren(...moves);
  box.classList.add("live");
  if (BEATS[foe.house] === me.house) feed(`Heads up: ${foe.house} beats ${me.house}. A switch might help.`);
}

async function showResult(ev, lastMsg) {
  const won = /win|Champion/i.test(ev.result.title) && !/wins\. Rematch|forfeit/i.test(ev.result.title);
  const rewards = (lastMsg.match(/Rewards: (.+?)\./) || [])[1] || "";
  $("#sd-moves").replaceChildren();
  const box = $("#sd-result"); box.hidden = false;
  box.replaceChildren(
    h("h2", { style: `color:${won ? "var(--gold)" : "var(--white)"}` }, ev.result.title),
    h("p", { class: "lead", style: "margin:0 auto" }, ev.result.description),
    h("div", { class: "rewards" }, rewards.split(", ").filter(Boolean).map(r => h("span", { class: "badge" }, r))),
    h("img", { src: ev.url, alt: "Showdown replay" }),
    h("div", { class: "actions" },
      h("button", { class: "primary", onclick: () => { box.hidden = true; $("#sd-arena").hidden = true; $("#sd-setup").hidden = false; renderShowdownSetup(); } }, "Play again"),
      h("a", { class: "ghost", href: ev.url, download: "showdown.gif", style: "text-decoration:none;padding:9px 16px;border:1px solid var(--line);font-family:var(--label);text-transform:uppercase" }, "Download replay")));
  if (won) burst(innerWidth / 2, innerHeight / 3, 60);
  box.scrollIntoView({ behavior: "smooth", block: "start" });
  await loadBinder();
  BOSSES = (await getJSON("api/cards/bosses")).bosses;
}

// ---------------------------------------------------------------- make your own card
const QUIZ_PICK = {};
function renderQuiz() {
  const wf = INFO.workflows.find(w => w.id === "holiday_legends");
  $("#quiz-qs").replaceChildren(...RULES.quiz.map(q => h("div", { class: "q" }, h("p", {}, q.question),
    h("div", { class: "opts" }, [...Object.keys(q.options), "surprise me"].map(o => h("button", { type: "button", "aria-pressed": (QUIZ_PICK[q.key] || "surprise me") === o,
      onclick: () => { QUIZ_PICK[q.key] = o; renderQuiz(); } }, o))))));
  const styles = wf.fields.find(f => f.name === "art_style").options;
  if (!$("#quiz-style").options.length) $("#quiz-style").replaceChildren(...styles.map(s => h("option", { value: s }, s)));
  const picked = RULES.quiz.slice(0, 3).map(q => q.options[QUIZ_PICK[q.key]]).filter(Boolean);
  const votes = {}; picked.forEach(x => (votes[x] = (votes[x] || 0) + 1));
  const lead = Object.entries(votes).sort((a, b) => b[1] - a[1])[0];
  const ab = RULES.quiz[3].options[QUIZ_PICK.q_move];
  $("#create-out").replaceChildren(h("div", { class: "preview" }, h("h3", {}, "Your card so far"),
    h("p", {}, lead ? `${HGLYPH[lead[0]]} Leaning ${lead[0]} House: ${BINDER.houses[lead[0]].style}` : "House: answer the first three questions"),
    h("p", {}, ab ? `★ ${RULES.abilities[ab].name}: ${RULES.abilities[ab].text}` : "Ability: pick a signature move"),
    h("p", { class: "note" }, `Rarity is rolled: ${Object.entries(RULES.custom_rarity).map(([r, w]) => `${r} ${w}%`).join(", ")}. Lucky god roll: 1 in ${Math.round(1 / RULES.lucky_chance)} (+10 Rating, Prism).`)));
}
$("#quiz").addEventListener("submit", async e => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const form = { display_name: fd.get("display_name") || "", department: fd.get("department") || "", art_style: fd.get("art_style") };
  RULES.quiz.forEach(q => (form[q.key] = QUIZ_PICK[q.key] && QUIZ_PICK[q.key] !== "surprise me" ? QUIZ_PICK[q.key] : "surprise"));
  const file = fd.get("photo_star"); const photo = file && file.size ? file : null;
  const btn = e.target.querySelector("button[type=submit]"); btn.disabled = true;
  let run;
  try { run = await startRun("holiday_legends", form, photo); } catch (err) { toast(err.message); btn.disabled = false; return; }
  const out = $("#create-out");
  out.replaceChildren(h("div", { class: "preview" }, h("h3", {}, "Printing your card"), h("p", { class: "working" }, "Scoring the quiz")));
  const panel = runPanel($("#create-run"), "holiday_legends");
  stream(run, async ev => {
    panel(ev);
    if (ev.kind === "message" && /Quiz scored/.test(ev.text)) out.querySelector(".preview").append(h("p", {}, ev.text));
    if (ev.kind === "error") { out.append(h("p", { class: "note" }, ev.text)); btn.disabled = false; }
    if (ev.kind === "result") {
      await loadBinder();
      const card = BINDER.cards.find(c => c.source === "custom card");
      btn.disabled = false;
      if (!card) return;
      const stage = h("div", { class: "opening-stage" });
      const title = h("p", { class: "hype" }, "Tap to reveal");
      out.replaceChildren(title, stage);
      await revealStack(stage, [{ ...card, isNew: true }], title, h("span", {}));
      stage.replaceChildren(tiltable(`api/cards/card/${card.card_id}/png`, card.variant));
      title.textContent = `${card.lucky ? "LUCKY! " : ""}${card.rarity} · Rating ${card.rating} · ${card.house} House`;
      out.append(h("div", { class: "actions" }, h("button", { class: "primary", onclick: () => openCard(card.card_id) }, "Open in binder"),
        h("button", { class: "ghost", onclick: () => { SD.team = [card.card_id]; showTab("showdown"); } }, "Battle with it")));
    }
  });
});

// ---------------------------------------------------------------- trade
function setupTrade() {
  const drop = $("#drop"), input = $("#import-file");
  const send = async file => {
    const body = new FormData(); body.append("file", file);
    const box = $("#import-result");
    try {
      const r = await getJSON("api/cards/import", { method: "POST", body });
      const c = r.card;
      await loadBinder();
      box.replaceChildren(h("img", { src: `api/cards/card/${c.card_id}/png`, alt: c.name }),
        h("div", {}, h("h2", { class: "section" }, r.already_had ? "Already in your binder" : `${c.name} joins your binder!`),
          h("p", {}, `${c.rarity} ${c.variant_label} · ${c.grade_name} · from ${(c.owners || []).slice(0, -1).join(", ") || "a coworker"}`),
          r.friendship_ticket ? h("p", { class: "badge" }, "🎟 +1 friendship ticket (first trade today)") : null));
      burst(...centre(box), 30);
    } catch (e) { box.replaceChildren(h("p", { class: "err" }, e.message)); }
  };
  input.addEventListener("change", () => input.files[0] && send(input.files[0]));
  ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => e.dataTransfer.files[0] && send(e.dataTransfer.files[0]));
}

// ---------------------------------------------------------------- how to play
function renderRules() {
  const r = RULES, houses = BINDER.houses;
  const hit = r.pack_slots.at(-1), tot = Object.values(hit).reduce((a, x) => a + x, 0);
  const cyc = ["Ember", "Frost", "Evergreen", "Tinsel", "Ember"];
  const qa = (q, ...a) => h("details", { class: "panel faq" }, h("summary", {}, q), ...a);
  const flow = id => INFO.workflows.find(w => w.id === id);
  queueMicrotask(() => $$(".faq").slice(0, 3).forEach(d => (d.open = true)));
  $("#rules").replaceChildren(
    qa("How do I get packs?", h("ul", {},
      h("li", {}, `You start with ${r.welcome_tickets} tickets. A pack costs 1 ticket.`),
      h("li", {}, "Claim 1 free ticket every day on the Open packs tab."),
      h("li", {}, `Win a friendly Showdown: +1 ticket (up to ${r.win_tickets_per_day} a day).`),
      h("li", {}, "The Gauntlet: +1 ticket for every boss you beat."),
      h("li", {}, "Trade-ins: your first card from a coworker each day earns a friendship ticket."),
      h("li", {}, "Finish a House (all 6 of its creatures): +2 tickets."),
      h("li", {}, `Melt duplicates into snowflakes: ${r.snow_per_ticket} ❄ buys a ticket.`))),
    qa("What's in a pack?", h("p", {}, `Five cards from the 25-card set, revealed one at a time, best last. The last card is Rare or better: ${Object.entries(hit).map(([k, w]) => `${k} ${(100 * w / tot).toFixed(1)}%`).join(", ")}. Secret rares are the four bosses.`),
      h("p", {}, `Pity timer: if ${r.pity_packs} packs in a row miss, the next one has a Legendary or better. Every card also rolls a finish (Holo ${r.variant_odds.holo}%, Gold Foil ${r.variant_odds.gold}%, Prism ${r.variant_odds.prism}%) and Legendary or better cards have a ${Math.round(100 * r.alt_art_chance)}% chance of a one-of-a-kind Alt Art, painted just for you.`)),
    qa("What do the numbers on a card mean?", h("p", {}, "One big number, the Rating, sums a card up like a sports game's overall. Rarity sets its range and each level adds +2:"),
      h("table", { class: "rar" }, Object.entries(r.rating_range).map(([k, [lo, hi]]) => h("tr", {}, h("td", { style: `color:${RCOL[k]}` }, k), h("td", {}, `${lo} to ${hi}`)))),
      h("p", {}, "Three stats come from the Rating and the card's House, so they always make sense:"),
      h("ul", {}, h("li", {}, h("b", {}, "Cheer"), " is its hit points: how many snowballs it can take."),
        h("li", {}, h("b", {}, "Throw"), " is the damage of one snowball."), h("li", {}, h("b", {}, "Dash"), " decides who throws first."))),
    qa("What do Houses do?", h("p", {}, "Each House has a shape and beats one other House: its snowballs do ×1.5 damage (super effective)."),
      h("div", { class: "cycle" }, cyc.flatMap((x, i) => [h("b", { style: `--hc:${houses[x].colour}` }, `${houses[x].glyph} ${x}`), i < cyc.length - 1 ? h("span", {}, ` ${houses[x].verb} `) : null])),
      h("ul", {}, Object.entries(houses).map(([k, v]) => h("li", {}, h("b", {}, `${v.glyph} ${k}: `), v.style)))),
    qa("Do cards have abilities?", h("p", {}, "Yes, one each, usable once per fight (twice with the Double Up gift)."),
      h("table", { class: "rar" }, Object.values(r.abilities).map(a => h("tr", {}, h("td", {}, h("b", {}, a.name)), h("td", {}, a.text))))),
    qa("How do battles work?", h("ol", {},
      h("li", {}, "Both sides bring three cards. Each turn you pick one move: Throw, use your Ability, or Switch to a bench card. The rival's AI coach picks at the same time."),
      h("li", {}, "Switches happen first, then the card with more Dash throws first (Pounce and Gift Wrap always go first)."),
      h("li", {}, `Damage is the card's Throw, ×${r.super_effective} if its House beats the target's, and ${Math.round(100 * r.crit.chance)}% of throws are critical (×${r.crit.mult}).`),
      h("li", {}, "A card at 0 Cheer is snowed under and the next one steps up. Snow all three rival cards to win."),
      h("li", {}, `Every card that played gets XP (+${r.xp.win} for a win, +${r.xp.loss} for a loss) and you earn snowflakes.`))),
    qa("What's the Gauntlet?", h("p", {}, "Four boss fights in a row: The Yeti, Befana, Jack Frost and Krampus, each leading two creatures from their House. After each win, pick one of three gifts (heal the team, revive, +Throw, +Dash, lucky crits or double abilities) and your team gets half its missing Cheer back. Each boss you beat pays a ticket, and the first time you beat one you win its Secret rare card.")),
    qa("Can cards level up?", h("p", {}, `Yes, from 1 to 5, with XP from battles and merged duplicates (levels at ${r.level_xp.join(", ")} XP). Each level adds +2 Rating, which raises all three stats.`)),
    qa("What happens with duplicates?", h("ul", {},
      h("li", {}, h("b", {}, "Merge: "), `feed a copy into another: +${r.xp.merge} XP, and the better finish and better condition survive.`),
      h("li", {}, h("b", {}, "Melt: "), `turn it into snowflakes (${Object.entries(r.melt).map(([k, v]) => `${k} ${v}`).join(", ")}; shiny finishes melt for more).`),
      h("li", {}, h("b", {}, "Trade: "), "send it to a coworker who needs it for their set."))),
    qa("What's condition, and why do some cards look worn?", h("p", {}, "Every card rolls a condition grade when the pack opens, like a graded collectible. You can see it: worn corners, scratches, creases, a coffee ring, a torn edge, water damage."),
      h("table", { class: "rar" }, Object.entries(r.grades).reverse().map(([g, n]) => h("tr", {}, h("td", {}, h("b", {}, g)), h("td", {}, n), h("td", {}, `${r.grade_odds[g]}%`)))),
      h("p", {}, "Condition and finish never change battle power. They raise your binder score, and you can polish a card up a grade with snowflakes (up to 9: a Gem Mint 10 only comes out of a pack).")),
    qa("What's my binder score?", h("p", {}, `Your best copy of each card scores rarity points (${Object.entries(r.rarity_points).map(([k, v]) => `${k} ${v}`).join(", ")}), ×finish (${Object.values(r.variants).map(v => `${v.label} ×${v.score_mult}`).join(", ")}), ×condition, plus 5 per level. Each finished House adds ${r.house_bonus} and the full set ${r.set_bonus}.`),
      h("p", {}, `Ranks: ${r.ranks.map(([n, name]) => `${name} (${n.toLocaleString()})`).join(", ")}. Share your binder poster from the Binder tab.`)),
    qa("Can I make my own card?", h("p", {}, `Yes: answer the five-question quiz on Make your card. Your answers pick the House and Ability; Rarity and Rating are rolled (${Object.entries(r.custom_rarity).map(([k, v]) => `${k} ${v}%`).join(", ")}), with a 1 in ${Math.round(1 / r.lucky_chance)} lucky god roll for +10 Rating and a Prism finish. Add a photo of yourself, a pet or a toy and they become the star. It costs one image, about 3 cents.`)),
    qa("How do I trade?", h("p", {}, "Open a card and press Trade away: it downloads as a PNG (the card data rides inside the image) and leaves your binder. Your coworker drops it on the Trade tab. Edited files are caught by the mint seal.")),
    ...["card_pack", "snowball_showdown", "holiday_legends"].map(id => qa(`Behind the AI: ${flow(id).title}`,
      h("p", {}, flow(id).blurb), h("div", { class: "chips", style: "display:flex;gap:6px;flex-wrap:wrap" }, flow(id).patterns.map(p => h("span", { class: "chip" }, p))),
      h("ol", {}, flow(id).steps.map(s => h("li", {}, s))),
      h("p", { class: "note" }, "Traces: on the workshop's ", h("a", { href: "./#runs" }, "Runs & traces"), ` page, open a ${id} run and press "open it in the ADK dev UI", then use its Events and Traces tabs.`))),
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
  [INFO, RULES] = await Promise.all([getJSON("api/info"), getJSON("api/cards/rules")]);
  BOSSES = (await getJSON("api/cards/bosses")).bosses;
  await loadBinder();
  setupTrade(); renderRules(); renderQuiz();
  showTab(location.hash.slice(1) || "packs");
})();
