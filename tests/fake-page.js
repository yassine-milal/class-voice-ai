// Runs the real app.js and voice.js with a fake page, a fake clock and a fake microphone, so a test of two minutes takes a second.
const vm = require("vm"), fs = require("fs"), path = require("path");
const flush = async () => { for (let i = 0; i < 3; i++) await new Promise(r => setImmediate(r)); };
class El {
  constructor(tag = "div") { this.tag = tag; this.children = []; this.dataset = {}; this.style = {}; this.className = ""; this._t = ""; this.value = ""; this.hidden = false; this.checked = false; this.attrs = {}; this.isConnected = true; }
  append(...c) { for (const x of c) this.children.push(typeof x === "string" ? Object.assign(new El("#text"), { _t: x }) : x), x instanceof El && (x.parent = this); }
  replaceChildren(...c) { this.children.forEach(x => x.isConnected = false); this.children = []; this._t = ""; this.append(...c); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(x => x !== this); this.isConnected = false; }
  get textContent() { return this._t + this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children = []; this._t = String(v); }
  get firstChild() { return this.children[0]; } get childNodes() { return this.children; } get childElementCount() { return this.children.length; }
  setAttribute(k, v) { this.attrs[k] = v; } toggleAttribute() {} scrollIntoView() {} focus() {} reset() {} requestSubmit() {}
  querySelector() { return this._q ||= new El("q"); } querySelectorAll() { return []; } addEventListener() {}
}
async function make({ hands, me = {}, inMs = 1500, outMs = 700, playMs = 3000, reply = () => ({ heard: "x", reply: "Paris is the capital of France." }), out = () => ({ status: 200 }) } = {}) {
  const S = { hands, now: 0, timers: [], level: 0.002, posts: [], log: [], hidden: false, played: [] };
  const setT = (f, ms) => { const t = { at: S.now + ms, f }; S.timers.push(t); return t; };
  const sleep = ms => new Promise(r => setT(r, ms));
  const els = {}, get = id => els[id] ||= Object.assign(new El(id), { id });
  get("hands").checked = true; get("aloud").checked = true; get("voice").value = "warm-flame"; get("voice").form = new El("form"); get("join").code = new El("input"); get("code").code = new El("input");
  const listeners = {};
  let node = null;
  const store = { "class-hands": S.hands };
  const ctx = {
    console, Promise, Error, JSON, Math, Array, Object, Uint8Array, Float32Array, DataView, ArrayBuffer, String, RegExp, URLSearchParams, decodeURIComponent, encodeURIComponent, Blob, Infinity,
    performance: { now: () => S.now }, setTimeout: setT, setInterval: () => 0, clearTimeout: () => 0, crypto: globalThis.crypto,
    localStorage: { getItem: k => store[k] ?? null, setItem: (k, v) => store[k] = v, removeItem: k => delete store[k] },
    location: { hash: "" }, history: { replaceState() {} }, scrollTo() {}, confirm: () => true, addEventListener() {},
    URL: { createObjectURL: () => "blob:" + S.now }, FormData,
    document: { getElementById: get, querySelectorAll: () => [], createElement: t => new El(t), addEventListener: (k, f) => listeners[k] = f, get hidden() { return S.hidden; } },
    navigator: { mediaDevices: { getUserMedia: async () => { S.mic = true; return { getTracks: () => [{ stop() { S.mic = false; } }] }; } }, clipboard: {} },
    AudioContext: class { constructor() { this.sampleRate = 16000; this.audioWorklet = { addModule: async () => {} }; } createMediaStreamSource() { return { connect() {} }; } close() { node = null; } },
    AudioWorkletNode: class { constructor() { this.port = {}; node = this; } },
    Audio: class { constructor() { this.paused = true; } pause() { this.paused = true; if (this.t) this.t.f = () => {}; } async play() { this.paused = false; S.played.push(S.now); this.t = setT(() => { this.paused = true; this.onended?.(); }, playMs); } },
    fetch: async (url, o = {}) => {
      const j = (d, status = 200) => ({ ok: status < 400, status, headers: { get: () => "application/json" }, json: async () => d, text: async () => JSON.stringify(d) });
      if (url.startsWith("/class/api/ai")) return j({ state: "on", waiting: 0 });
      if (url.startsWith("/class/api/logout")) return j({});
      if (url.startsWith("/class/api/")) return j({ name: "A", email: "e", owner: false, key: "k", url: "u", limits: { minute: 60, day: 1000 }, ai: { state: "on", waiting: 0 }, requests: 0,
        workflow: { id: "w", published: true, input: "a-in", output: "a-out", sleep: false, ...me } });
      const audio = o.body.get("audio"), text = o.body.get("text"), sec = audio ? (audio.size - 44) / 32000 : 0;
      if (url.endsWith("-in")) { S.posts.push({ at: S.now, sec, text }); await sleep(inMs); return j(reply({ sec, text, n: S.posts.length })); }
      await sleep(outMs); const a = out(text);
      if (a.status !== 200) return { ...j({}, a.status), ok: false };
      return { ok: true, status: 200, headers: { get: () => "audio/mpeg" }, blob: async () => new Blob(["x".repeat(3000)]) };
    },
  };
  ctx.window = ctx; vm.createContext(ctx);
  for (const f of ["voice.js", "app.js"]) vm.runInContext(fs.readFileSync(path.join(__dirname, "../platform/dashboard/app/static", f), "utf8"), ctx, { filename: f });
  await flush();
  S.run = async (ms, level) => { for (const end = S.now + ms; S.now < end;) {
    S.now += 20; if (node?.port.onmessage) node.port.onmessage({ data: new Float32Array(320).fill(typeof level === "function" ? level(S.now) : level ?? S.level) });
    for (const t of S.timers.filter(t => t.at <= S.now)) { S.timers.splice(S.timers.indexOf(t), 1); t.f(); }
    await flush();
    const m = S.x("mode"); if (S.last !== m) { S.log.push(`${(S.now / 1000).toFixed(1)}s ${m}`); S.last = m; }
  } };
  S.x = code => vm.runInContext(code, ctx);
  S.id = get; S.fire = k => listeners[k]?.(); S.lines = () => get("log").children.map(c => c.textContent.replace(/Play$/, ""));
  S.trace = () => get("trace").children.map(c => c.textContent.slice(0, 90)); S.click = id => get(id).onclick({ target: get(id) });
  return S;
}
module.exports = { make, flush };
