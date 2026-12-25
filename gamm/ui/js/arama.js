// Gelen arama ve alarm ekranı. Ses WebAudio ile üretilir, dosya indirmez.
import { btn, el } from './dom.js';
export class Arama {
  constructor(ctx) { this.ctx = ctx; this.n = null; ctx.on('remind.due', (d) => this.show(d)); ctx.on('remind.closed', (d) => d.id === this.id && this.hide()); ctx.on('call.state', (d) => (d.on ? (d.phone === 'web' ? 0 : d.phone ? this.phone() : this.talk()) : this.over())); }
  /** Görüşme: mikrofon ve ses açılır, kapanınca eski hâline döner. */
  talk() {
    const { ctx } = this, t0 = Date.now(), time = el('small', {}, '00:00'), note = el('small', { className: 'bad' }); this.over(); ctx.tts.enabled = true; this.was = ctx.voice.on; ctx.voice.start().then(() => { if (!ctx.voice.on) note.textContent = 'Mikrofon açılamadı, yazarak konuşabilirsin.'; });
    this.c = el('div.gorusme', { role: 'status', 'aria-label': 'Görüşme' }, el('b', {}, 'GAMM ile görüşme'), time, note, btn('Kapat', () => ctx.call('remind.hangup').catch(() => this.over()), '.sm')); document.body.append(this.c); document.body.classList.add('gorusmede');
    this.clock = setInterval(() => { const s = Math.floor((Date.now() - t0) / 1000); time.textContent = [s / 60, s % 60].map((x) => String(Math.floor(x)).padStart(2, '0')).join(':'); }, 500);
  }
  /** Telefonda konuşuluyor: bilgisayar susar, mikrofonu açmaz. */
  phone() {
    const { ctx } = this; this.over(); ctx.tts.stop(); ctx.tts.enabled = false; this.was = ctx.voice.on; if (this.was) ctx.voice.stop(); this.tel = true;
    this.c = el('div.gorusme', { role: 'status', 'aria-label': 'Telefon görüşmesi' }, el('b', {}, 'Telefonda konuşuyoruz'), btn('Kapat', () => ctx.call('phone.hangup').catch(() => this.over()), '.sm')); document.body.append(this.c);
  }
  over() {
    if (this.tel) { this.tel = false; this.c?.remove(); this.c = null; this.ctx.tts.enabled = this.ctx.prefs.speak; if (this.was) this.ctx.voice.start(); return; }
    if (!this.c) return; const { ctx } = this; clearInterval(this.clock); this.c.remove(); this.c = null; document.body.classList.remove('gorusmede'); if (!this.was) ctx.voice.stop();
    const back = () => (ctx.tts.busy && !this.c ? setTimeout(back, 300) : !this.c && (ctx.tts.enabled = ctx.prefs.speak)); setTimeout(back, 900);      // vedası yarıda kesilmesin
  }
  _tone(call) {
    const a = this.ac ??= new AudioContext(), bip = (f, t, d, v = .16) => { const o = a.createOscillator(), g = a.createGain(); o.type = 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .03); g.gain.exponentialRampToValueAtTime(.0008, t + d); o.connect(g).connect(a.destination); o.start(t); o.stop(t + d); }; a.resume();
    const ring = () => { const t = a.currentTime + .02; if (call) [0, .22, .44, 1, 1.22, 1.44].forEach((s, i) => bip([659, 784, 988][i % 3], t + s, .5)); else [0, .3, .6].forEach((s) => bip(880, t + s, .22, .13)); }; ring(); clearInterval(this.timer); this.timer = setInterval(ring, call ? 2600 : 1700);
  }
  show(d) {
    this.hide(); const call = d.kind === 'arama', { ctx } = this; this.id = d.id; ctx.shellFront?.(); this._tone(call);
    const done = (ok) => { this.hide(); if (!call) return; ctx.call('remind.answer', { id: d.id, ok }).catch(() => {}); };
    this.n = el(`div.arama${call ? '.cagri' : ''}`, { role: 'alertdialog', 'aria-label': call ? 'GAMM arıyor' : 'Hatırlatma' }, el('small', {}, call ? 'GAMM arıyor' : 'Hatırlatma'), el('h2', {}, call ? 'Açınca konuşabilirsiniz' : d.text), el('div.row', {}, call ? [btn('Aç', () => done(true), '.main'), btn('Reddet', () => done(false))] : btn('Tamam', () => done(true), '.main'))); document.body.append(this.n); this.n.querySelector('button').focus();
    if (!call) this.auto = setTimeout(() => this.hide(), 60000);
  }
  hide() { clearInterval(this.timer); clearTimeout(this.auto); this.n?.remove(); this.n = null; this.id = null; }
}
