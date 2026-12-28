"use strict";
const $ = id => document.getElementById(id);
const all = (q, root = document) => [...root.querySelectorAll(q)];
const PAGES = ["talk", "api", "docs", "pc", "class"];
let me = null, admin = null;

// n8n ties a sign-in to this browser with an id in local storage. The same id is used here,
// so signing in on the dashboard also signs you in to n8n.
function browserId() {
  let id = localStorage.getItem("n8n-browserId");
  if (!id) {
    id = Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, "0")).join("")
      .replace(/^(.{8})(.{4}).(.{3}).(.{3})(.{12})$/, "$1-$2-4$3-a$4-$5");
    localStorage.setItem("n8n-browserId", id);
  }
  return id;
}

async function api(path, data) {
  let r;
  try {
    r = await fetch("/class/api/" + path, {
      method: data ? "POST" : "GET", headers: { "browser-id": browserId(), ...(data && { "content-type": "application/json" }) },
      body: data && JSON.stringify(data),
    });
  } catch { throw Error("No connection. Check your internet and try again."); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(Error(body.error?.message || `Something went wrong (${r.status}). Try again.`), { code: body.error?.code });
  return body;
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// ---------- Pages ----------

function route() {
  const hash = decodeURIComponent(location.hash.slice(1));
  $("loading").hidden = true;
  if (!me) {
    const code = hash.match(/^join=(.+)/)?.[1];
    let which = code || hash === "join" ? "join" : "login";
    if ((which === "join" || !hash) && request) which = request.state === "approved" ? "finish" : "wait";
    $("app").hidden = true; $("door").hidden = false;
    for (const id of ["join", "login", "wait", "finish"]) $(id).hidden = id !== which;
    if (code) { $("join").code.value = code; localStorage.setItem("class-code", code); }
    else if (!$("join").code.value) $("join").code.value = localStorage.getItem("class-code") || "";
    if (which === "join") showDoor();
    return;
  }
  $("door").hidden = true; $("app").hidden = false;
  let name = PAGES.find(p => hash === p || hash.startsWith(p + "-")) || "talk";
  if (name === "class" && !me.owner) name = "talk";
  for (const p of PAGES) $(p).hidden = p !== name;
  for (const a of all("nav a")) a.toggleAttribute("aria-current", a.hash === "#" + name);
  const part = hash.includes("-") && $(hash);
  if (part?.tagName === "DETAILS") part.open = true;
  if (part) part.scrollIntoView(); else scrollTo(0, 0);
  if (name !== "talk" && mode !== "idle") stopTalk();
  if (name === "class") loadAdmin();
  if (name === "pc") showPc();
  if (name === "talk") refresh();
}

function enter(data) {
  me = data;
  $("owner-link").hidden = !me.owner;
  $("owner-link").textContent = me.requests ? `Class (${me.requests})` : "Class";
  const w = me.workflow, hook = p => p ? `${me.url}/webhook/${p}` : "";
  fillCopies({ key: me.key, inside: "http://ai/v1", outside: me.url + "/v1", input: hook(w?.input), output: hook(w?.output) });
  $("limits").textContent = `${me.limits.minute} requests per minute, ${me.limits.day} per day`;
  for (const a of all("a.edit")) { a.hidden = !w; if (w) a.href = "/workflow/" + encodeURIComponent(w.id); }
  if (w) $("open-n8n").href = "/workflow/" + encodeURIComponent(w.id);
  $("workflow-name").textContent = w ? `"${w.name}"` : "";
  showNotice(w); showAi(me.ai); showExamples();
  $("sleep-info").replaceChildren(el("h3", { textContent: "Sleep mode" }), w?.sleep ? el("p", { textContent: "Your workflow has one. Tick Hands-free to use it." })
    : el("p", {}, "Not in your workflow yet. ", el("a", { href: "#docs-sleep", textContent: "Add it yourself" }), "."));
}

// n8n locks a workflow that is open in two tabs, so this goes back to the tab that is already open.
for (const a of [$("open-n8n"), ...all("a.edit")]) a.onclick = e => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  const tab = open("", "n8n");
  if (!tab) return;   // blocked: the normal link still works
  e.preventDefault();
  let there = "";
  try { there = tab.location.pathname; } catch {}
  if (!there.startsWith(a.pathname)) tab.location.href = a.href;
  tab.focus();
};

function showNotice(w) {
  const box = $("notice");
  box.replaceChildren();
  if (!w) box.append("Your workflow is gone from n8n. ", el("button", { type: "button", className: "plain", textContent: "Get a new one", onclick: freshWorkflow }));
  else if (!w.published) box.append("Your workflow is not published, so nothing can reach it. Open n8n and click Publish.");
  else if (!w.input) box.append("Your workflow has no input webhook. Add a Webhook node in n8n, then click Publish.");
  else if (w.unpublished_changes) box.append("You changed your workflow but did not publish it. Talk still uses the old version. Click Publish in n8n.");
  box.hidden = !box.childNodes.length;
}

function showAi(ai) {
  const text = { on: "AI is on", paused: "AI is paused", off: "AI is off" }[ai.state] || "AI is off";
  $("ai").textContent = ai.state === "on" && ai.waiting ? `${text}, ${ai.waiting} waiting` : text;
  $("ai").className = ai.state === "on" ? "" : "bad";
}

// Reads the workflow again, because the student may have changed it in the n8n tab.
async function refresh() {
  try { enter(await api("me")); } catch (e) { if (e.code === "signed_out") { me = null; route(); } }
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden && mode === "listening") stopTalk("It stopped listening because you left this page.");
  if (!document.hidden) me ? refresh() : checkRequest();
});
setInterval(async () => {
  if (!me && chosen) return checkRequest();   // also while they look at another tab
  if (document.hidden) return;
  if (!me) return checkRequest();
  try { showAi(await api("ai")); if (me.owner && !$("class").hidden) loadAdmin(undefined, "admin", true); } catch {}
}, 6000);

// ---------- Asking to join ----------

