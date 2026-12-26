// Konuşma algılama ve lafa girme mantığı. Tarayıcıya bağımlı değildir; node ile test edilir.
export const FRAME_MS = 20;

export class Vad {
  constructor({ onset = 60, bargeOnset = 80, pause = 200, end = 480, min = 160, max = 20000, learn = 240 } = {}) {
    Object.assign(this, { onset, bargeOnset, pause, end, min, max, learn });
    this.quiet = []; this.echo = []; this.recent = []; this.age = 0; this.reset(); this.spokeFor = 0; this.gain = 1.8; this.base = 0;
  }
  reset() { this.active = false; this.paused = false; this.loud = 0; this.silent = 0; this.voiced = 0; this.len = 0; this.peak = 0; }
  static pct(a, p) { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(s.length * p))]; }
  // Zemin gürültüsü: sessiz anlar + son 1,5 sn'nin en alçak %10'u (fan açılırsa "konuşma" sonsuza dek sürmesin).
  get floor() { return Math.max(this.base, this.quiet.length < 5 ? .004 : Vad.pct(this.quiet, .2), this.recent.length < 75 ? 0 : Vad.pct(this.recent, .1)); }
  get threshold() { return Math.max(.01, this.floor * 3); }
  // GAMM konuşurken eşik, mikrofona dönen kendi sesinin üstüne çıkar.
  get bargeThreshold() { return Math.max(.015, this.threshold, Vad.pct(this.echo, .9) * this.gain); }
  /** Yanlış alarm: bu odada yankı güçlü, eşiği biraz yükselt (kekeleme döngüsü olmasın). */
  falseAlarm() { this.gain = Math.min(5, this.gain * 1.4); this.reset(); }
  /** Uzun "konuşma" boş çıktı: odada sürekli bir ses var (televizyon, müzik, fan). Zemini ona çıkar; gerçek söz duyulunca geri iner. */
  noise() { this.base = Math.min(.03, Math.max(this.base, Vad.pct(this.recent, .5))); }
  heard() { this.base *= .5; }
  isVoice(rms) { return rms > this.threshold; }

  /** Bir 20 ms'lik kare. speaking: GAMM şu an sesli konuşuyor mu. -> start|pause|resume|end|drop|null */
  push(rms, speaking = false) {
    this.spokeFor = speaking ? this.spokeFor + FRAME_MS : 0;
    if (!speaking) { this.echo.length = 0; this.recent.push(rms); if (this.recent.length > 75) this.recent.shift(); }
    if ((this.age += FRAME_MS) <= 200) { this.quiet.push(rms); return null; }        // mikrofon yeni açıldı: odayı dinle
    if (!this.active) {
      const hot = speaking ? this.spokeFor > this.learn && rms > this.bargeThreshold : this.isVoice(rms);
      this.loud = hot ? this.loud + FRAME_MS : Math.max(0, this.loud - FRAME_MS);
      if (!hot) { const h = speaking ? this.echo : this.quiet; h.push(rms); if (h.length > 75) h.shift(); }
      if (this.loud < (speaking ? this.bargeOnset : this.onset)) return null;
      this.reset(); this.active = true; this.peak = rms; this.voiced = FRAME_MS;
      return 'start';
    }
    this.len += FRAME_MS;
    this.peak = Math.max(this.peak * .995, rms);
    if (rms > Math.max(this.threshold * .7, this.peak * .12)) {
      this.voiced += FRAME_MS; this.silent = 0;
      if (this.paused) { this.paused = false; return 'resume'; }
    } else {
      this.silent += FRAME_MS;
      this.quiet.push(rms); if (this.quiet.length > 75) this.quiet.shift();
    }
    if (this.silent >= this.end || this.len >= this.max) { const ok = this.voiced >= this.min; this.reset(); return ok ? 'end' : 'drop'; }
    if (!this.paused && this.silent >= this.pause) { this.paused = true; return 'pause'; }
    return null;
  }
}

// Lafa girme: ÖNCE sus, SONRA doğrula. Ses kesilince mikrofon da sessizleşiyorsa duyulan kendi yankımızdı.
export class Barge {
  /** Ses kesik kalır; gerçekten kullanıcıysa son kararı döküm verir (voice.js). */
  constructor(tts, { tail = 120, window = 200, ratio = .6 } = {}) { Object.assign(this, { tts, tail, window, ratio }); this.on = false; }
  begin() { this.on = true; this.t = 0; this.hits = 0; this.n = 0; this.tts.hold(); }
  /** -> 'commit' (gerçek kullanıcı) | 'echo' (yanlış alarm, konuşma sürer) | null */
  push(voice) {
    if (!this.on) return null;
    this.t += FRAME_MS;
    if (this.t <= this.tail) return null;
    this.n++; if (voice) this.hits++;
    if (this.t < this.tail + this.window) return null;
    this.on = false;
    if (this.hits / this.n >= this.ratio) return 'commit';
    this.tts.release(); return 'echo';
  }
}
