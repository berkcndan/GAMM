// El takibi. İşaret parmağı imleci gezdirir; kısa çimdik = tıkla, çimdikle tut = sürükle, iki elle çimdik = yakınlaş, açık eli savur = kaydır,
// yumrukla tutup çek = sayfayı kaydır. "Elle fare" açıkken aynı hareketler bütün bilgisayarda gerçek fareyi sürer (bridges/el.py).
// Görüntü bu bilgisayardan, hatta bu sayfadan çıkmaz.
import { el } from './dom.js';
import { Efekt } from './efekt.js';
import { KONTROLLER } from './kontroller.js';
import { Glide, Hold, Pinch, Swipe, gesture, reach, read } from './smooth.js';

// Parmak okları: her parmağa bir renk, ucunda ok. İnce ve yarı saydam; hareketin önüne geçmez.
const OKLAR = [[[1, 2, 3, 4], '#ff8a5c'], [[5, 6, 7, 8], '#ffd166'], [[9, 10, 11, 12], '#6fd08c'], [[13, 14, 15, 16], '#5cb8ff'], [[17, 18, 19, 20], '#b48cff']];
const HIT = 'button, a, summary, input, select, textarea, [role=button]';
export class Hands {
  constructor({ video, openCamera, onError, target, onAction, call, onChange }) { Object.assign(this, { video, openCamera, onError, target, onAction, call, onChange }); this.on = this.desk = false; }
  toggle() { return this.on ? this.stop() : this.start(); }
  async start(desk = false) {
    if (!this.on) {
      if (!await fetch('varlik/el/hand_landmarker.task', { method: 'HEAD' }).then((r) => r.ok, () => false)) { this.onMissing?.(); return this.onError('El takibi kurulu değil. Açılan panelde “Kamerayla el takibi”nin yanındaki Kur’a bas.'); }
      if (!await this.openCamera() || this.on) return;
      this.on = true; this.fx = new Efekt(); this.hands = []; this.waiting = true; this.sent = 0; this.fps = 0;
      this.cv = el('canvas', { id: 'hand' }); document.body.append(this.cv);
      this.w = new Worker('js/hand-worker.js', { type: 'module' });
      this.w.onmessage = ({ data }) => this._got(data); this.w.onerror = () => { this.stop(); this.onError('El takibi başlatılamadı.'); };
      this.w.postMessage({ init: true });
      this.timer = setInterval(() => this._tick(), 16);                     // pencere arkadayken de sürer
      const loop = (ms) => { if (!this.on) return; requestAnimationFrame(loop); this._draw(ms / 1000); }; requestAnimationFrame(loop);
    }
    if (desk) await this.setDesk(true);
    this.onChange?.();
  }
  async setDesk(on) {
    if (on && !this.on) return this.start(true);
    try { this.desk = (await this.call('hand.desk', { on })).on; } catch (e) { this.desk = false; this.onError(e.message); }
    this.onChange?.();
  }
  stop() { if (!this.on) return; if (this.desk) this.call('hand.desk', { on: false }).catch(() => {}); this.on = this.desk = false; clearInterval(this.timer); this.w.terminate(); this.cv.remove(); this._hover(null); this.two = null; this.onChange?.(); }
  /** Gerçek fare mi? GAMM öndeyken 3B sahnede iki el gerektiği için sahne kendi yolunu kullanır. */
  get os() { return this.desk && !(document.hasFocus() && this.target()?.grab); }
  _send(what, d = {}) { this.call('hand.do', { what, ...d }).catch((e) => { if (this.desk) { this.desk = false; this.onError(e.message); this.onChange?.(); } }); }
  _got(d) {
    if (!this.on) return;
    this.waiting = false;
    if (d.error) { this.stop(); return this.onError(`El takibi durdu: ${d.error}`); }
    if (d.ready) return;
    this.fps = this.fps * .9 + 100 / Math.max(1, d.t - (this.prev || d.t - 50)); this.prev = d.t;
    this.feed(d.hands, d.sides, d.t / 1000, this.video.videoWidth / this.video.videoHeight || 16 / 9);
  }
  feed(list, sides, t, aspect) {
    const seen = new Set();
    list.forEach((lm, i) => {
      const r = read(lm, aspect); let side = sides[i] || String(i); if (seen.has(side)) side += '2'; seen.add(side);
      let h = this.hands.find((x) => x.side === side);
      if (!h) this.hands.push(h = { side, g: new Glide(), p: new Pinch({ move: .035 }), hold: new Hold(), sw: new Swipe() });
      const g = h.p.held ? null : gesture(lm, aspect), open = g === 'acik' && r.pinch > .6;
      h.lm = lm; h.r = r; h.seen = t; h.c = { x: 1 - (lm[0].x + lm[9].x * 2) / 3, y: (lm[0].y + lm[9].y * 2) / 3 };
      if (!open && g !== 'yumruk') { h.g.push(reach(r.x, .18, .82), reach(r.y, .14, .72), t); h.aim = t; }      // açık el ve yumruk imleci oynatmaz
      if (h.hold.push(g, t) === 'dalga') { this.fx.wave(...(h.avuc || [innerWidth / 2, innerHeight / 2])); this.target()?.wave?.(h.g.goal ? h.g.goal[0] * innerWidth : innerWidth / 2, h.g.goal ? h.g.goal[1] * innerHeight : innerHeight / 2); }
      const s = h.sw.push(h.c.x, h.c.y, open, t); if (s) this._swipe(s);
      if (h.hold.g === 'yumruk' && g === 'yumruk') { h.fy ??= h.c.y; const dy = h.c.y - h.fy; if (h.pull || Math.abs(dy) > .035) { h.pull = true; h.hold.fired = true; h.fy = h.c.y; this._scroll(-dy); } } else { h.fy = undefined; h.pull = false; }
      const k = KONTROLLER.find((q) => q.jest === h.hold.g); if (k && !h.hold.fired && h.hold.held(t) >= k.sure) { h.hold.fired = true; if (h.avuc) this.fx.spark(h.avuc[0], h.avuc[1], 40, 260); this.onAction(k); }
      const e = h.g.goal && h.p.push({ ...r, x: h.g.goal[0], y: h.g.goal[1] }, t); if (e) this._act(e, h, t);
      if (this.os && h.p.held && !h.p.dragging && !h.right && t - h.p.t0 > .8) { h.right = true; if (this._mayClick()) this._send('right', { x: h.p.p0.x, y: h.p.p0.y }); }
    });
    this.hands = this.hands.filter((h) => { const ok = t - h.seen < .25; if (!ok) this._lost(h); return ok; });
    const held = this.hands.filter((h) => h.p.held);
    if (held.length === 2) { const [a, b] = held.map((h) => h.g.goal), q = Math.hypot(a[0] - b[0], a[1] - b[1]), w = Math.atan2(b[1] - a[1], b[0] - a[0]); if (this.two && !this.os) { this.target()?.zoom?.(Math.max(.8, Math.min(1.25, q / this.two[0]))); this.target()?.twist?.(Math.atan2(Math.sin(w - this.two[1]), Math.cos(w - this.two[1]))); } this.two = [Math.max(.02, q), w]; } else this.two = null;
  }
  _lost(h) { if (h.down) { h.down = false; this._send('up'); } if (h.grabbed) { h.grabbed = false; this.target()?.drop?.(h.side, 0, 0); } }      // el kaybolunca hiçbir şey basılı kalmaz
  _mayClick() { const a = document.getElementById('approval'); if (!a || a.hidden || !a.offsetParent && !a.getClientRects().length) return true; this.onError('Onayları elle değil, fareyle ya da klavyeyle ver.'); return false; }
  _act(e, h, t) {
    if (this.os) {
      if (h.right) { if (e.type === 'up' || e.type === 'tap') h.right = false; return; }
      if (e.type === 'drag') { if (!h.down && this._mayClick()) { h.down = true; this._send('down', { x: h.p.p0.x, y: h.p.p0.y }); } }
      else if (e.type === 'up') { if (h.down) { h.down = false; this._send('up'); } }
      else if (e.type === 'tap' && this._mayClick()) this._send('tap', { x: e.x, y: e.y });
      return;
    }
    const x = h.g.goal[0] * innerWidth, y = h.g.goal[1] * innerHeight, T = this.target();
    if (e.type === 'down') { this.fx.spark(x, y); h.grabbed = !this._near(x, y) && !!T?.grab?.(h.side, x, y); return; }
    if (h.grabbed) { if (e.type === 'drag') T?.move?.(h.side, x, y); else { h.grabbed = false; T?.drop?.(h.side, h.g.v[0] * innerWidth, h.g.v[1] * innerHeight); if (e.type === 'tap') T?.tap?.(x, y); } return; }
    if (e.type === 'drag') { if (!this.two) T?.drag?.(e.dx * innerWidth, e.dy * innerHeight); return; }
    if (e.type === 'tap') {
      const px = e.x * innerWidth, py = e.y * innerHeight, n = this._near(px, py) || document.elementFromPoint(px, py);
      if (n?.closest('#approval')) return this.onError('Onayları elle değil, fareyle ya da klavyeyle ver.');      // yanlış algılama onay sayılamaz
      if (n?.matches('canvas')) T?.tap?.(px, py); else { const b = n?.closest(HIT); if (b) { b.click(); if (b.matches('input, textarea, select')) b.focus(); } }
    }
  }
  /** İmlecin altındaki ya da hemen yanındaki düğme: elle nişan almak fareden zordur. */
  _near(x, y) { for (const r of [0, 14, 26]) for (let a = 0; a < (r ? 8 : 1); a++) { const b = document.elementFromPoint(x + r * Math.cos(a * Math.PI / 4), y + r * Math.sin(a * Math.PI / 4))?.closest?.(HIT); if (b) return b; } return null; }
  _hover(b) { if (b === this.hov) return; this.hov?.classList.remove('el-ustu'); this.hov = b; b?.classList.add('el-ustu'); }
  _scrollable() { const p = this.hands.find((h) => h.g.goal)?.g.goal, at = p ? document.elementFromPoint(p[0] * innerWidth, p[1] * innerHeight) : null; for (let n = at; n && n !== document.body; n = n.parentElement) if (n.scrollHeight > n.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(n).overflowY)) return n; return document.querySelector('.sheet') || document.getElementById('stream'); }
  _scroll(d) { if (this.desk && !document.hasFocus()) this._send('scroll', { n: d }); else this._scrollable()?.scrollBy({ top: d * innerHeight * 2.2 }); }
  _swipe(d) {
    if (this.desk && !document.hasFocus()) return this._send('swipe', { dir: d });
    const T = this.target(); if (T?.swipe) return T.swipe(d);
    if (d === 'yukari' || d === 'asagi') return this._scrollable()?.scrollBy({ top: (d === 'yukari' ? .75 : -.75) * innerHeight, behavior: 'smooth' });      // eli yukarı savur = sayfa aşağı iner
    const m = document.getElementById('menu'); if (m && m.hidden === (d === 'sag')) document.getElementById('plus').click();
  }
  _tick() {
    if (!this.on) return; const t = performance.now() / 1000;
    if (!this.waiting && this.video.readyState >= 2 && t - this.sent > .034) {                // önceki bitmeden yenisi gitmez
      this.waiting = true; this.sent = t;
      createImageBitmap(this.video, { resizeWidth: 480, resizeHeight: Math.round(480 * this.video.videoHeight / this.video.videoWidth) }).then((frame) => { if (this.on) this.w.postMessage({ frame, t: performance.now() }, [frame]); else frame.close(); }, () => { this.waiting = false; });
    }
    const dt = Math.min(.05, t - (this.lt || t)); this.lt = t; for (const h of this.hands) h.at = h.g.at(t, dt);
    const h = this.os && this.hands.find((q) => q.at && t - q.aim < .2 && (!q.p.held || q.down)); if (!h) return;      // çimdik otururken imleç donar, tık kaymaz
    if (!this.mv || Math.hypot(h.at[0] - this.mv[0], h.at[1] - this.mv[1]) > .0006) { this.mv = [...h.at]; this._send('move', { x: h.at[0], y: h.at[1] }); }
  }
  _arrows(x, h, W, H) {
    if (!h.lm) return; const vw = this.video.videoWidth || 16, vh = this.video.videoHeight || 9, k = Math.max(W / vw, H / vh);      // görüntü ekranı kırparak doldurur
    h.sm = h.sm ? h.sm.map((p, i) => [p[0] + (h.lm[i].x - p[0]) * .45, p[1] + (h.lm[i].y - p[1]) * .45]) : h.lm.map((p) => [p.x, p.y]);
    const P = h.sm.map(([a, b]) => [W / 2 + (.5 - a) * vw * k, H / 2 + (b - .5) * vh * k]), size = Math.hypot(P[0][0] - P[9][0], P[0][1] - P[9][1]), w = Math.max(2, Math.min(5, size * .028)); h.avuc = [(P[0][0] + P[9][0] * 2) / 3, (P[0][1] + P[9][1] * 2) / 3]; h.boy = size;
    x.save(); x.globalAlpha = document.body.classList.contains('staged') ? .35 : .8; x.lineCap = x.lineJoin = 'round'; x.lineWidth = w;
    for (const [ids, col] of OKLAR) {
      x.strokeStyle = x.fillStyle = col; x.beginPath(); x.moveTo(...P[0]); for (const i of ids) x.lineTo(...P[i]); x.stroke();
      const [a, b] = [P[ids[2]], P[ids[3]]], q = Math.atan2(b[1] - a[1], b[0] - a[0]), s = w * 3.2, tip = [b[0] + Math.cos(q) * s, b[1] + Math.sin(q) * s];
      x.beginPath(); x.moveTo(...tip); for (const d of [2.5, -2.5]) x.lineTo(tip[0] + Math.cos(q + d) * s * 1.25, tip[1] + Math.sin(q + d) * s * 1.25); x.closePath(); x.fill();
    }
    x.restore();
  }
  _draw(t) {
    const c = this.cv, x = c.getContext('2d'); if (c.width !== innerWidth || c.height !== innerHeight) { c.width = innerWidth; c.height = innerHeight; }
    x.clearRect(0, 0, c.width, c.height); let hov = null; const os = this.os, now = performance.now() / 1000;
    for (const h of this.hands) this._arrows(x, h, c.width, c.height);
    const dt = Math.min(.05, t - (this.ft || t)), acik = (h) => !h.p.held && h.hold.g === 'acik'; this.ft = t; for (const h of this.hands) if (h.avuc && acik(h) && h.hold.held(now) > .5) this.fx.flame(h.avuc[0], h.avuc[1] - h.boy * .3, h.boy * .8, dt);      // açık avuç: mühür ve alev
    this.fx.draw(x, dt, getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#ff9d5c', this.hands.filter((h) => h.avuc).map((h) => ({ id: h.side, x: h.avuc[0], y: h.avuc[1], r: h.boy * 1.25, open: acik(h) ? 1 : 0 })), []);
    for (const h of this.hands) {
      if (!h.at) continue; const px = h.at[0] * c.width, py = h.at[1] * c.height, held = h.p.held, aim = now - h.aim < .2;
      if (!os && aim) { if (!h.grabbed) hov ||= this._near(px, py); x.beginPath(); x.arc(px, py, held ? 7 : 11, 0, 7); x.lineWidth = 2.5; x.strokeStyle = '#0b0c0fb0'; x.fillStyle = '#ffffff'; if (held) x.fill(); x.stroke(); x.beginPath(); x.arc(px, py, held ? 7 : 9, 0, 7); x.strokeStyle = '#ffffff'; x.stroke(); }
      const k = KONTROLLER.find((q) => q.jest === h.hold.g), q = k && !h.hold.fired ? h.hold.held(now) / k.sure : 0; if (q < .3) continue;      // yalnızca basılı tutma süresi
      const cx = h.c.x * c.width, cy = h.c.y * c.height; x.lineWidth = 4; x.strokeStyle = '#ffffff40'; x.beginPath(); x.arc(cx, cy, 34, 0, 7); x.stroke(); x.strokeStyle = '#ffffff'; x.beginPath(); x.arc(cx, cy, 34, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, q)); x.stroke();
      x.font = '600 15px "Segoe UI", sans-serif'; x.textAlign = 'center'; x.strokeStyle = '#0b0c0fd0'; x.strokeText(k.ad, cx, cy - 46); x.fillStyle = '#ece8e1'; x.fillText(k.ad, cx, cy - 46);
    }
    this._hover(hov);
  }
}