let request = null, door = { open: true, approve: true };
// The new password waits in this open page until the owner says yes. It is not saved or sent before that.
let chosen = "", entering = false;
const weak = p => p.length < 8 || !/\d/.test(p) || !/[A-Z]/.test(p) ? "The password needs 8 characters or more, with a number and a capital letter." : "";
const savedRequest = () => localStorage.getItem("class-request");
async function showDoor() {
  try { door = await api("door"); } catch {}
  $("join-title").textContent = door.approve ? "Ask to join" : "Create your account";
  $("join-button").textContent = door.approve ? "Send request" : "Create account";
  $("join-ask").hidden = !door.approve;
  if (!door.open) $("join").querySelector(".error").textContent = "Sign-up is closed at the moment. Ask the owner to open it.";
}
async function checkRequest() {
  if (!savedRequest() || me || entering) return;
  const old = request?.state;
  try { request = await api("ask/state", { token: savedRequest() }); }
  catch (e) { if (e.code !== "gone") return; request = null; localStorage.removeItem("class-request"); }
  if (request?.state === "joined") {   // finished in another tab, so this browser may be signed in already
    request = null; chosen = ""; localStorage.removeItem("class-request");
    try { enter(await api("me")); history.replaceState(null, "", "#talk"); } catch { location.hash = "login"; }
    return route();
  }
  if (request) {
    const no = request.state === "refused";
    $("wait-title").textContent = no ? "Your request was not accepted" : "Your request is sent";
    $("wait-text").textContent = no ? "The owner decides who gets in. Talk to them if you think this is a mistake."
      : chosen ? `The owner sees it now, ${request.first}. Keep this page open: as soon as you are let in, your account is made and you are signed in here and in n8n.`
        : `The owner sees it now, ${request.first}. Come back with this browser: as soon as you are let in, you choose a password here.`;
    $("finish-text").textContent = `Welcome, ${request.first}. Choose a password for ${request.email}. It works for this page and for n8n.`;
  }
  if (request?.state === "approved" && chosen) return finishAlone();
  if (old !== request?.state) route();
}
// The owner said yes and the password is still here: make the account and sign in without another click.
async function finishAlone() {
  entering = true;
  $("wait-title").textContent = "You're in"; $("wait-text").textContent = "Setting up your n8n. This takes a few seconds."; $("ask-again").hidden = true;
  try {
    enter(await api("ask/finish", { token: savedRequest(), password: chosen }));
    request = null; localStorage.removeItem("class-request"); history.replaceState(null, "", "#talk");
  } catch (e) { $("finish").querySelector(".error").textContent = e.message; }
  finally { chosen = ""; entering = false; $("ask-again").hidden = false; route(); }
}
$("ask-again").onclick = () => { request = null; chosen = ""; localStorage.removeItem("class-request"); location.hash = "join"; route(); };

async function freshWorkflow() {
  try { enter(await api("workflow", {})); location.hash = "talk"; note("A fresh copy is in your n8n."); } catch (e) { location.hash = "talk"; note(e.message, true); }
}
$("again").onclick = () => { if (confirm("Create a new copy of the starter workflow? It gets new webhook addresses, and your old workflow stays in n8n.")) freshWorkflow(); };

for (const id of ["join", "login", "finish"]) $(id).onsubmit = async e => {
  e.preventDefault();
  const form = e.target, button = form.querySelector("button"), error = form.querySelector(".error"), label = button.textContent;
  const data = Object.fromEntries(new FormData(form)), asking = id === "join" && door.approve;
  error.textContent = ""; button.disabled = true; button.textContent = asking ? "Sending" : id === "login" ? "Signing in" : "Setting up your n8n";
  try {
    if (asking) {
      const { password, ...asked } = data;
      if (weak(password)) throw Error(weak(password));
      localStorage.setItem("class-request", (await api("ask", asked)).token);
      chosen = password; form.reset(); await checkRequest(); return;
    }
    enter(await api(id === "finish" ? "ask/finish" : id, id === "finish" ? { ...data, token: savedRequest() } : data));
    request = null; localStorage.removeItem("class-request");
    form.reset(); history.replaceState(null, "", "#talk"); route();
  } catch (x) { error.textContent = x.message; } finally { button.disabled = false; button.textContent = label; }
};
$("logout").onclick = async () => { try { await api("logout", {}); } catch {} newTalk(); me = null; location.hash = "login"; route(); };

// ---------- Copy boxes ----------

async function copy(text, button) {
  const label = button.dataset.label ||= button.textContent;
  try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; } catch { button.textContent = "Select and copy"; }
  setTimeout(() => button.textContent = label, 1500);
}
function fillCopies(values) {
  for (const box of all("[data-copy]")) {
    const value = values[box.dataset.copy];
    if (value === undefined) continue;
    const secret = "secret" in box.dataset, code = el("code");
    if (box.dataset.value === value) continue;
    box.dataset.value = value;
    if (!value) { box.replaceChildren(el("code", { textContent: "Not found in your workflow" })); continue; }
    const draw = open => code.textContent = open ? value : value.slice(0, 9) + "\u2022".repeat(12);
    draw(!secret);
    const show = el("button", { type: "button", textContent: "Show", onclick: () => { const open = show.textContent === "Show"; draw(open); show.textContent = open ? "Hide" : "Show"; } });
    const button = el("button", { type: "button", textContent: "Copy" });
    button.onclick = () => copy(value, button);
    box.replaceChildren(code, ...(secret ? [show] : []), button);
  }
}

const fileName = blob => "voice." + (blob.type.split("/")[1]?.split(";")[0] || "wav");

// One recording, for the API page. Resolves with a sound file.
async function recordOnce() {
  await voice.open();
  try {
    return await new Promise((done, fail) => voice.listen({ done, nothing: () => fail(Error("I heard nothing. Check your microphone and try again.")) }, { wait: 9000 }));
  } finally { voice.close(); }
}

// ---------- Talk ----------

const player = new Audio();
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), x => x.toString(16).padStart(2, "0")).join("");
let conversation = newId(), turn = 0;

function note(text, bad = false) { $("say").textContent = text; $("say").className = bad ? "bad" : ""; }
function line(who, text) { const li = el("li", {}, el("b", { textContent: who }), text); $("log").append(li); li.scrollIntoView({ block: "nearest" }); return li; }
// idle, listening, thinking or speaking. The button always does the next useful thing.
let mode = "idle", asleep = false;
const hands = () => $("hands").checked;
function setMode(next, text = "") {
  mode = next;
  const b = $("mic"), free = hands();
  b.textContent = { idle: free ? "Start listening" : "Speak", listening: free ? "Stop listening" : "Done talking", thinking: "Cancel", speaking: free ? "Skip answer" : "Stop" }[next];
  b.className = next === "listening" && !asleep ? "main rec" : "main";
  $("send").disabled = next === "thinking";
  note(text || { idle: "", listening: asleep ? "Asleep. Say your wake words." : free ? "Listening. Just talk." : "Listening. Stop talking and it answers.", thinking: "Thinking", speaking: free && voice.isOpen ? "Speaking. Talk to interrupt." : "Speaking" }[next]);
}
const showLevel = v => $("level").style.transform = `scaleX(${Math.min(1, v * 8).toFixed(3)})`;
const PAUSE = 600;   // hands-free answers after this much silence. If you had only paused, both parts are joined.
const PARTS = 3;     // so often per question. After that it answers, also when people around you keep talking.
function stopTalk(text = "", bad = false) { turn++; player.pause(); voice.close(); showLevel(0); setMode("idle"); if (text) note(text, bad); }

