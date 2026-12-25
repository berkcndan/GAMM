// Altyazı: okunan cümle, sesle aynı anda ilerler. Söz kesilince bekler, cevap bitince kaybolur.
import { $, el } from './dom.js';
import { timing } from './zaman.js';
export class Altyazi {
  constructor() { this.on = true; this.n = $('subtitle'); }
  show(l) {
    if (l?.hold) { this.t0 = null; return; }
    if (!l || !this.on) { this.n.hidden = true; this.cur = null; this.t0 = null; return; }
    if (this.cur !== l.text) { this.cur = l.text; this.words = timing(l.text); this.spans = this.words.map(([w]) => el('span', {}, `${w} `)); this.n.replaceChildren(...this.spans); }
    this.n.hidden = false; this.dur = l.dur; this.at = l.at || 0; this.t0 = l.dur ? performance.now() : null;
    if (l.char !== undefined) this._mark(l.char / Math.max(1, l.text.length)); else if (!this.loop) this._run();
  }
  _run() { this.loop = true; requestAnimationFrame(() => { if (this.t0 && this.cur) this._mark((this.at + (performance.now() - this.t0) / 1000) / this.dur); if (this.cur) this._run(); else this.loop = false; }); }
  _mark(k) { this.words.forEach(([, s], i) => this.spans[i].classList.toggle('on', s <= k)); }
}
