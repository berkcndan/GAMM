// Gelen arama ve alarm ekranı. Ses WebAudio ile üretilir, dosya indirmez.
import { btn, el } from './dom.js';
export class Arama {
  constructor(ctx) { this.ctx = ctx; this.n = null; ctx.on('remind.due', (d) => this.show(d)); ctx.on('remind.closed', (d) => d.id === this.id && this.hide()); }
  _tone(call) {
    const a = this.ac ??= new AudioContext(), bip = (f, t, d, v = .16) => { const o = a.createOscillator(), g = a.createGain(); o.type = 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .03); g.gain.exponentialRampToValueAtTime(.0008, t + d); o.connect(g).connect(a.destination); o.start(t); o.stop(t + d); }; a.resume();
    const ring = () => { const t = a.currentTime + .02; if (call) [0, .22, .44, 1, 1.22, 1.44].forEach((s, i) => bip([659, 784, 988][i % 3], t + s, .5)); else [0, .3, .6].forEach((s) => bip(880, t + s, .22, .13)); }; ring(); clearInterval(this.timer); this.timer = setInterval(ring, call ? 2600 : 1700);
  }
  show(d) {
    this.hide(); const call = d.kind === 'arama', { ctx } = this; this.id = d.id; ctx.shellFront?.(); this._tone(call);
    const done = (ok) => { this.hide(); if (!call) return; ctx.call('remind.answer', { id: d.id, ok }).catch(() => {}); };
    this.n = el(`div.arama${call ? '.cagri' : ''}`, { role: 'alertdialog', 'aria-label': call ? 'GAMM arıyor' : 'Hatırlatma' }, el('small', {}, call ? 'GAMM arıyor' : 'Hatırlatma'), el('h2', {}, call ? 'Efendim, önemli bir şey var' : d.text), el('div.row', {}, call ? [btn('Aç', () => done(true), '.main'), btn('Reddet', () => done(false))] : btn('Tamam', () => done(true), '.main'))); document.body.append(this.n); this.n.querySelector('button').focus();
    if (!call) this.auto = setTimeout(() => this.hide(), 60000);
  }
  hide() { clearInterval(this.timer); clearTimeout(this.auto); this.n?.remove(); this.n = null; this.id = null; }
}