function listen(keep = false, text = "", join = 0) {
  if (document.hidden) return stopTalk("It stopped listening because you left this page.");
  setMode("listening", text);
  const free = hands(), canSleep = me.workflow?.sleep;
  voice.listen({
    level: showLevel,
    silent: () => note("I have not heard anything yet. If you are talking, check that the right microphone is on.", true),
    started: () => { if (!asleep) note(free ? "Listening. Just talk." : "Listening. Stop talking and it answers."); },
    done: wav => { if (!free) voice.close(); ask({ audio: wav }, join); },
    nothing: () => {
      if (!free) return stopTalk("I heard nothing. Check your microphone and try again.", true);
      if (canSleep) asleep = true;
      listen();
    },
  }, { keep, join: !!join, silence: free ? PAUSE : undefined, wait: !free ? 9000 : canSleep && !asleep ? 60000 : Infinity });
}
// After an answer: hands-free listens again, otherwise it is done.
function next(text = "", bad = false) {
  if (hands() && voice.isOpen) { listen(false, bad ? "" : text); if (bad) note(text, true); } else { voice.close(); setMode("idle"); if (text) note(text, bad); }
}
function interrupt() { turn++; player.pause(); listen(true); }
// You went on talking while it was thinking, so you had only paused. It drops that answer and takes both parts as one question.
function goOn(shown, join) { turn++; shown.forEach(li => li.remove()); listen(true, "", join); }
function step(text, code, bad) { const li = el("li", { className: bad ? "bad" : "" }, text); if (code) li.append(el("code", { textContent: code })); $("trace").append(li); }
const size = blob => `${Math.max(1, Math.round(blob.size / 1024))} KB`;

async function webhook(name, path, fields, quiet = false) {
  const body = new FormData();
  for (const [k, v] of Object.entries(fields)) v instanceof Blob ? body.append(k, v, fileName(v)) : body.append(k, v);
  if (!quiet) step(`Sent to the ${name} webhook`, Object.entries(fields).map(([k, v]) => `${k}: ${v instanceof Blob ? `recording, ${size(v)}` : v}`).join("\n"));
  const began = performance.now();
  const send = () => fetch("/webhook/" + path.split("/").map(encodeURIComponent).join("/"), { method: "POST", body, credentials: "omit" })
    .catch(() => { throw Error("n8n can't be reached. Check your connection."); });
  let r = await send();
  if (r.status === 404) { await new Promise(done => setTimeout(done, 2500)); r = await send(); }   // just published: n8n needs a moment
  const kind = r.headers.get("content-type") || "";
  // n8n answers an unknown path from a browser with a plain HTML error page
  if (r.status === 404 || (r.status === 500 && kind.startsWith("text/html"))) throw Error(`No ${name} webhook found. Click Publish in n8n and try again.`);
  if (r.status >= 502) throw Error("n8n is not answering. Try again in a minute.");
  if (!r.ok) {
    const ai = await api("ai").catch(() => ({ state: "on" }));
    if (ai.state !== "on") { showAi(ai); throw Error("The AI is off for everybody at the moment, so this is not your workflow. Ask the owner."); }
  }
  if (!r.ok) throw Error(`The workflow stopped after the ${name} webhook. In n8n, open Executions and look for the red node.`);
  return { r, kind, took: () => `${((performance.now() - began) / 1000).toFixed(1)} seconds` };
}

