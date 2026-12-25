// El hareketi: algılama 10-25 fps gelir, çizim ekran hızındadır. Aradaki farkı burası kapatır. Tarayıcısız test edilir.
export class OneEuro {                                   // yavaşken titremeyi, hızlıyken gecikmeyi azaltır
  constructor({ min = 1.4, beta = 6, d = 1 } = {}) { Object.assign(this, { min, beta, d }); this.x = null; }
  static a(cut, dt) { const r = 2 * Math.PI * cut * dt; return r / (r + 1); }
  push(x, t) {
    if (this.x === null) { this.x = x; this.dx = 0; this.t = t; return x; }
    const dt = Math.max(.001, t - this.t); this.t = t;
    this.dx += OneEuro.a(this.d, dt) * ((x - this.x) / dt - this.dx);
    return (this.x += OneEuro.a(this.min + this.beta * Math.abs(this.dx), dt) * (x - this.x));
  }
}
/** Son iki örnek arasında akıcı ilerler; veri gecikirse kısa süre tahmin eder, sonra durur. Zıplama yok. */
export class Glide {
  constructor(tau = .045) { this.tau = tau; this.fx = new OneEuro(); this.fy = new OneEuro(); this.pos = null; this.v = [0, 0]; }
  push(x, y, t) {
    const p = [this.fx.push(x, t), this.fy.push(y, t)];
    if (this.goal) { const dt = Math.max(.01, t - this.t); this.v = [0, 1].map((i) => Math.max(-3, Math.min(3, (p[i] - this.goal[i]) / dt))); }
    this.goal = p; this.t = t; this.pos ??= [...p];
  }
  at(t, dt) {
    if (!this.pos) return null;
    const lead = Math.min(Math.max(0, t - this.t), .06), k = 1 - Math.exp(-dt / this.tau);
    for (const i of [0, 1]) this.pos[i] += k * (this.goal[i] + this.v[i] * lead - this.pos[i]);
    return this.pos;
  }
}
const D = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
/** 21 eklem noktasından: işaretçi konumu (aynalı) ve çimdik oranı. */
export function read(lm, aspect = 16 / 9) {
  const p = lm.map((q) => ({ x: q.x * aspect, y: q.y })), size = Math.max(.02, D(p[0], p[9]));
  return { x: 1 - (lm[4].x + lm[8].x) / 2, y: (lm[4].y + lm[8].y) / 2, pinch: D(p[4], p[8]) / size };
}
/** Bir elin çimdik durumu: açık -> tut -> (sürükle | dokun). Eşikler farklıdır; sınırda titremez. */
export class Pinch {
  constructor({ on = .28, off = .42, move = .025, tap = .45 } = {}) { Object.assign(this, { on, off, move, tapS: tap }); this.held = false; }
  push(r, t) {
    if (!this.held && r.pinch < this.on) { this.held = true; this.t0 = t; this.p0 = this.last = r; this.dragging = false; return { type: 'down' }; }
    if (!this.held) return null;
    if (r.pinch > this.off) { this.held = false; return !this.dragging && t - this.t0 < this.tapS ? { type: 'tap', x: this.p0.x, y: this.p0.y } : { type: 'up' }; }
    if (!this.dragging && Math.hypot(r.x - this.p0.x, r.y - this.p0.y) > this.move) this.dragging = true;
    if (!this.dragging) return null;
    const e = { type: 'drag', dx: r.x - this.last.x, dy: r.y - this.last.y }; this.last = r; return e;
  }
}
/** Jest: 21 noktadan. basparmak | zafer | yumruk | acik | isaret | null */
export function gesture(lm, aspect = 16 / 9) {
  const p = lm.map((q) => ({ x: q.x * aspect, y: q.y })), w = p[0], up = [[8, 6], [12, 10], [16, 14], [20, 18]].map(([t, j]) => D(p[t], w) > D(p[j], w) * 1.12), size = Math.max(.02, D(p[0], p[9])), n = up.filter(Boolean).length;
  const thumb = D(p[4], p[9]) > size * .75 && D(p[4], p[17]) > size * 1.05;
  if (n === 4) return 'acik'; if (up[0] && up[1] && !up[2] && !up[3]) return D(p[8], p[12]) > size * .3 ? 'zafer' : null;
  if (n === 0) return thumb && p[4].y < p[5].y - size * .35 && p[4].y < p[9].y - size * .35 ? 'basparmak' : !thumb ? 'yumruk' : null;
  return up[0] && n === 1 ? 'isaret' : null;
}
/** Jestin yerleşmesi: kısa titremeler elenir; basılı tutma süresi ve yumruk -> açma anı buradan çıkar. */
export class Hold {
  constructor(settle = .12) { this.settle = settle; this.g = null; this.t = 0; this.next = null; this.nt = 0; this.fired = false; this.fist = -9; }
  push(g, t) {
    if (g !== this.g) { if (g !== this.next) { this.next = g; this.nt = t; } if (t - this.nt < this.settle) return null; const was = this.g; if (was === 'yumruk') this.fist = t; this.g = g; this.t = this.nt; this.fired = false; return g === 'acik' && t - this.fist < .45 ? 'dalga' : null; }
    this.next = g; return null;
  }
  held(t) { return this.g ? t - this.t : 0; }
}
/** Kaydırma: açık eli hızla savurma. Eli geri getirme hareketi ters yönde kaydırma sayılmaz. -> 'sag' | 'sol' | 'yukari' | 'asagi' | null */
export class Swipe {
  constructor({ x = .2, y = .26, win = .34, cool = .55, back = 1.3 } = {}) { Object.assign(this, { gx: x, gy: y, win, cool, back }); this.q = []; this.openT = -9; this.last = null; this.t = -9; }
  push(x, y, open, t) {
    if (open) this.openT = t;
    if (t - this.openT > .16) { this.q = []; return null; }                 // hızlı harekette görüntü bulanır: kısa kopma hoş görülür
    this.q.push([x, y, t]); while (t - this.q[0][2] > this.win) this.q.shift();
    if (t - this.t < this.cool) return null;
    const [x0, y0] = this.q[0], dx = x - x0, dy = y - y0, yan = Math.abs(dx) > Math.abs(dy) * 1.6, dik = Math.abs(dy) > Math.abs(dx) * 1.6;
    const d = yan && Math.abs(dx) > this.gx ? (dx > 0 ? 'sag' : 'sol') : dik && Math.abs(dy) > this.gy ? (dy > 0 ? 'asagi' : 'yukari') : null;
    if (!d) return null;
    const ters = { sag: 'sol', sol: 'sag', yukari: 'asagi', asagi: 'yukari' }[d];
    this.q = [[x, y, t]]; if (this.last === ters && t - this.t < this.back) { this.t = t - this.cool; this.last = null; return null; }
    this.last = d; this.t = t; return d;
  }
}
/** Kameranın orta bölgesi bütün ekrana karşılık gelir; köşelere uzanmak için kolu sonuna kadar açmak gerekmez. */
export const reach = (v, lo, hi) => Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
