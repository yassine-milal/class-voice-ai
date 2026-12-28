"use strict";
// The microphone. It finds out by itself when somebody starts and stops talking.
// listen(): waits for speech, then gives the recording.   guard(): only notices that somebody talks while the assistant thinks or speaks.
const voice = (() => {
  const FRAME = 20;               // milliseconds
  const SILENCE = 550;            // this much silence after speech ends the recording, unless listen() asks for another
  const MIN_SPEECH = 240;         // shorter sounds (a click, a cough) are ignored
  const MAX = 30000;
  const BEFORE = 900;             // kept from before the start, so the first word is not cut
  const MIN_LEVEL = 0.010;        // never react below this loudness
  const NOISE = 3;                // speech must be 3 times louder than the background
  const OVER = 2;                 // while the assistant speaks, twice as loud again, because of its own echo
  const INTERRUPT = 260;
  const LIKE_YOU = 0.5;           // while it thinks or speaks, only somebody at least half as loud as you were counts, not the people around you

  let ctx = null, stream = null, mode = "rest", call = {}, noise = 0.004, own = 0, heard = false;   // own: how loud you were in the last recording
  let before = [], rec = [], last = [],   // last: the previous recording, to join with what follows
     levels = [], started = false, speech = 0, quiet = 0, total = 0, loud = 0, sum = 0;

  async function open() {
    if (stream) return;
    if (!navigator.mediaDevices?.getUserMedia) throw Error("This browser can't record here. The page must be opened with https.");
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } }); }
    catch (e) {
      throw Error({ NotFoundError: "No microphone found. Plug one in, or type.", NotReadableError: "Another program is using the microphone. Close it and try again." }[e.name]
        || "The microphone is blocked. Allow it next to the address bar and try again.");
    }
    ctx = new AudioContext();
    await ctx.audioWorklet.addModule("mic.js");
    const node = new AudioWorkletNode(ctx, "mic");
    ctx.createMediaStreamSource(stream).connect(node);
    node.port.onmessage = e => frame(e.data);
  }
  function close() {
    mode = "rest"; before = []; rec = []; last = []; levels = []; own = 0; noise = 0.004; heard = false;
    stream?.getTracks().forEach(t => t.stop()); ctx?.close(); stream = ctx = null;
    call.level?.(0);
  }
  // keep: speech has already started, so use what was heard just before.   join: it belongs to the previous recording.
  function listen(callbacks, { wait = Infinity, keep = false, join = false, silence = SILENCE } = {}) {
    call = { ...callbacks, wait, silence }; rec = keep ? before.slice() : [];
    if (join) rec = last.concat(rec).slice(-MAX / FRAME);
    started = keep; speech = keep ? INTERRUPT : 0; sum = own * speech / FRAME;
    quiet = total = loud = 0; mode = "listen";
  }
  function guard(callbacks, over = OVER) { call = { ...callbacks, over }; loud = 0; mode = "guard"; }
  function rest() { mode = "rest"; call.level?.(0); }
  function finish() {
    const wav = toWav(rec, ctx.sampleRate), enough = started && speech >= MIN_SPEECH;
    if (enough && sum) own = sum / speech * FRAME;
    last = enough ? rec : []; rec = []; before = []; rest();
    if (enough) call.done(wav); else call.nothing?.();
  }

  function frame(samples) {
    let power = 0;
    for (const s of samples) power += s * s;
    const level = Math.sqrt(power / samples.length);
    // Speech always has short gaps. If even the quietest moment of two seconds is loud, that is the room (a fan, a crowd).
    levels.push(level);
    if (levels.length > 2000 / FRAME) { levels.shift(); noise = Math.max(noise, Math.min(...levels)); }
    const limit = Math.max(MIN_LEVEL, noise * NOISE);
    before.push(samples);
    if (before.length > BEFORE / FRAME) before.shift();
    if (mode === "guard") {
      call.level?.(level);
      loud = level > Math.max(limit * call.over, own * LIKE_YOU) ? loud + FRAME : Math.max(0, loud - FRAME);
      if (loud >= INTERRUPT) { rest(); call.interrupted(); }
      return;
    }
    if (mode !== "listen") return;
    call.level?.(level); total += FRAME;
    const talking = level > limit;
    if (!started) {
      if (!talking) noise = noise * 0.95 + level * 0.05;   // learn the background noise
      loud = talking ? loud + FRAME : 0;
      if (loud >= 60) { started = heard = true; rec = before.slice(); speech = loud; sum = level * loud / FRAME; quiet = 0; total = 0; call.started?.(); }
      else if (total > call.wait) { rest(); call.nothing?.(); }
      else if (!heard && total === 12000) call.silent?.();   // nothing at all since the microphone is on
      return;
    }
    rec.push(samples);
    if (talking) { speech += FRAME; sum += level; quiet = 0; } else quiet += FRAME;
    if (quiet < call.silence && total <= MAX) return;
    if (speech >= MIN_SPEECH) finish();
    else { started = false; rec = []; total = loud = 0; }   // only a click or a cough: keep waiting
  }

  function toWav(frames, rate) {
    const all = new Float32Array(frames.reduce((n, f) => n + f.length, 0));
    let at = 0;
    for (const f of frames) { all.set(f, at); at += f.length; }
    const ratio = rate / 16000, n = Math.floor(all.length / ratio), v = new DataView(new ArrayBuffer(44 + n * 2));
    const text = (p, s) => [...s].forEach((c, i) => v.setUint8(p + i, c.charCodeAt(0)));
    text(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); text(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 1, true); v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    text(36, "data"); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {   // average neighbours while going down to 16 kHz
      const a = Math.floor(i * ratio), b = Math.max(a + 1, Math.floor((i + 1) * ratio));
      let s = 0;
      for (let j = a; j < b; j++) s += all[j];
      v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s / (b - a))) * 32767, true);
    }
    return new Blob([v], { type: "audio/wav" });
  }
  return { open, close, listen, guard, rest, finish, get isOpen() { return !!stream; } };
})();