// Cuts an answer into pieces: the first one already plays while the next one is still being made.
// It cuts after a full sentence, or at a comma if the sentence is long. Later pieces are longer, so there are few.
function pieces(text) {
  const out = [], can = s => /[\p{L}\p{N}]/u.test(s);
  let rest = text.replace(/(https?:\/\/|www\.)\S+/g, " ").trim();
  while (rest) {
    const min = [25, 60][out.length] ?? 120;
    const cut = (ends, from) => { for (const m of rest.matchAll(ends)) { const end = m.index + m[0].length; if (end >= from && rest.length - end >= 15) return end; } return 0; };
    const sentence = cut(/[.!?\u2026]["')\]]*\s+|\n+/g, min), comma = cut(/[,;:]\s+/g, min);
    const end = comma && (sentence || rest.length) > min + 60 && (!sentence || comma < sentence) ? comma : sentence || rest.length;
    out.push(rest.slice(0, end).trim()); rest = rest.slice(end).trim();
  }
  return out.filter(can);
}
const isArabic = text => (text.match(/[\u0600-\u06ff]/g) || []).length > text.length * .3;
const LONG = 200, SHORTER = "Always answer in one or two short sentences, 25 words at most, with no lists.";
let advised = false;
// Shown under the answer, once per conversation
function advise(li, text, rule = SHORTER) {
  if (advised) return;
  advised = true;
  if (!rule) { li.append(el("p", { className: "tip" }, text)); return li.scrollIntoView({ block: "nearest" }); }
  const button = el("button", { type: "button", textContent: "Copy" });
  button.onclick = () => copy(rule, button);
  li.append(el("p", { className: "tip" }, `${text} In n8n, open Brain, add this line at the end and click Publish:`), el("div", { className: "copy" }, el("code", { textContent: rule }), button));
  li.scrollIntoView({ block: "nearest" });
}
// Makes something when it is first needed, and only once
function later(make) { let made; return () => made ||= make().catch(e => { made = null; throw e; }); }
async function sound(path, text, quiet) {
  const { r, kind, took } = await webhook("output", path, { text }, quiet), audio = await r.blob();
  if (!kind.startsWith("audio")) throw Error("The output webhook sent no sound back. Its last node must return the sound file.");
  return { src: URL.createObjectURL(audio), info: `${kind}, ${size(audio)}`, took: took() };
}

async function ask(fields, joined = 0) {
  const mine = ++turn, w = me.workflow, asked = performance.now(), shown = [];
  player.pause(); voice.rest(); setMode("thinking"); $("trace").replaceChildren();
  if (fields.audio && joined < PARTS && hands() && voice.isOpen) voice.guard({ level: showLevel, interrupted: () => goOn(shown, joined + 1) }, 1);
  if (joined) step("You went on talking, so both parts are one question");
  try {
    if (!w?.input) throw Error("Your workflow has no input webhook.");
    const first = await webhook("input", w.input, { sessionId: conversation, asleep: asleep ? "yes" : "no", ...fields });
    const raw = await first.r.text();
    if (mine !== turn) return;
    let data = {};
    try { data = JSON.parse(raw); } catch {}
    if (Array.isArray(data)) data = data[0] || {};
    step(`Came back after ${first.took()}`, raw.slice(0, 1500) || "(nothing)");
    const reply = data.reply ?? data.output ?? data.text, was = asleep;
    asleep = data.asleep === true || /^(true|yes)$/i.test(String(data.asleep ?? ""));
    if (asleep && !reply) return next(was ? "Asleep. It heard you and stayed quiet." : "Asleep. Say your wake words.");
    if (fields.audio && data.heard === "" && hands()) return next();   // only noise
    if (!fields.text) shown.push(line("You", data.heard || (data.heard === "" ? "(nothing understood)" : "(your voice)")));
    if (!reply) throw Error("The input webhook sent no answer back. Its last node must return a reply.");
    const text = String(reply), li = line("Assistant", text), texts = pieces(text).filter(t => !isArabic(t));
    shown.push(li);
    const empty = text.match(/\[[A-Z\u00c0-\u00dc][^\]\n]{2,50}\](?!\()/);   // from a template, such as [Hotel Name]
    if (empty) advise(li, `Your instructions still have empty places, such as ${empty[0]}. In n8n, open Brain, write your own details there and click Publish.`, "");
    if (isArabic(text)) advise(li, "The voice can't read Arabic, so this is not read aloud.", `Always answer in English. ${SHORTER}`);
    else if (text.length > LONG) advise(li, `This answer is long (${text.length} letters), so you wait longer.`);
    if (!$("aloud").checked) return next();
    if (isArabic(text)) return next("The voice can't read Arabic.", true);
    if (!texts.length) return next("There is nothing to read aloud in this answer.");
    if (!w.output) return next("Add an output webhook in n8n to hear the answer.");
    note("Preparing the voice");
    const mark = $("trace").firstChild;
    const parts = texts.map((t, i) => later(async () => {
      const s = await sound(w.output, t, i > 0);
      if (mark.isConnected) step(`${texts.length > 1 ? `Part ${i + 1} of ${texts.length} came` : "Came"} back after ${s.took}`, s.info);
      return s.src;
    }));
    await parts[0]();
    if (mine !== turn) return;
    li.append(el("br"), el("button", { type: "button", textContent: "Play", onclick: () => play(parts) }));
    await play(parts, () => step(`You heard the first words after ${((performance.now() - asked) / 1000).toFixed(1)} seconds`));
  } catch (e) { if (mine === turn) { step(e.message, "", true); next(e.message, true); } }
}
// Plays the pieces of one answer after each other. While one plays, the next one is made. After an interruption nothing more is made.
async function play(parts, started) {
  const mine = ++turn;
  setMode("speaking");
  if (hands() && voice.isOpen) voice.guard({ interrupted: interrupt });
  try {
    for (const [i, part] of parts.entries()) {
      const src = await part();
      if (mine !== turn) return;
      parts[i + 1]?.().catch(() => {});   // reported when it gets there
      const over = new Promise(done => player.onended = player.onerror = done);
      player.src = src;
      await player.play();
      if (mine === turn) started?.();
      started = null;
      await over;
      if (mine !== turn) return;
    }
    next();
  } catch (e) {
    if (mine !== turn || e.name === "AbortError") return;
    if (e.name === "NotAllowedError") next("Press Play to hear the answer."); else { step(e.message, "", true); next(e.message, true); }
  }
}
$("ask").onsubmit = e => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text || mode === "thinking") return;
  $("text").value = ""; line("You", text); ask({ text });
};
$("mic").onclick = async () => {
  if (mode === "listening") return hands() ? stopTalk() : voice.finish();
  if (mode !== "idle") { turn++; player.pause(); return next(); }
  $("mic").disabled = true;
  try { await voice.open(); listen(); } catch (e) { stopTalk(e.message, true); } finally { $("mic").disabled = false; }
};
$("hands").onchange = () => { localStorage.setItem("class-hands", hands() ? "on" : "off"); asleep = false; stopTalk(); };
$("hands").checked = localStorage.getItem("class-hands") !== "off";
setMode("idle");
function newTalk() {
  asleep = advised = false; stopTalk(); conversation = newId();
  $("log").replaceChildren(); $("trace").replaceChildren(el("li", { className: "quiet", textContent: "Nothing sent yet." }));
}
$("fresh").onclick = newTalk;

// ---------- Voices ----------

