// El takibi: çimdikle tut-sürükle, kısa çimdik = tıkla, iki elle çimdik = yakınlaş; basılı tutulan jestler kontroller.js'ten.
// Görüntü bu bilgisayardan, hatta bu sayfadan çıkmaz.
import { el } from './dom.js';
import { Efekt } from './efekt.js';
import { KONTROLLER } from './kontroller.js';
import { Glide, Hold, Pinch, gesture, read } from './smooth.js';

export class Hands {
  constructor({ video, openCamera, onError, target, onAction }) { Object.assign(this, { video, openCamera, onError, target, onAction }); this.on = false; }
  toggle() { return this.on ? this.stop() : this.start(); }
  async start() {
    if (this.on) return;
    if (!await fetch('varlik/el/hand_landmarker.task', { method: 'HEAD' }).then((r) => r.ok, () => false)) return this.onError('El takibi kurulu değil. Panel > GAMM bölümünden kurabilirsin.');
    if (!await this.openCamera() || this.on) return;
    this.on = true; this.hands = []; this.fx = new Efekt(); this.waiting = true; this.sent = 0; this.fps = 0;
    this.cv = el('canvas', { id: 'hand' }); document.body.append(this.cv);
    this.w = new Worker('js/hand-worker.js', { type: 'module' });
    this.w.onmessage = ({ data }) => this._got(data); this.w.onerror = () => { this.stop(); this.onError('El takibi başlatılamadı.'); };
    this.w.postMessage({ init: true });
    const loop = (ms) => { if (!this.on) return; requestAnimationFrame(loop); this._draw(ms / 1000); }; requestAnimationFrame(loop);
  }
  stop() { if (!this.on) return; this.on = false; this.w.terminate(); this.cv.remove(); this.two = null; }
  _got(d) {
    if (!this.on) return;
    this.waiting = false;
    if (d.error) { this.stop(); return this.onError(`El takibi durdu: ${d.error}`); }
    if (d.ready) return;
    this.fps = this.fps * .9 + 100 / Math.max(1, d.t - (this.prev || d.t - 50)); this.prev = d.t;
    const t = d.t / 1000, aspect = this.video.videoWidth / this.video.videoHeight || 16 / 9, seen = new Set();
    d.hands.forEach((lm, i) => {
      const r = read(lm, aspect); let side = d.sides[i] || String(i); if (seen.has(side)) side += '2'; seen.add(side);
      let h = this.hands.find((x) => x.side === side);
      if (!h) this.hands.push(h = { side, g: new Glide(), p: new Pinch(), hold: new Hold() });
      h.g.push(r.x, r.y, t); h.r = r; h.seen = t; h.c = { x: 1 - (lm[0].x + lm[9].x * 2) / 3, y: (lm[0].y + lm[9].y * 2) / 3 }; h.size = Math.hypot((lm[0].x - lm[9].x) * aspect, lm[0].y - lm[9].y);
      const ev = h.hold.push(h.p.held ? null : gesture(lm, aspect), t); if (ev === 'dalga') { this.fx.wave(h.c.x * innerWidth, h.c.y * innerHeight); this.target()?.wave?.(h.c.x * innerWidth, h.c.y * innerHeight); }
      const k = KONTROLLER.find((q) => q.jest === h.hold.g); if (k && !h.hold.fired && h.hold.held(t) >= k.sure) { h.hold.fired = true; this.fx.spark(h.c.x * innerWidth, h.c.y * innerHeight, 40, 260); this.onAction(k); }
      const e = h.p.push({ ...r, x: h.g.goal[0], y: h.g.goal[1] }, t);
      if (e) this._act(e, h);
    });
    this.hands = this.hands.filter((h) => t - h.seen < .25);
    const held = this.hands.filter((h) => h.p.held);
    if (held.length === 2) { const q = Math.hypot(held[0].g.goal[0] - held[1].g.goal[0], held[0].g.goal[1] - held[1].g.goal[1]); if (this.two) this.target()?.zoom?.(Math.max(.8, Math.min(1.25, q / this.two))); this.two = Math.max(.02, q); } else this.two = null;
  }
  _act(e, h) {
    const x = h.g.goal[0] * innerWidth, y = h.g.goal[1] * innerHeight, T = this.target();
    if (e.type === 'down') { this.fx.spark(x, y); h.grabbed = !!T?.grab?.(h.side, x, y); return; }
    if (h.grabbed) { if (e.type === 'drag') T?.move?.(h.side, x, y); else { h.grabbed = false; T?.drop?.(h.side, h.g.v[0] * innerWidth, h.g.v[1] * innerHeight); } return; }
    if (e.type === 'drag') { if (!this.two) T?.drag?.(e.dx * innerWidth, e.dy * innerHeight); return; }
    if (e.type === 'tap') {
      const px = e.x * innerWidth, py = e.y * innerHeight, n = document.elementFromPoint(px, py);
      if (n?.closest('#approval')) return this.onError('Onayları elle değil, fareyle ya da klavyeyle ver.');      // yanlış algılama onay sayılamaz
      if (n?.matches('canvas')) this.target()?.tap?.(px, py); else n?.closest('button, a, summary, input, select')?.click();
    }
  }
  _draw(t) {
    const dt = Math.min(.05, t - (this.lt || t)); this.lt = t;
    if (!this.waiting && this.video.readyState >= 2 && t - this.sent > .038) {                // algılama en çok ~25 fps; önceki bitmeden yenisi gitmez
      this.waiting = true; this.sent = t;
      createImageBitmap(this.video, { resizeWidth: 480, resizeHeight: Math.round(480 * this.video.videoHeight / this.video.videoWidth) }).then((frame) => { if (this.on) this.w.postMessage({ frame, t: performance.now() }, [frame]); else frame.close(); }, () => { this.waiting = false; });
    }
    const c = this.cv, x = c.getContext('2d');
    if (c.width !== innerWidth || c.height !== innerHeight) { c.width = innerWidth; c.height = innerHeight; }
    x.clearRect(0, 0, c.width, c.height);
    const col = getComputedStyle(document.documentElement).getPropertyValue('--accent');
    for (const h of this.hands) {
      const p = h.g.at(t, dt); if (!p) continue;
      const px = p[0] * c.width, py = p[1] * c.height, held = h.p.held, tr = h.trail ||= [];
      tr.push([px, py]); if (tr.length > 18) tr.shift();
      x.lineCap = 'round'; x.strokeStyle = col;
      for (let i = 1; i < tr.length; i++) { x.globalAlpha = i / tr.length * .5; x.lineWidth = i / tr.length * (held ? 9 : 5); x.beginPath(); x.moveTo(...tr[i - 1]); x.lineTo(...tr[i]); x.stroke(); }
      x.globalAlpha = 1; x.lineWidth = 2; x.beginPath(); x.arc(px, py, held ? 9 : 10 + 14 * Math.min(1, h.r.pinch), 0, 7); x.stroke();
      if (held) { x.fillStyle = col; x.fill(); }
    }
    const live = this.hands.filter((h) => h.c).map((h) => { h.sx = (h.sx ?? h.c.x) + (h.c.x - (h.sx ?? h.c.x)) * (1 - Math.exp(-dt / .06)); h.sy = (h.sy ?? h.c.y) + (h.c.y - (h.sy ?? h.c.y)) * (1 - Math.exp(-dt / .06)); return { id: h.side, h, x: h.sx * c.width, y: h.sy * c.height, r: Math.max(46, h.size * c.height * 1.15), open: h.hold.g === 'acik' ? 1 : 0 }; });
    for (const l of live) if (l.h.hold.g === 'acik' && l.h.hold.held(t) > .5) this.fx.flame(l.x, l.y - l.r * .3, l.r, dt);
    const rings = live.flatMap((l) => { const k = KONTROLLER.find((q) => q.jest === l.h.hold.g), q = k && !l.h.hold.fired ? l.h.hold.held(t) / k.sure : 0; return q > .25 ? [{ x: l.x, y: l.y, r: l.r * .8, k: Math.min(1, q), text: k.ad }] : []; });
    this.fx.draw(x, dt, col, live, rings);
  }
}
