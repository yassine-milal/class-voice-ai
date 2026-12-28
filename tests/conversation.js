// It also hears you while it is thinking, and joins both parts of a question.
// Also checks what is not read aloud (Arabic, only an emoji) and the tip for long answers.
// Run platform_test.py first, then: node conversation.js   (BROWSER=msedge to use Edge)
const { chromium } = require("playwright-core"), fs = require("fs"), path = require("path");
const OUT = path.join(__dirname, "..", "test-output"), BASE = process.env.BASE_URL || "http://localhost:5679", { sara } = JSON.parse(fs.readFileSync(path.join(OUT, "accounts.json")));
let failed = 0;
const check = (name, ok, info = "") => { console.log(`${ok ? "PASS" : "FAIL"}  ${name}  ${String(info).slice(0, 220)}`); if (!ok) failed++; };
const post = (p, body, headers) => fetch(BASE + p, { method: "POST", body: JSON.stringify(body), headers: { "content-type": "application/json", ...headers } });
// The fake microphone: window.speak(sound) plays a recording into it
const fakeMic = () => {
  let ctx, out, hiss;
  navigator.mediaDevices.getUserMedia = async () => {
    ctx = new AudioContext(); out = ctx.createMediaStreamDestination();
    const b = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = (Math.random() - .5) * .004;
    hiss = ctx.createBufferSource(); hiss.buffer = b; hiss.loop = true; hiss.connect(out); hiss.start();
    window.micOpen = true; const t = out.stream.getTracks()[0], stop = t.stop.bind(t); t.stop = () => { window.micOpen = false; stop(); };
    return out.stream;
  };
  window.speak = async b64 => {
    const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0)), s = ctx.createBufferSource();
    s.buffer = await ctx.decodeAudioData(bytes.buffer); s.connect(out); s.start(); await new Promise(r => s.onended = r);
  };
};
(async () => {
  const me = await (await post("/class/api/login", sara)).json(), auth = { authorization: "Bearer " + me.key };
  const say = async t => { const r = await post("/v1/audio/speech", { input: t, voice: "af_heart", response_format: "wav" }, auth); if (!r.ok) throw Error(await r.text()); return Buffer.from(await r.arrayBuffer()).toString("base64"); };
  const S = {}; for (const [k, t] of Object.entries({ half: "My phone fell in the water,", other: "and the screen is black. What should I do?", stop: "What is the capital of France?" })) S[k] = await say(t);

  const arabic = await post("/v1/audio/speech", { input: "\u0645\u0631\u062d\u0628\u0627 \u0643\u064a\u0641 \u064a\u0645\u0643\u0646\u0646\u064a \u0645\u0633\u0627\u0639\u062f\u062a\u0643" }, auth);
  check("the API refuses to read Arabic and says why", arabic.status === 400 && /Arabic/.test(await arabic.text()), arabic.status);
  const smile = await post("/v1/audio/speech", { input: "\u{1F600}" }, auth), after = Date.now(), next = await post("/v1/audio/speech", { input: "This still runs on the graphics card, so it is quick." }, auth);
  check("only an emoji gives silence, and the next text is still fast", smile.ok && next.ok && Date.now() - after < 2500, `${Date.now() - after} ms`);
  const essay = await (await post("/v1/chat/completions", { model: "x", messages: [{ role: "user", content: "Write a long story about a phone repair shop, at least 600 words." }] }, auth)).json(), text = essay.choices[0].message.content;
  check("a very long answer is stopped, after a full sentence", text.length < 1600 && /[.!?]["')*]*$/.test(text.trim()), `${text.length} letters, ends with: ${text.slice(-50).replace(/\s+/g, " ")}`);

  const browser = await chromium.launch({ channel: process.env.BROWSER || "chrome", args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 820 } })).newPage(), errors = []; page.setDefaultTimeout(15000); page.on("pageerror", e => errors.push(e.message)); await page.addInitScript(fakeMic);
  await page.goto(BASE + "/class/#login"); await page.fill("#login [name=email]", sara.email); await page.fill("#login [name=password]", sara.password); await page.click("#login button.main"); await page.waitForSelector("#talk:not([hidden])");
  check("hands-free is already on", await page.isChecked("#hands") && (await page.innerText("#mic")) === "Start listening");
  await page.click("#mic"); await page.waitForFunction(() => mode === "listening");
  const lines = () => page.locator("#log li").allInnerTexts(), speak = k => page.evaluate(b => window.speak(b), S[k]);

  await speak("half"); await page.waitForFunction(() => mode === "thinking"); await page.waitForTimeout(250); await speak("other");
  await page.waitForFunction(() => mode === "speaking"); let log = await lines();
  check("you go on talking while it thinks: one question, one answer", log.length === 2 && /water/i.test(log[0]) && /black/i.test(log[0]), log.join(" | ").replace(/\s+/g, " "));
  check("the steps explain it", /both parts are one question/.test(await page.innerText("#trace")));

  // A long answer in parts: interrupting it also stops the parts that were not made yet
  const long = "A screen repair takes about two hours. First we check the phone and look for other damage. Then we replace the screen with a new one from our stock. After that we test the touch, the camera and the speakers. If anything is wrong, we fix it before you pay. You get a warranty of twelve months on the new part and on the work, but it does not cover new damage. Do you want to book a repair for this week?";
  let reply = long; const spoken = []; page.on("request", r => { if (/-out$/.test(r.url())) spoken.push(1); });
  await page.route("**/webhook/*-in", r => r.fulfill({ json: { heard: "x", reply } }));
  await page.evaluate(() => { turn++; player.pause(); listen(); }); await page.waitForTimeout(400); await speak("stop"); await page.waitForFunction(() => mode === "speaking"); await page.waitForTimeout(600);
  const parts = await page.evaluate(t => pieces(t).length, long), total = spoken.length; await page.unroute("**/webhook/*-in");
  check("a long answer shows the tip", /This answer is long/.test(await page.innerText("#log"))); await page.screenshot({ path: path.join(OUT, "tip.png") });
  const talking = speak("stop"); await page.waitForFunction(() => mode === "listening", null, { timeout: 4000 });
  check("interrupting stops it, and the other parts are never made", total <= 2 && parts > 3 && await page.evaluate(() => player.paused), `${total} of ${parts} parts made`);
  await talking; await page.waitForFunction(() => mode === "speaking"); check("and it answers the new question", /paris/i.test((await lines()).at(-1)), (await lines()).at(-1).replace(/\s+/g, " "));

  await page.click("#mic"); await page.waitForFunction(() => mode === "listening"); await page.click("#mic"); await page.click("#fresh");
  await page.route("**/webhook/*-in", r => r.fulfill({ json: { reply } }));
  for (const [name, words, re] of [["Arabic is shown but not read aloud", "\u0645\u0631\u062d\u0628\u0627 \u0643\u064a\u0641 \u064a\u0645\u0643\u0646\u0646\u064a \u0645\u0633\u0627\u0639\u062f\u062a\u0643", /can.t read Arabic/], ["only an emoji: nothing is read", "\u{1F600}", /nothing to read/]]) {
    reply = words; const before = spoken.length; await page.fill("#text", "test"); await page.click("#send"); await page.waitForFunction(() => mode === "idle" && document.querySelector("#say").textContent);
    check(name, spoken.length === before && re.test(await page.innerText("#say")), await page.innerText("#say"));
  }
  await page.screenshot({ path: path.join(OUT, "arabic.png") });
  check("no errors in the browser", !errors.length, errors.join(" | "));
  await browser.close(); console.log(`\n${failed} failed`); process.exit(failed ? 1 : 0);
})().catch(e => { console.error("STOPPED", e.message.slice(0, 500)); process.exit(1); });