const VOICES = {
  "Popular": { "warm-flame": "Warm Flame (the normal one)", "af_heart": "Heart, warm", "af_bella": "Bella, lively", "nicole-clear": "Nicole, clear", "am_michael": "Michael", "pro-authority": "Pro Authority, deep and serious", "audiobook": "Audiobook, calm storyteller" },
  "British": { "bf_emma": "Emma", "uk-elegance": "UK Elegance", "bm_george": "George" },
  "French": { "ff_siwis": "Siwis", "euro-delight": "Euro Delight, softer mix" },
  "Characters": { "nicole-soft": "Nicole, soft whisper", "whisper": "Whisper", "santa": "Santa", "movie-voice": "Movie trailer", "commentator": "Football commentator", "robot": "Robot", "chipmunk": "Chipmunk", "giant": "Giant", "italian": "Italian", "teacher": "Teacher, strict" },
  "Funny": { "hype-youtuber": "Hype YouTuber", "anime": "Anime girl", "stadium": "Stadium announcer", "old-radio": "Old radio", "demon": "Demon", "ghost": "Ghost", "alien": "Alien", "wobbly": "Wobbly, a bit seasick", "helium": "Helium balloon" },
};
const SAMPLES = {
  "": "Hello, how can I help you today?", "French": "Bonjour, comment puis-je vous aider aujourd'hui ?",
  "whisper": "Psst. It's me, the whisper. Don't tell the toaster.", "santa": "Ho ho ho! Santa is here, my dear.",
  "movie-voice": "In a world, where one voice changes everything.", "commentator": "And the crowd goes wild!",
  "robot": "Beep boop. Robot mode is on.", "chipmunk": "Hi hi hi! I had so much coffee!", "giant": "Who woke me up?",
  "italian": "Mamma mia, now we are talking!", "teacher": "Sit down, young students. Class has begun.",
  "hype-youtuber": "What is up everybody! Today we are giving away one hundred pizzas!", "anime": "Oh my gosh, you came back! Let's do our best today, okay?",
  "stadium": "Ladies and gentlemen, please welcome the champion of the world!", "old-radio": "Good evening. This is the news. A cat has been elected mayor.",
  "demon": "You forgot to click publish. Now you will pay the price.", "ghost": "Who left the light on? I was sleeping for two hundred years.",
  "alien": "Greetings, human. Take me to your strongest wifi.", "wobbly": "I am perfectly fine. The floor is moving, not me.",
  "helium": "Hello! I am a very serious business assistant.",
};
$("voice").append(...Object.entries(VOICES).map(([label, voices]) => {
  const group = el("optgroup", { label });
  group.append(...Object.entries(voices).map(([value, textContent]) => el("option", { value, textContent })));
  return group;
}));
$("voice-names").append(el("tr", {}, el("th", { textContent: "Group" }), el("th", { textContent: "Name to send" }), el("th", { textContent: "Sounds like" })),
  ...Object.entries(VOICES).flatMap(([group, voices]) => Object.entries(voices).map(([name, sounds]) => el("tr", {}, el("td", { textContent: group }), el("td", {}, el("code", { textContent: name })), el("td", { textContent: sounds })))));
function showVoice() {
  const name = $("voice").value, text = $("voice").form.querySelector("input"), french = !!VOICES.French[name];
  if (Object.values(SAMPLES).includes(text.value)) text.value = SAMPLES[name] || SAMPLES[french ? "French" : ""];
  $("voice-use").textContent = "To use this voice in n8n, open Mouth, set voice to this name and click Publish:";
  fillCopies({ voice: name });
}
$("voice").onchange = () => { showVoice(); $("voice").form.requestSubmit(); };
showVoice();

// ---------- API page ----------

