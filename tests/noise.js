// Does hands-free still answer when it is noisy? Needs no browser, no microphone and no AI: node noise.js
const { make, flush } = require("./fake-page");
const speech = (t, loud) => loud * (0.55 + 0.45 * Math.sin(t / 40));   // goes up and down, like talking
const start = async o => { const s = await make(o); s.click("mic"); await flush(); await s.run(1000); return s; };
let failed = 0;
const check = (name, ok, s) => { console.log(`${ok ? "PASS" : "FAIL"}  ${name}   ${s.posts.length} questions sent, ${s.played.length} answers spoken`); if (!ok) failed++; };
(async () => {
  let s = await start(); await s.run(1500, t => speech(t, .12)); await s.run(9000);
  check("a quiet room", s.posts.length === 1 && s.played.length === 1, s);
  for (const fan of [.014, .02]) {
    s = await start(); await s.run(120000, t => t % 20000 < 2000 ? speech(t, .12) : fan);
    check(`steady noise of ${fan}: all 6 questions are answered`, s.posts.length === 6 && s.played.length === 6, s);
  }
  for (const loud of [.03, .05]) {
    s = await start({ inMs: 2000 }); await s.run(1500, t => speech(t, .12)); await s.run(6500, t => t % 1500 < 400 ? speech(t, loud) : .002);
    check(`people talking at ${loud}, you at 0.12: they don't stop the answer`, s.posts.length === 1 && s.played.length === 1, s);
  }
  s = await start({ inMs: 2000 }); await s.run(1200, t => speech(t, .12)); await s.run(900, .002); await s.run(1200, t => speech(t, .12)); await s.run(9000, .002);
  check("a pause in the middle: both parts are one question", s.posts.length === 2 && s.posts[1].sec > 4 && s.lines().length === 2, s);
  s = await start({ inMs: 500 }); await s.run(1500, t => speech(t, .12)); await s.run(2600, .002); await s.run(1500, t => speech(t, .12)); await s.run(6000, .002);
  check("talking over the answer: it stops and answers again", s.posts.length === 2 && s.played.length === 2, s);
  s = await start(); s.id("text").value = "What are your opening hours?"; s.id("ask").onsubmit({ preventDefault() {} }); await flush(); await s.run(500); await s.run(400, .1); await s.run(8000, .002);
  check("noise does not cancel a typed question", s.posts.length === 1 && s.lines().length === 2, s);
  s = await start(); await s.run(1500, t => speech(t, .12)); await s.run(700, .002); s.hidden = true; s.fire("visibilitychange"); await flush(); await s.run(9000, .002); const n = s.posts.length; await s.run(1500, .1); await s.run(2000, .002);
  check("it does not listen after you leave the page", s.posts.length === n, s);
  s = await start({ reply: () => ({ reply: "We open at nine." }) }); await s.run(1500, t => speech(t, .12)); await s.run(6000, .002);
  check("a workflow that only sends back a reply", s.played.length === 1, s);
  console.log(`\n${failed} failed`); process.exit(failed ? 1 : 0);
})();
