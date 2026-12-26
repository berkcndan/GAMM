// Mikrofon -> VAD -> çekirdek. Ses konuşma sırasında akar; "bitti" denince yüklenecek bir şey kalmaz.
// Gürültü cevabı iptal ETMEZ: önce susulur, döküm gelince karar verilir (metin varsa kes, yoksa kaldığın yerden sür).
import { Vad, Barge } from './vad.js';
import * as net from './net.js';

const PREROLL = 15;                     // 300 ms: ilk hece yutulmasın
export class Voice {
  constructor(tts, { onState, onLevel }) {
    Object.assign(this, { tts, onState, onLevel });
    this.on = false; this.vad = new Vad(); this.barge = new Barge(tts); this.pre = []; this.utt = 0; this.sending = false; this.waiting = null;
    net.on('voice.final', (d) => { if (d.utt === this.waiting) this._settle(!!d.text); });
    net.on('voice.error', () => this._settle(false));
  }
  _settle(heard) { if (heard) this.vad.heard(); else if (this.long) this.vad.noise(); this.long = false; clearTimeout(this.timer); this.waiting = null; if (heard) this.tts.stop(); else if (!this.sending) this.tts.release(); }
  /** ext verilirse mikrofon yerine o ses (telefon) dinlenir. */
  async start(ext) {
    if (this.on) return;
    this.on = true; this.ext = !!ext; const gen = this.gen = (this.gen || 0) + 1;
    net.call('voice.warm').catch(() => {});
    try {
      const s = ext || await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      if (!this.on || gen !== this.gen) { if (!ext) s.getTracks().forEach((t) => t.stop()); return; }
      this.stream = s;
      let src;
      try { this.ctx = new AudioContext({ sampleRate: 16000, latencyHint: 'interactive' }); src = this.ctx.createMediaStreamSource(this.stream); }
      catch { this.ctx?.close(); this.ctx = new AudioContext({ latencyHint: 'interactive' }); src = this.ctx.createMediaStreamSource(this.stream); }   // Firefox
      await this.ctx.audioWorklet.addModule('js/mic-worklet.js');
      if (!this.on || gen !== this.gen) return;      // bu arada kapatıldı ya da başka kaynağa geçildi
      const hp = new BiquadFilterNode(this.ctx, { type: 'highpass', frequency: 90 });
      this.node = new AudioWorkletNode(this.ctx, 'mic', { numberOfOutputs: 0 });
      this.node.port.onmessage = ({ data }) => this.frame(data.rms, data.pcm);
      src.connect(hp).connect(this.node);
      this.stream.getAudioTracks()[0].onended = () => this.stop('Mikrofon bağlantısı kesildi.');
      this.onState(true); this.at = performance.now(); clearInterval(this.watch); this.watch = setInterval(() => this._watch(), 1000);
    } catch (e) {
      if (gen !== this.gen || !this.on) return;
      this.stop({ NotAllowedError: 'Mikrofon izni verilmedi.', NotFoundError: 'Mikrofon bulamadım.' }[e.name] || `Mikrofon açılamadı (${e.name}).`);
    }
  }
  stop(error = '') {
    this.on = this.ext = false; clearInterval(this.watch);
    if (this.sending) { net.voice('cancel'); this.sending = false; }
    this.barge.on = false; if (!this.waiting) this.tts.release();
    this.stream?.getTracks().forEach((t) => { t.onended = null; t.stop(); });
    this.ctx?.close().catch(() => {}); this.ctx = this.stream = this.node = null;
    this.vad.reset(); this.pre = []; this.onLevel(0); this.onState(false, error);
  }
  /** Ses akışı durursa (mikrofon koptu, telefon dondu) "Dinliyorum"da takılı kalınmaz. */
  _watch() {
    const gap = performance.now() - this.at; if (!this.on || gap < 1500) return; this.ctx?.resume().catch(() => {});
    if (this.sending) { net.voice('cancel'); this.sending = false; this.barge.on = false; if (!this.waiting) this.tts.release(); } this.vad.reset();
    if (gap > 8000 && !this.ext) this.stop('Mikrofondan ses gelmiyor. Mikrofon düğmesine yeniden bas.');
  }
  frame(rms, pcm) {
    if (!this.on) return; this.at = performance.now();
    this.onLevel(this.vad.active ? Math.min(1, rms * 7) : 0);
    const speaking = this.tts.speaking, ev = this.vad.push(rms, speaking);
    if (ev === 'start') {
      this.sending = true; this.began = performance.now();
      net.voice('start', { utt: String(++this.utt), during_tts: speaking || this.tts.held });
      for (const p of this.pre) net.audio(p);
      this.pre = [];
      if (speaking) this.barge.begin(); else this.tts.hold();        // konuşurken üstüne yeni cümle başlamasın
    }
    if (ev !== 'start' && this.barge.push(this.vad.isVoice(rms)) === 'echo') { net.voice('cancel'); this.sending = false; this.vad.falseAlarm(); }
    if (this.sending) net.audio(pcm);
    else { this.pre.push(pcm); if (this.pre.length > PREROLL) this.pre.shift(); }
    if (this.sending && (ev === 'pause' || ev === 'resume')) net.voice(ev);
    if (this.sending && (ev === 'end' || ev === 'drop')) {
      this.barge.on = false; this.sending = false;
      if (ev === 'end') { this.long = performance.now() - this.began > 4000; this.waiting = String(this.utt); clearTimeout(this.timer); this.timer = setTimeout(() => this._settle(false), 15000); net.voice('end'); }
      else { net.voice('cancel'); if (!this.waiting) this.tts.release(); }
    }
  }
}