const LANGS = ["n8n", "JavaScript", "Python", "curl"];
let lang = localStorage.getItem("class-lang") || "n8n";
if (!LANGS.includes(lang)) lang = "n8n";
function examples() {
  const url = me.url + "/v1", w = me.workflow || {}, hook = (path, instead) => `${me.url}/webhook/${path || instead}`;
  return {
    chat: {
      n8n: `Node:            OpenAI Chat Model, connected to an AI Agent\nCredential:      Class AI\nModel:           By ID, voice-assistant-chat\nResponses API:   off`,
      JavaScript: `const answer = await fetch("${url}/chat/completions", {\n  method: "POST",\n  headers: { "Authorization": "Bearer YOUR_KEY", "Content-Type": "application/json" },\n  body: JSON.stringify({\n    model: "voice-assistant-chat",\n    messages: [\n      { role: "system", content: "You work in a bakery. Answer in one sentence." },\n      { role: "user", content: "Do you have bread without gluten?" },\n    ],\n  }),\n});\nconst data = await answer.json();\nconsole.log(data.choices[0].message.content);`,
      Python: `from openai import OpenAI   # pip install openai\n\nclient = OpenAI(base_url="${url}", api_key="YOUR_KEY")\nanswer = client.chat.completions.create(\n    model="voice-assistant-chat",\n    messages=[\n        {"role": "system", "content": "You work in a bakery. Answer in one sentence."},\n        {"role": "user", "content": "Do you have bread without gluten?"},\n    ],\n)\nprint(answer.choices[0].message.content)`,
      curl: `curl ${url}/chat/completions \\\n  -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" \\\n  -d '{"model": "voice-assistant-chat", "messages": [{"role": "user", "content": "Hello"}]}'`,
    },
    picture: {
      n8n: `The AI Agent looks at a picture by itself, if the picture reaches it.\n\nIn Question:   turn on "Include Other Input Fields", then Publish\nThen send:     text and photo to your input webhook`,
      JavaScript: `const file = document.querySelector("input[type=file]").files[0];\nconst picture = await new Promise(done => {\n  const reader = new FileReader();\n  reader.onload = () => done(reader.result);   // "data:image/jpeg;base64,..."\n  reader.readAsDataURL(file);\n});\nconst answer = await fetch("${url}/chat/completions", {\n  method: "POST",\n  headers: { "Authorization": "Bearer YOUR_KEY", "Content-Type": "application/json" },\n  body: JSON.stringify({\n    model: "voice-assistant-chat",\n    messages: [{ role: "user", content: [\n      { type: "text", text: "What do you see in this picture?" },\n      { type: "image_url", image_url: { url: picture } },\n    ] }],\n  }),\n});\nconst data = await answer.json();\nconsole.log(data.choices[0].message.content);`,
      Python: `import base64\n\nwith open("photo.jpg", "rb") as f:\n    picture = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()\n\nanswer = client.chat.completions.create(\n    model="voice-assistant-chat",\n    messages=[{"role": "user", "content": [\n        {"type": "text", "text": "What do you see in this picture?"},\n        {"type": "image_url", "image_url": {"url": picture}},\n    ]}],\n)\nprint(answer.choices[0].message.content)`,
      curl: `echo '{"model": "voice-assistant-chat", "messages": [{"role": "user", "content": [\n  {"type": "text", "text": "What do you see in this picture?"},\n  {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,'$(base64 -w0 photo.jpg)'"}}]}]}' |\ncurl ${url}/chat/completions \\\n  -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" -d @-`,
    },
    tools: {
      n8n: `Click the plus sign under Brain at Tool and add one.\nn8n does the rest: it tells the AI which tools there are, runs the one\nthe AI asks for, and sends the result back.\n\nThe steps are in Documentation, "Keep orders or prices in a table".`,
      JavaScript: `const prices = { baguette: 1.2, croissant: 1.5 };\nconst tools = [{ type: "function", function: {\n  name: "get_price",\n  description: "Gives the price of a product in euros",\n  parameters: { type: "object", properties: { product: { type: "string" } }, required: ["product"] },\n} }];\nconst messages = [{ role: "user", content: "How much is a baguette?" }];\n\nasync function ask() {\n  const r = await fetch("${url}/chat/completions", {\n    method: "POST",\n    headers: { "Authorization": "Bearer YOUR_KEY", "Content-Type": "application/json" },\n    body: JSON.stringify({ model: "voice-assistant-chat", messages, tools }),\n  });\n  return (await r.json()).choices[0].message;\n}\n\nlet message = await ask();\nif (message.tool_calls) {                       // the AI wants to use a tool\n  messages.push(message);\n  for (const call of message.tool_calls) {\n    const { product } = JSON.parse(call.function.arguments);\n    messages.push({ role: "tool", tool_call_id: call.id, content: String(prices[product] ?? "unknown") });\n  }\n  message = await ask();                        // now it knows the price\n}\nconsole.log(message.content);`,
      Python: `import json\n\nprices = {"baguette": 1.2, "croissant": 1.5}\ntools = [{"type": "function", "function": {\n    "name": "get_price",\n    "description": "Gives the price of a product in euros",\n    "parameters": {"type": "object", "properties": {"product": {"type": "string"}}, "required": ["product"]},\n}}]\nmessages = [{"role": "user", "content": "How much is a baguette?"}]\n\ndef ask():\n    r = client.chat.completions.create(model="voice-assistant-chat", messages=messages, tools=tools)\n    return r.choices[0].message\n\nmessage = ask()\nif message.tool_calls:                          # the AI wants to use a tool\n    messages.append(message)\n    for call in message.tool_calls:\n        product = json.loads(call.function.arguments)["product"]\n        messages.append({"role": "tool", "tool_call_id": call.id, "content": str(prices.get(product, "unknown"))})\n    message = ask()                             # now it knows the price\nprint(message.content)`,
      curl: `# This shows the first step: the AI asks for a tool. Look at tool_calls in the answer.\ncurl ${url}/chat/completions \\\n  -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" \\\n  -d '{"model": "voice-assistant-chat",\n       "messages": [{"role": "user", "content": "How much is a baguette?"}],\n       "tools": [{"type": "function", "function": {"name": "get_price",\n         "description": "Gives the price of a product in euros",\n         "parameters": {"type": "object", "properties": {"product": {"type": "string"}}, "required": ["product"]}}}]}'`,
    },
    json: {
      n8n: `Node:            Basic LLM Chain, with an OpenAI Chat Model\nCredential:      Class AI\nModel options:   add Response Format, choose JSON\nPrompt:          say which fields you want, and use the word JSON:\n                 Give JSON with the fields customer, product and amount\n                 for: {{ $json.question }}`,
      JavaScript: `const answer = await fetch("${url}/chat/completions", {\n  method: "POST",\n  headers: { "Authorization": "Bearer YOUR_KEY", "Content-Type": "application/json" },\n  body: JSON.stringify({\n    model: "voice-assistant-chat",\n    messages: [{ role: "user", content: "Sara wants two baguettes tomorrow." }],\n    response_format: { type: "json_schema", json_schema: { name: "order", schema: {\n      type: "object",\n      properties: { customer: { type: "string" }, product: { type: "string" }, amount: { type: "integer" } },\n      required: ["customer", "product", "amount"],\n    } } },\n  }),\n});\nconst data = await answer.json();\nconst order = JSON.parse(data.choices[0].message.content);\nconsole.log(order.customer, order.amount);`,
      Python: `import json\n\nanswer = client.chat.completions.create(\n    model="voice-assistant-chat",\n    messages=[{"role": "user", "content": "Sara wants two baguettes tomorrow."}],\n    response_format={"type": "json_schema", "json_schema": {"name": "order", "schema": {\n        "type": "object",\n        "properties": {"customer": {"type": "string"}, "product": {"type": "string"}, "amount": {"type": "integer"}},\n        "required": ["customer", "product", "amount"],\n    }}},\n)\norder = json.loads(answer.choices[0].message.content)\nprint(order["customer"], order["amount"])`,
      curl: `curl ${url}/chat/completions \\\n  -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" \\\n  -d '{"model": "voice-assistant-chat",\n       "messages": [{"role": "user", "content": "Sara wants two baguettes tomorrow."}],\n       "response_format": {"type": "json_schema", "json_schema": {"name": "order", "schema": {"type": "object",\n         "properties": {"customer": {"type": "string"}, "product": {"type": "string"}, "amount": {"type": "integer"}},\n         "required": ["customer", "product", "amount"]}}}}'`,
    },
    hooks: {
      n8n: `Input webhook and Output webhook are already in your workflow.\nOpen one to see its address, under Production URL.`,
      JavaScript: `const question = new FormData();\nquestion.append("sessionId", "visitor-1");\nquestion.append("text", "What time do you open?");\nconst r = await fetch("${hook(w.input, "YOUR-INPUT-PATH")}", { method: "POST", body: question });\nconst answer = await r.json();\nconsole.log(answer.heard, answer.reply);`,
      Python: `import requests   # pip install requests\n\nanswer = requests.post("${hook(w.input, "YOUR-INPUT-PATH")}",\n                       data={"sessionId": "visitor-1", "text": "What time do you open?"}).json()\nprint(answer["reply"])\n\nsound = requests.post("${hook(w.output, "YOUR-OUTPUT-PATH")}", data={"text": answer["reply"]})\nopen("answer.mp3", "wb").write(sound.content)`,
      curl: `curl ${hook(w.input, "YOUR-INPUT-PATH")} \\\n  -F "sessionId=visitor-1" -F "text=What time do you open?"\n\n# With a recording:\ncurl ${hook(w.input, "YOUR-INPUT-PATH")} \\\n  -F "sessionId=visitor-1" -F "audio=@voice.wav"\n\ncurl ${hook(w.output, "YOUR-OUTPUT-PATH")} \\\n  -F "text=We open at nine." -o answer.mp3`,
    },
    ears: {
      n8n: `Node:            HTTP Request\nMethod, URL:     POST http://ai/v1/audio/transcriptions\nAuthentication:  Predefined Credential Type, OpenAI, Class AI\nBody:            Form-Data\nField:           type "n8n Binary File", name "file",\n                 input data field name "audio"\nResult:          {{ $json.text }}`,
      JavaScript: `const body = new FormData();\nbody.append("file", recording, "voice.webm");   // recording is a Blob\nconst r = await fetch("${url}/audio/transcriptions", {\n  method: "POST", headers: { "Authorization": "Bearer YOUR_KEY" }, body,\n});\nconsole.log((await r.json()).text);`,
      Python: `with open("voice.wav", "rb") as f:\n    print(client.audio.transcriptions.create(model="stt", file=f).text)`,
      curl: `curl ${url}/audio/transcriptions \\\n  -H "Authorization: Bearer YOUR_KEY" -F "file=@voice.wav"`,
    },
    mouth: {
      n8n: `Node:            HTTP Request\nMethod, URL:     POST http://ai/v1/audio/speech\nAuthentication:  Predefined Credential Type, OpenAI, Class AI\nBody:            JSON, with the fields "input" and "voice"\nOptions:         Response, Response Format: File`,
      JavaScript: `const r = await fetch("${url}/audio/speech", {\n  method: "POST",\n  headers: { "Authorization": "Bearer YOUR_KEY", "Content-Type": "application/json" },\n  body: JSON.stringify({ input: "Hello", voice: "af_heart" }),\n});\nnew Audio(URL.createObjectURL(await r.blob())).play();`,
      Python: `speech = client.audio.speech.create(model="tts", voice="af_heart", input="Hello")\nspeech.write_to_file("answer.mp3")`,
      curl: `curl ${url}/audio/speech \\\n  -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" \\\n  -d '{"input": "Hello", "voice": "af_heart"}' -o answer.mp3`,
    },
    brain: "You are the assistant of Sweet Corner, a small bakery in Fes. You are friendly.\n\nWhat you know:\n- Open every day from 7 am to 8 pm.\n- A baguette costs 2 dirhams, a croissant 4 dirhams.\n- Birthday cakes must be ordered two days before.\n\nIf you don't know something, say so. Always answer in English, in one or two short sentences, 25 words at most, with no lists.",
    page: `const url = "${me.url}/webhook/";\n\nconst question = new FormData();\nquestion.append("sessionId", "visitor-1");\nquestion.append("text", "Hello");              // or: append("audio", recording, "voice.webm")\nconst answer = await (await fetch(url + "${w.input || "YOUR-INPUT-PATH"}", { method: "POST", body: question })).json();\nconsole.log(answer.heard, answer.reply);\n\nconst speech = new FormData();\nspeech.append("text", answer.reply);\nconst sound = await (await fetch(url + "${w.output || "YOUR-OUTPUT-PATH"}", { method: "POST", body: speech })).blob();\nnew Audio(URL.createObjectURL(sound)).play();`,
  };
}
for (const pre of all("pre[data-example]")) {
  const box = el("div", { className: "code" }), button = el("button", { type: "button", textContent: "Copy" });
  button.onclick = () => copy(pre.textContent, button);
  pre.replaceWith(box); box.append(pre, button);
}
function showExamples() {
  const e = examples();
  for (const pre of all("pre[data-example]")) { const x = e[pre.dataset.example]; pre.textContent = typeof x === "string" ? x : x[lang]; pre.tabIndex = 0; }
  $("lang-note").textContent = { Python: "The Python examples use the openai library. Run the first example first, because it makes client.", JavaScript: "Try these on your own computer. In a public page, everybody could read your key.",
    curl: "For Git Bash, Linux and macOS. PowerShell and the Windows command line read the quotes differently." }[lang] || "These are the settings of the nodes in n8n. Your workflow already has most of them.";
  $("langs").replaceChildren(...LANGS.map(name => {
    const b = el("button", { type: "button", textContent: name, onclick: () => { lang = name; localStorage.setItem("class-lang", name); showExamples(); all("button", $("langs"))[LANGS.indexOf(name)].focus(); } });
    b.setAttribute("aria-pressed", name === lang);
    return b;
  }));
}
async function v1(path, body, type) {
  const r = await fetch("/v1" + path, { method: "POST", body, headers: { authorization: "Bearer " + me.key, ...(type && { "content-type": type }) } });
  if (!r.ok) throw Error((await r.json().catch(() => ({}))).error?.message || `Error ${r.status}`);
  return r;
}
for (const form of all("form.try")) form.onsubmit = async e => {
  e.preventDefault();
  const button = form.querySelector("button"), out = form.querySelector(".result"), input = form.querySelector("input"), kind = form.dataset.try;
  if (kind === "ears" && voice.isOpen) return voice.finish();
  if (input && !input.value.trim()) return input.focus();
  const label = button.dataset.label ||= button.textContent, json = "application/json";
  out.className = "result"; button.disabled = kind !== "ears"; out.textContent = "Working";
  try {
    if (kind === "picture") {
      const file = form.querySelector("[type=file]").files[0];
      if (!file) throw Error("Choose a picture first.");
      const url = await new Promise((done, fail) => { const r = new FileReader(); r.onload = () => done(r.result); r.onerror = () => fail(Error("The picture could not be read.")); r.readAsDataURL(file); });
      const r = await v1("/chat/completions", JSON.stringify({ model: "voice-assistant-chat", messages: [{ role: "user", content: [{ type: "text", text: input.value }, { type: "image_url", image_url: { url } }] }] }), json);
      out.textContent = (await r.json()).choices[0].message.content;
    } else if (kind === "chat") {
      const r = await v1("/chat/completions", JSON.stringify({ model: "voice-assistant-chat", messages: [{ role: "user", content: input.value }] }), json);
      out.textContent = (await r.json()).choices[0].message.content;
    } else if (kind === "mouth") {
      const r = await v1("/audio/speech", JSON.stringify({ input: input.value, voice: form.querySelector("select").value }), json);
      const sound = el("audio", { controls: true, src: URL.createObjectURL(await r.blob()) });
      out.replaceChildren(sound); sound.play().catch(() => {});
    } else {
      button.textContent = "Done talking"; out.textContent = "Listening. Say something.";
      const sound = await recordOnce();
      button.textContent = label; button.disabled = true; out.textContent = "Working";
      const body = new FormData();
      body.append("file", sound, fileName(sound));
      out.textContent = (await (await v1("/audio/transcriptions", body)).json()).text || "(nothing understood)";
    }
  } catch (x) { out.textContent = x.message; out.className = "result error"; }
  finally { button.disabled = false; button.textContent = label; }
};

