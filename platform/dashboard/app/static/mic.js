// Runs on the audio thread: collects 20 ms of sound and sends it to voice.js.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(Math.round(sampleRate * 0.02)); this.n = 0; }
  process(inputs) {
    const channel = inputs[0][0];
    if (channel) for (const s of channel) {
      this.buf[this.n++] = s;
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice()); this.n = 0; }
    }
    return true;
  }
}
registerProcessor("mic", Mic);
