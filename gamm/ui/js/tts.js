// Sesli okuma: önce GAMM'ın kendi yerel sesi, yoksa bilgisayardaki yerel ses (localService).
// Tarayıcının bulut sesleri metni dışarı yollar; hiçbir koşulda kullanılmaz.
import { bands } from './orb-look.js';
export function sentences(buf, flush = false) {
  const out = []; let m;
  while ((m = /^([\s\S]{12,}?[.!?…:])(\s+)|^([^\n]+)\n+/.exec(buf))) { out.push((m[1] || m[3]).trim()); buf = buf.slice(m[0].length); }
  if (flush && buf.trim()) { out.push(buf.trim()); buf = ''; }
  return [out.filter(Boolean), buf];
}
/** Cevabın ilk cümlesi uzunsa virgülden bölünür: ilk söz beklemeden duyulur, gerisi o sırada hazırlanır. */
export function ilk(s) { if (s.length < 75) return [s]; const m = /^(.{22,75}?[,;:])\s+(?=\S.{8,})/.exec(s); return m ? [m[1], s.slice(m[0].length)] : [s]; }
export const speakable = (s) => s.replace(/```[\s\S]*?```/g, ' ').replace(/https?:\/\/\S+/g, 'bağlantı').replace(/[*_`#>|]/g, '').replace(/^\s*[-•]\s*/, '').trim();

/** Gelen ses gerçekten bu cümle mi? Sessiz, kesik ya da başka kimlikten gelen ses çalınmaz. */
export function plausible(buf, text, want) {
  const n = Math.max(1, text.length), per = buf.duration / n, d = buf.getChannelData(0); let peak = 0;
  for (let i = 0; i < d.length; i += 37) peak = Math.max(peak, Math.abs(d[i]));
  return peak > .015 && per > .022 && (n < 12 || per < .3) && (!want || !buf.voice || buf.voice === want);
}

/** Çekirdekten gelen ses WebAudio ile çalınır: tarayıcının yankı engelleyicisi böylece işe yarar. */
export class CoreVoice {
  constructor(call) { this.call = call; this.ready = false; globalThis.navigator?.mediaDevices?.addEventListener?.('devicechange', () => { this.eski = true; }); }
  async load(text, speed, ses = '') {
    const { rate, pcm, voice } = await this.call('voice.say', { text, speed, ...(ses ? { voice: ses } : {}) });
    this.ctx ??= new AudioContext(); if (this.eski && !this.playing) { this.eski = false; this.renew(); }      // kulaklık takıldı/çıktı: eski çıkışa bağlı kalma
    const raw = atob(pcm), n = raw.length >> 1, buf = this.ctx.createBuffer(1, Math.max(1, n), rate), ch = buf.getChannelData(0);
    for (let i = 0; i < n; i++) { const v = raw.charCodeAt(2 * i) | (raw.charCodeAt(2 * i + 1) << 8); ch[i] = (v > 32767 ? v - 65536 : v) / 32768; }
    buf.voice = voice; return buf;
  }
  /** Şu an çalan sesin bantları (küre bununla hareket eder). */
  sound() { if (!this.meter) return [0, 0, 0]; this.meter.getByteFrequencyData(this.bins); return bands(this.bins, this.ctx.sampleRate); }
  /** Telefon hattına giden ses yolu. */
  line() { this.ctx ??= new AudioContext(); return this.ctx.createMediaStreamDestination(); }
  /** Ses çıkışını önden açar; ilk cümle beklemesin. */
  hazirla() { this.ctx ??= new AudioContext(); this.ctx.resume(); }
  /** Ses motorunu baştan kurar. Telefondaysak hattın ucu da yenilenir (onLine). */
  renew() { const old = this.ctx, tel = !!this.out; this.ctx = new AudioContext(); this.meter = null; this.yeni = (this.yeni || 0) + 1; if (tel) { this.out = this.line(); this.onLine?.(this.out); } old?.close?.().catch?.(() => {}); }
  route(node) { this.out = node; if (this.meter) { this.meter.disconnect(); this.meter.connect(node || this.ctx.destination); } }
  /** -> durdurunca kaldığı saniyeyi veren fonksiyon */
  play(buf, from, onend, pitch = 1, deneme = 0) {
    this.ctx.resume();
    if (!this.meter) { this.meter = this.ctx.createAnalyser(); this.meter.fftSize = 1024; this.meter.smoothingTimeConstant = .55; this.meter.connect(this.out || this.ctx.destination); this.bins = new Uint8Array(this.meter.frequencyBinCount); }
    const s = this.ctx.createBufferSource(), t0 = this.ctx.currentTime; let live = true;
    // saat ilerlemiyorsa ses motoru donmuştur (aygıt değişti, uykudan dönüldü): yenisiyle kaldığı yerden sürer
    let was = t0, still = 0, alt = null; const w = setInterval(() => { const c = this.ctx.currentTime; still = c === was ? still + 1 : 0; was = c; if (live && still >= 3) { clearInterval(w); live = false; if (deneme < 2) { this.renew(); alt = this.play(buf, from + Math.max(0, c - t0) * pitch, onend, pitch, deneme + 1); } else { this.sorun = 'ses çıkışı çalışmıyor'; this.playing = false; onend(); } } }, 500); this.playing = true;
    s.buffer = buf; s.playbackRate.value = pitch; s.connect(this.meter); s.onended = () => { if (live) { live = false; clearInterval(w); this.playing = false; this.sorun = ''; onend(); } }; s.start(0, from);
    return () => { clearInterval(w); this.playing = false; if (alt) return alt(); live = false; try { s.stop(); } catch { /* çoktan bitti */ } return from + (this.ctx.currentTime - t0) * pitch; };
  }
}

export class Tts {
  constructor({ synth = globalThis.speechSynthesis, make = (t) => new SpeechSynthesisUtterance(t), core = null, onLine = () => {} } = {}) {
    Object.assign(this, { synth, make, core, onLine }); this.q = []; this.buf = ''; this.cur = null; this.held = false; this.enabled = true; this.rate = 1.05; this.pitch = 1; this.gen = 0; this.lock = null;
  }
  get voice() { const all = (this.synth?.getVoices() || []).filter((v) => v.localService && v.lang.toLowerCase().startsWith('tr')); return all.find((v) => /tolga|ahmet/i.test(v.name)) || all[0] || null; }
  get able() { return this.enabled && (!!this.core?.ready || !!this.voice); }
  get speaking() { return !!this.cur?.on && !this.held; }
  /** Sistem sesinin dalgası okunamaz; o zaman hece hızında yumuşak bir nabız verilir. */
  sound() { if (!this.speaking) return [0, 0, 0]; if (this.cur.halt && this.core?.meter) return this.core.sound(); const t = performance.now() / 1000, s = Math.max(0, Math.sin(t * 27)) * (.55 + .45 * Math.sin(t * 5.3)); return [s * .6, s * .7, s * .35]; }
  get busy() { return !!this.cur || this.q.length > 0; }
  feed(t) { if (!this.able && !this.lock) return; const [s, rest] = sentences(this.buf + t); this.buf = rest; this._add(s); }
  flush() { const [s] = sentences(this.buf, true); this.buf = ''; if (this.able || this.lock) this._add(s); }
  say(text) { this.feed(text); this.flush(); }
  _add(s) {
    let add = s.map(speakable).filter(Boolean); if (!add.length) return; if (!this.lock) add = [...ilk(add[0]), ...add.slice(1)];
    // Kimlik kilidi: ses, hız ve motor cevabın ilk cümlesinde seçilir, cevap bitene dek değişmez.
    this.lock ??= { core: !!this.core?.ready, voice: this.core?.ready ? null : this.voice, rate: this.rate, id: null };
    this.q.push(...add.map((text) => ({ text, at: 0, pitch: this.pitch }))); this._next(); this._ahead();
  }
  async _fetch(it, L) {
    for (let i = 0; i < 2; i++) { try { const b = await this.core.load(it.text, L.rate); if (!b.getChannelData || plausible(b, it.text, L.id)) { L.id ??= b.voice; this.hata = 0; return b; } this.neden = 'gelen ses boş ya da kesik'; } catch (e) { this.neden = e?.message || 'bilinmiyor'; } }
    this.hata = (this.hata || 0) + 1; if (this.hata === 2) this.onFail?.(this.neden); return null;
  }
  _load(it) { return it.clip ??= this._fetch(it, this.lock); }
  _ahead() { if (this.lock?.core && this.q[0]) this._load(this.q[0]); }          // sıradaki cümle şimdiden hazırlanır
  _line(it, dur) { this.onLine({ text: it.text, at: it.at, dur, pitch: it.pitch }); }
  _next() {
    if (this.held || this.cur) return;
    if (!this.q.length) { if (this.lock) { this.lock = null; this.onLine(null); } return; }
    const it = this.cur = this.q.shift(), L = this.lock, gen = ++this.gen, end = () => { if (gen === this.gen) { this.cur = null; this._next(); } };
    if (L.core) {
      this._load(it).then((buf) => {
        if (gen !== this.gen) return; it.on = true;
        // Ses gelmezse başka sese GEÇİLMEZ: cümle altyazıyla sürer, sonraki cümle yine denenir.
        if (!buf) { const ms = Math.max(1200, it.text.length * 62); this._line(it, ms / 1000); const t = setTimeout(end, ms); it.halt = () => { clearTimeout(t); return 0; }; return; }
        this._line(it, buf.duration / it.pitch); it.halt = this.core.play(buf, it.at, end, it.pitch); this._ahead();
      });
      return;
    }
    const u = this.make(it.text.slice(it.at)), base = it.at; it.on = true;
    u.voice = L.voice; u.lang = 'tr-TR'; u.rate = L.rate; u.pitch = it.pitch;
    u.onboundary = (e) => { if (gen === this.gen) { it.at = base + e.charIndex; this.onLine({ text: it.text, char: it.at }); } };
    u.onend = u.onerror = end; this.onLine({ text: it.text, char: it.at }); this.synth.speak(u);
  }
  _halt() { this.gen++; const c = this.cur; this.cur = null; if (!c) return null; c.on = false; if (c.halt) { c.at = c.halt(); c.halt = null; } else this.synth?.cancel(); return c; }
  /** Anında sus, yerini hatırla. */
  hold() { if (this.held) return; this.held = true; clearTimeout(this.ht); this.ht = setTimeout(() => this.release(), 45000); this.ht?.unref?.(); const c = this._halt(); if (c) this.q.unshift(c); this.onLine({ hold: true }); }
  release() { clearTimeout(this.ht); if (!this.held) return; this.held = false; this._next(); }
  /** Her şeyi sıfırla: “sesini duyamıyorum” deyince. */
  reset() { this.stop(); this.hata = 0; this.core?.renew?.(); }
  durum() { const c = this.core; return { acik: this.enabled, hazir: !!c?.ready, bekletiliyor: this.held, sirada: this.q.length, motor: c?.ctx?.state || 'yok', yenilendi: c?.yeni || 0, telefonda: !!c?.out, neden: c?.sorun || (this.hata ? this.neden : '') || '' }; }
  stop() { clearTimeout(this.ht); this._halt(); this.q = []; this.buf = ''; this.held = false; this.lock = null; this.onLine(null); }
}