// ---------- PC ----------

const gb = x => x.toFixed(1);
let pcBusy = false;
async function showPc() {
  if (pcBusy || !me || $("pc").hidden || document.hidden) return;
  pcBusy = true;
  let d = {};
  try { d = await (await fetch("/class/api/pc", { headers: { authorization: "Bearer " + me.key } })).json(); } catch {}
  pcBusy = false;
  const g = d.gpu, rows = [];
  if (g) rows.push(["Graphics card", g.load, `${g.load}% busy, ${g.temperature} \u00b0C`], ["Video memory", g.used / g.total * 100, `${gb(g.used)} of ${gb(g.total)} GB`]);
  if (d.ram) rows.push(["Memory (RAM)", d.ram.used / d.ram.total * 100, `${gb(d.ram.used)} of ${gb(d.ram.total)} GB`], ["Processor", d.cpu, `${d.cpu}% busy`]);
  $("pc-note").textContent = !d.models ? "The PC does not answer at the moment. It may be off." : !rows.length ? "The PC is on, but does not send its numbers. The owner can restart it with: python manage.py on"
    : `Everybody's AI runs on this one computer${g ? `, on its ${g.name}` : ""}. ${d.waiting ? `${d.waiting} waiting for an answer right now.` : "Nobody is waiting right now."}`;
  // The rows are kept and only changed, so the bars move instead of jumping
  if ($("meters").childElementCount !== rows.length) $("meters").replaceChildren(...rows.map(([name]) => {
    const track = el("div", { className: "track" }, el("div", { className: "fill" }));
    track.setAttribute("role", "meter"); track.setAttribute("aria-label", name); track.setAttribute("aria-valuemin", 0); track.setAttribute("aria-valuemax", 100);
    return el("div", { className: "meter" }, el("b", { textContent: name }), track, el("span", { className: "value" }));
  }));
  rows.forEach(([name, percent, text], i) => {
    const row = $("meters").children[i], track = row.children[1], memory = /memory/i.test(name), full = memory && percent >= 95;
    track.setAttribute("aria-valuenow", Math.round(percent)); track.setAttribute("aria-valuetext", text);
    track.firstChild.style.width = Math.min(100, percent).toFixed(1) + "%"; track.firstChild.className = full ? "fill full" : "fill";
    row.children[2].textContent = full ? text + ", full" : text;
  });
  $("models").replaceChildren(el("tr", {}, ...["Model", "What it does", "Runs on", "Memory"].map(t => el("th", { textContent: t }))),
    ...(d.models || []).map(m => el("tr", {}, ...[m.name, m.job, m.gpu ? "Graphics card" : "Processor", m.gb ? gb(m.gb) + " GB" : "\u2013"].map(t => el("td", { textContent: t })))));
}
setInterval(showPc, 2000);

