// Mikrofon -> 16 kHz mono, 20 ms'lik Int16 kareler + ses seviyesi. Bağlam 16 kHz değilse ortalama alarak indirger.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.n = 320; this.b = new Float32Array(this.n); this.i = 0; this.step = sampleRate / 16000; this.sum = 0; this.cnt = 0; this.pos = 0; }
  process([input]) {
    const ch = input[0]; if (!ch) return true;
    for (const x of ch) {
      this.sum += x; this.cnt++; this.pos += 1;
      if (this.pos < this.step) continue;
      this.pos -= this.step; this.b[this.i++] = this.sum / this.cnt; this.sum = 0; this.cnt = 0;
      if (this.i === this.n) {
        const pcm = new Int16Array(this.n); let e = 0;
        for (let k = 0; k < this.n; k++) { const v = Math.max(-1, Math.min(1, this.b[k])); e += v * v; pcm[k] = v * 32767; }
        this.port.postMessage({ rms: Math.sqrt(e / this.n), pcm: pcm.buffer }, [pcm.buffer]); this.i = 0;
      }
    }
    return true;
  }
}
registerProcessor('mic', Mic);
