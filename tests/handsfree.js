// Hands-free talking, interrupting, sleep mode and asking to join, in a real browser with a microphone that the test controls.
// Run platform_test.py first, then: node handsfree.js   (BROWSER=msedge to use Edge)
const { chromium } = require("playwright-core"), fs = require("fs"), path = require("path"), crypto = require("crypto");
const OUT = path.join(__dirname, "..", "test-output"), BASE = process.env.BASE_URL || "http://localhost:5679";
const saved = JSON.parse(fs.readFileSync(path.join(OUT, "accounts.json")));
let failed = 0;
const check = (name, ok, info = "") => { console.log(`${ok ? "PASS" : "FAIL"}  ${name}  ${String(info).slice(0, 200)}`); if (!ok) failed++; };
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
  const me = await (await post("/class/api/login", saved.nora)).json();
  const say = async t => Buffer.from(await (await post("/v1/audio/speech", { input: t, voice: "af_heart" }, { authorization: "Bearer " + me.key })).arrayBuffer()).toString("base64");
  const S = {}; for (const [k, t] of Object.entries({ story: "Please count slowly from one to twenty in words.", france: "What is the capital of France?", sleep: "Please go to sleep now.", weather: "What is the capital of Italy?", wake: "Hey assistant, what is two plus three?" })) S[k] = await say(t);
  const browser = await chromium.launch({ channel: process.env.BROWSER || "chrome", args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 820 } }); await ctx.addInitScript(fakeMic);
  const page = await ctx.newPage(), errors = []; page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error" && !/40[13]/.test(m.text())) errors.push(m.text()); });
  const speak = k => page.evaluate(b => window.speak(b), S[k]), status = () => page.innerText("#say");
  const until = (re, ms = 40000) => page.waitForFunction(s => new RegExp(s, "i").test(document.querySelector("#say").textContent), re, { timeout: ms });
  const log = async () => (await page.innerText("#log")).replace(/\s+/g, " ");

  await page.goto(BASE + "/class/#login"); await page.fill("#login [name=email]", saved.nora.email); await page.fill("#login [name=password]", saved.nora.password);
  await page.click("#login button.main"); await page.waitForSelector("#talk:not([hidden])");
  await page.check("#hands"); check("button changes for hands-free", (await page.innerText("#mic")) === "Start listening");
  await page.click("#mic"); await until("listening");
  await speak("france"); await until("speaking"); check("hears by itself when you talk", /paris/i.test(await log()), await log());
  await until("^listening"); check("listens again after the answer", await page.evaluate(() => window.micOpen));

  await speak("story"); await until("speaking"); await page.waitForTimeout(900);
  const before = Date.now(); const talking = speak("france"); await until("^listening", 4000);
  check("talking over it makes it stop", await page.evaluate(() => player.paused), `${Date.now() - before} ms`);
  await talking; await until("speaking"); check("and it answers what you said instead", (await log()).match(/paris/gi).length >= 2, (await log()).slice(-160));
  await page.screenshot({ path: path.join(OUT, "handsfree.png") }); await until("^listening");

  await speak("sleep"); await until("asleep"); check("go to sleep works by voice", /good night/i.test(await log()), await status());
  const lines = await page.locator("#log li").count(); await speak("weather"); await until("stayed quiet");
  check("asleep: other talk is ignored", (await page.locator("#log li").count()) === lines, await status()); await page.screenshot({ path: path.join(OUT, "asleep.png") });
  await speak("wake"); await until("speaking"); check("hey assistant wakes it up", /five|5/i.test((await log()).split("Assistant").pop()), (await log()).slice(-90));
  await until("^listening"); await page.click("#mic"); check("stop listening closes the microphone", !(await page.evaluate(() => window.micOpen)));
  await page.uncheck("#hands"); await page.click("#mic"); await until("listening"); await speak("france"); await until("speaking");
  check("the normal Speak button still works", !(await page.evaluate(() => window.micOpen)));
  await page.click('nav a[href="#docs"]'); await page.click('a[href="#docs-sleep"]'); await page.waitForTimeout(300); await page.screenshot({ path: path.join(OUT, "docs-sleep.png") });

  // Asking to join, seen from both sides
  const o = await browser.newContext({ viewport: { width: 1280, height: 820 } }), boss = await o.newPage();
  await boss.goto(BASE + "/class/#login"); await boss.fill("#login [name=email]", saved.owner.email); await boss.fill("#login [name=password]", saved.owner.password); await boss.click("#login button.main");
  await boss.waitForSelector("#talk:not([hidden])"); await boss.click("#owner-link"); await boss.waitForSelector("#students td"); await boss.check("#approve"); const link = await boss.locator("[data-copy=link]").getAttribute("data-value");
  const g = await browser.newContext({ viewport: { width: 1280, height: 820 } }), guest = await g.newPage(), email = `adam.${crypto.randomBytes(3).toString("hex")}@example.com`;
  await guest.goto(link); await guest.waitForSelector("#join-ask:not([hidden])"); check("the form asks for a password once", await guest.isVisible("#join-password"));
  await guest.fill("#join [name=first]", "Adam"); await guest.fill("#join [name=last]", "Guest"); await guest.fill("#join [name=email]", email); await guest.fill("#join [name=password]", "T1" + crypto.randomBytes(9).toString("hex")); await guest.click("#join-button");
  await guest.waitForSelector("#wait:not([hidden])"); await guest.screenshot({ path: path.join(OUT, "wait.png") });
  await guest.goto("about:blank"); await guest.goto(BASE); await guest.waitForSelector("#wait:not([hidden])"); check("coming back later still shows the request", true);
  await boss.waitForSelector('button[aria-label="Let in Adam Guest"]', { timeout: 15000 }); check("the owner sees it without reloading", /\(\d+\)/.test(await boss.innerText("#owner-link")), await boss.innerText("#owner-link"));
  await boss.screenshot({ path: path.join(OUT, "requests.png") }); await boss.locator("tr", { hasText: email }).getByRole("button", { name: /Let in/ }).click();
  await guest.waitForSelector("#finish:not([hidden])", { timeout: 15000 }); await guest.fill("#finish [name=password]", "T1" + crypto.randomBytes(9).toString("hex")); await guest.click("#finish button.main");
  await guest.waitForSelector("#talk:not([hidden])", { timeout: 20000 }); check("let in, password chosen, ready to talk", true);
  await guest.setViewportSize({ width: 390, height: 844 }); await guest.waitForTimeout(300); check("Talk fits a phone", await guest.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await guest.screenshot({ path: path.join(OUT, "phone-talk.png") });
  check("no errors in the browser", !errors.length, errors.join(" | "));
  await browser.close(); console.log(`\n${failed} failed`); process.exit(failed ? 1 : 0);
})().catch(e => { console.error("STOPPED", e.message.slice(0, 700)); process.exit(1); });