// ---------- Owner ----------

async function loadAdmin(change, path = "admin", quiet = false) {
  const error = $("code").querySelector(".error");
  if (!quiet) error.textContent = "";
  try {
    const fresh = await api(path, change);
    if (quiet && JSON.stringify(fresh) === JSON.stringify(admin)) return;
    admin = fresh;
  } catch (e) { if (!quiet) error.textContent = e.message; return; }
  const count = admin.requests.filter(r => r.state === "waiting").length;
  $("owner-link").textContent = count ? `Class (${count})` : "Class";
  $("approve").checked = admin.approve;
  $("invite-text").textContent = admin.approve ? "Send this link. They ask with their name and email, and nobody gets in until you say yes." : "Send this link. Anybody who has it can create an account.";
  $("asking").hidden = !admin.approve && !admin.requests.length;
  const decide = (r, let_in) => loadAdmin({ id: r.id, let_in }, "admin/request");
  const act = (r, yes) => el("button", { type: "button", className: yes ? "main" : "", textContent: yes ? "Let in" : "Refuse", ariaLabel: `${yes ? "Let in" : "Refuse"} ${r.name}`, onclick: () => decide(r, yes) });
  $("requests").replaceChildren(...(admin.requests.length ? [el("tr", {}, ...["Name", "Email", ""].map(t => el("th", { textContent: t }))),
    ...admin.requests.map(r => el("tr", {}, el("td", { textContent: r.name }), el("td", { textContent: r.email }),
      r.state === "waiting" ? el("td", {}, act(r, true), act(r, false)) : r.state === "approved" ? el("td", { textContent: "Let in, waiting for their page to finish" })
        : el("td", {}, "Refused ", act(r, true))))] : [el("tr", {}, el("td", { textContent: "Nobody is waiting." }))]));
  fillCopies({ link: admin.link });
  $("open-state").textContent = admin.open ? "Sign-up is open." : "Sign-up is closed. Nobody can join until you open it.";
  $("invite").hidden = !admin.open;
  $("toggle-open").textContent = admin.open ? "Close sign-up" : "Open sign-up";
  $("toggle-open").className = admin.open ? "" : "main";
  if (!quiet) $("code").code.value = admin.code;
  $("ai-state").textContent = !admin.ai ? "You paused the AI for the whole class." : me.ai.state === "on" ? "The AI is on." : "The PC with the AI does not answer. On that PC, run: python manage.py on";
  $("toggle-ai").textContent = admin.ai ? "Pause the AI" : "Turn the AI back on";
  $("students").replaceChildren(
    el("tr", {}, ...["Name", "Email", "AI requests today", "In total", ""].map(t => el("th", { textContent: t }))),
    ...admin.students.map(s => el("tr", {}, el("td", { textContent: s.name }), el("td", { textContent: s.email }), el("td", { textContent: s.today }), el("td", { textContent: s.total }),
      el("td", {}, el("button", { type: "button", className: "plain", textContent: s.blocked ? "Unblock" : "Block", ariaLabel: `${s.blocked ? "Unblock" : "Block"} ${s.name}`, onclick: () => loadAdmin({ id: s.id, blocked: !s.blocked }, "admin/block") })))));
}
$("toggle-open").onclick = () => loadAdmin({ open: !admin.open });
$("toggle-ai").onclick = async () => { await loadAdmin({ ai: !admin.ai }); await refresh(); loadAdmin(); };
$("approve").onchange = e => loadAdmin({ approve: e.target.checked });
$("code").onsubmit = e => { e.preventDefault(); loadAdmin({ code: e.target.code.value }); };
$("copy-message").onclick = e => copy(`You can build your voice assistant here, no GPU needed. Open this on the computer you will work on, not on your phone:\n${admin.link}\n\n${admin.approve ? "Ask to join with your name, email and a new password, and keep the page open. When I let you in, you are signed in by itself." : "Fill in your name, email and a new password."} You get your own n8n with a working voice workflow, an AI key and the documentation.`, e.target);

// ---------- Start ----------

addEventListener("hashchange", route);
api("me").then(enter).catch(e => { if (e.code !== "signed_out") $("login").querySelector(".error").textContent = e.message; }).finally(async () => { if (!me) await checkRequest(); route(); });
