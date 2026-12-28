// One sign-up, no second sign-in: ask to join, get let in, and n8n is open. Needs only the class containers, not the AI.
// Run platform_test.py first, then: node signin.js   (BROWSER=msedge to use Edge)
const { chromium } = require("playwright-core"), fs = require("fs"), path = require("path"), crypto = require("crypto");
const OUT = path.join(__dirname, "..", "test-output"), BASE = process.env.BASE_URL || "http://localhost:5679";
const { owner } = JSON.parse(fs.readFileSync(path.join(OUT, "accounts.json")));
let failed = 0, pages = [];
const check = (name, ok, info = "") => { console.log(`${ok ? "PASS" : "FAIL"}  ${name}  ${String(info).slice(0, 200)}`); if (!ok) failed++; };
(async () => {
  const browser = await chromium.launch({ channel: process.env.BROWSER || "chrome" }), size = { viewport: { width: 1280, height: 820 } };
  const boss = await (await browser.newContext(size)).newPage(); boss.setDefaultTimeout(12000); pages.push(boss);
  await boss.goto(BASE + "/signin"); check("n8n's sign-in page goes to the dashboard", /\/class\/#login$/.test(boss.url()), boss.url());
  await boss.fill("#login [name=email]", owner.email); await boss.fill("#login [name=password]", owner.password); await boss.click("#login button.main");
  await boss.waitForSelector("#talk:not([hidden])"); await boss.click("#owner-link"); await boss.waitForSelector("#students td"); await boss.check("#approve");
  if ((await boss.innerText("#toggle-open")) === "Open sign-up") { await boss.click("#toggle-open"); await boss.waitForSelector("#invite:not([hidden])"); }
  const link = await boss.locator("[data-copy=link]").getAttribute("data-value");
  const letIn = async email => { const b = boss.locator("tr", { hasText: email }).getByRole("button", { name: /Let in/ }); await b.waitFor({ timeout: 15000 }); await b.click(); };
  const ask = async (name, password) => {
    const ctx = await browser.newContext(size), page = await ctx.newPage(), email = `${name}.${crypto.randomBytes(3).toString("hex")}@example.com`, sent = []; page.setDefaultTimeout(12000); pages.push(page);
    page.on("request", r => { if (r.url().endsWith("/api/ask")) sent.push(r.postData()); });
    await page.goto(link); await page.waitForSelector("#join-ask:not([hidden])");
    for (const [k, v] of Object.entries({ first: name, last: "Test", email, password })) await page.fill(`#join [name=${k}]`, v);
    await page.click("#join-button");
    return { ctx, page, email, sent };
  };
  const inN8n = async ctx => {
    const page = await ctx.newPage(); await page.goto(BASE + "/home/workflows"); await page.waitForSelector("text=voice assistant", { timeout: 30000 });
    const ok = !/signin/.test(page.url()); await page.close(); return ok;
  };
  const good = () => "T1" + crypto.randomBytes(9).toString("hex");

  const a = await ask("omar", "nocapital1"); await a.page.waitForFunction(() => document.querySelector("#join .error").textContent);
  check("a weak password is refused before asking", !a.sent.length, await a.page.innerText("#join .error"));
  const secret = good(); await a.page.fill("#join [name=password]", secret); await a.page.click("#join-button"); await a.page.waitForSelector("#wait:not([hidden])");
  check("the password is not sent or saved while waiting", !a.sent.join().includes(secret) && !(await a.page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).includes(secret));
  await a.page.screenshot({ path: path.join(OUT, "wait.png") });
  await letIn(a.email); const began = Date.now(); await a.page.waitForSelector("#talk:not([hidden])", { timeout: 30000 });
  check("let in: signed in without another click", true, `${((Date.now() - began) / 1000).toFixed(1)} s after the yes`);
  check("n8n opens signed in, with their workflow", await inN8n(a.ctx));
  const cookie = (await a.ctx.cookies()).find(c => c.name === "n8n-auth"); console.log("      stays signed in for", ((cookie.expires - Date.now() / 1000) / 86400).toFixed(1), "days");

  const b = await ask("lina", good()); await b.page.waitForSelector("#wait:not([hidden])"); await b.page.reload(); await b.page.waitForSelector("#wait:not([hidden])");
  await letIn(b.email); await b.page.waitForSelector("#finish:not([hidden])", { timeout: 15000 });
  await b.page.fill("#finish [name=password]", good()); await b.page.click("#finish button.main"); await b.page.waitForSelector("#talk:not([hidden])", { timeout: 30000 });
  check("closed the page meanwhile: asks for a password once, then signed in", await inN8n(b.ctx));
  await browser.close(); console.log(`\n${failed} failed`); process.exit(failed ? 1 : 0);
})().catch(async e => {
  console.error("STOPPED", e.message.slice(0, 300));
  for (const p of pages) console.error(p.url(), "|", (await p.innerText("body").catch(() => "")).replace(/\s+/g, " ").slice(0, 260));
  process.exit(1);
});
