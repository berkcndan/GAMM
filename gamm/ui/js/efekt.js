// El efektleri: alev ve kıvılcım, mühür halkaları, yumruk -> açma dalgası, basılı tutma halkası. Tek tuval, toplamalı ışık.
const TAU = Math.PI * 2;
export class Efekt {
  constructor() { this.p = []; this.waves = []; this.seal = new Map(); }
  spark(x, y, n = 14, v = 160) { for (let i = 0; i < n; i++) { const a = Math.random() * TAU, s = v * (.3 + Math.random()); this.p.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life: 1, fade: 2, r: 2.4, g: 180, hot: true }); } }
  flame(x, y, r, dt) { const n = Math.min(7, Math.ceil(120 * dt)); for (let i = 0; i < n; i++) this.p.push({ x: x + (Math.random() - .5) * r * .7, y: y + (Math.random() - .3) * r * .2, vx: (Math.random() - .5) * 34, vy: -90 - Math.random() * 130, life: 1, fade: 1.5 + Math.random(), r: r * (.16 + Math.random() * .13), g: -40, hot: false }); }
  wave(x, y) { this.waves.push({ x, y, t: 0 }); this.spark(x, y, 46, 420); }
  /** hands: [{id, x, y, r, open: 0..1, spin}], ring: [{x, y, r, k: 0..1, text}] */
  draw(c, dt, color, hands, rings) {
    c.save(); c.globalCompositeOperation = 'lighter'; if (this.p.length > 700) this.p.splice(0, this.p.length - 700);
    this.p = this.p.filter((q) => (q.life -= dt * q.fade) > 0);
    for (const q of this.p) { q.x += q.vx * dt; q.y += q.vy * dt; q.vy += q.g * dt; q.vx *= 1 - dt; const k = q.life; c.globalAlpha = q.hot ? k : k * .15; c.fillStyle = q.hot || k > .85 ? '#ffd98a' : k > .5 ? '#ff9a34' : '#e0481c'; c.beginPath(); c.arc(q.x, q.y, q.hot ? q.r : q.r * (.35 + .65 * k), 0, TAU); c.fill(); }
    for (const h of hands) { const s = this.seal.get(h.id) || { k: 0, a: 0 }; s.k += ((h.open || 0) - s.k) * (1 - Math.exp(-dt / .16)); s.a += dt * .9; this.seal.set(h.id, s); if (s.k > .02) this._seal(c, h.x, h.y, h.r * (1 + .25 * (1 - s.k)), s, color); }
    for (const id of this.seal.keys()) if (!hands.some((h) => h.id === id)) this.seal.delete(id);
    this.waves = this.waves.filter((w) => (w.t += dt / .75) < 1);
    for (const w of this.waves) for (const [d, l] of [[0, 9], [.12, 4], [.22, 2]]) { const t = w.t - d; if (t <= 0) continue; c.globalAlpha = (1 - t) * .8; c.strokeStyle = color; c.lineWidth = l * (1 - t) + .5; c.beginPath(); c.arc(w.x, w.y, 30 + 520 * (1 - (1 - t) ** 3), 0, TAU); c.stroke(); }
    c.restore(); c.globalAlpha = 1;
    for (const r of rings) { c.lineWidth = 5; c.strokeStyle = '#ffffff30'; c.beginPath(); c.arc(r.x, r.y, r.r, 0, TAU); c.stroke(); c.strokeStyle = color; c.beginPath(); c.arc(r.x, r.y, r.r, -TAU / 4, -TAU / 4 + TAU * r.k); c.stroke(); c.font = '600 15px "Segoe UI", sans-serif'; c.textAlign = 'center'; c.lineWidth = 4; c.strokeStyle = '#0b0c0fd0'; c.strokeText(r.text, r.x, r.y - r.r - 12); c.fillStyle = '#ece8e1'; c.fillText(r.text, r.x, r.y - r.r - 12); }
  }
  _seal(c, x, y, r, s, color) {
    c.save(); c.translate(x, y); c.globalAlpha = s.k * .75; c.strokeStyle = color; c.lineWidth = 2;
    for (const q of [1, .9, .62]) { c.beginPath(); c.arc(0, 0, r * q, 0, TAU); c.stroke(); }
    for (const [n, q, dir] of [[4, .9, 1], [3, .62, -1.6]]) { c.save(); c.rotate(s.a * dir); for (let k = 0; k < 2; k++) { c.beginPath(); for (let i = 0; i <= n; i++) { const a = TAU * i / n + k * Math.PI / n; c.lineTo(Math.cos(a) * r * q, Math.sin(a) * r * q); } c.stroke(); } c.restore(); }
    c.rotate(-s.a * .6); for (let i = 0; i < 24; i++) { c.rotate(TAU / 24); c.beginPath(); c.moveTo(r * .92, 0); c.lineTo(r * (i % 3 ? .955 : .99), 0); c.stroke(); } c.restore();
  }
}
