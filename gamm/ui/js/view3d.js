// 3B sahnelerin ortak zemini: çizim, fare/dokunma/tekerlek, etiketler, temizlik.
import * as T from '../vendor/three.module.min.js';
import { el } from './dom.js';
export { T };

export class View {
  constructor(root, { fov = 40, onDrag, onZoom, onTap, tick }) {
    this.root = root; this.tick = tick; this.cv = el('canvas.stage3d', { tabIndex: 0 }); root.append(this.cv);
    this.r = new T.WebGLRenderer({ canvas: this.cv, antialias: true, alpha: true, powerPreference: 'low-power' });
    this.r.setPixelRatio(Math.min(devicePixelRatio, 2)); this.r.setClearColor(0x0b0c0f, 1);
    this.cv.addEventListener('webglcontextlost', (e) => { e.preventDefault(); if (this.on) dispatchEvent(new Event('gamm-3b-dustu')); });
    this.scene = new T.Scene(); this.cam = new T.PerspectiveCamera(fov, 1, .01, 200); this.pins = []; this.on = true;
    this.api = { drag: onDrag, zoom: onZoom, tap: (x, y) => onTap?.(...this.ndc(x, y)) };
    const p = new Map(); let gap = 0, moved = 0;
    this.cv.onpointerdown = (e) => { this.cv.setPointerCapture(e.pointerId); p.set(e.pointerId, [e.clientX, e.clientY]); if (p.size === 1) moved = 0; gap = 0; };
    this.cv.onpointermove = (e) => { const q = p.get(e.pointerId); if (!q) return; const dx = e.clientX - q[0], dy = e.clientY - q[1]; p.set(e.pointerId, [e.clientX, e.clientY]); moved += Math.abs(dx) + Math.abs(dy);
      if (p.size === 1) onDrag?.(dx, dy); else { const [a, b] = [...p.values()], g = Math.hypot(a[0] - b[0], a[1] - b[1]); if (gap) onZoom?.(g / gap); gap = g; } };
    this.cv.onpointerup = this.cv.onpointercancel = (e) => { if (p.size === 1 && moved < 6 && e.type === 'pointerup') this.api.tap(e.clientX, e.clientY); p.delete(e.pointerId); gap = 0; };
    this.cv.addEventListener('wheel', (e) => { e.preventDefault(); onZoom?.(Math.exp(-e.deltaY * .0015)); }, { passive: false });
    this.cv.onkeydown = (e) => { const k = { ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40] }[e.key]; if (k) { onDrag?.(...k); e.preventDefault(); } if (e.key === '+') onZoom?.(1.15); if (e.key === '-') onZoom?.(.87); };
    this.ro = new ResizeObserver(() => this.size()); this.ro.observe(root); this.size();
    let last = 0; const loop = (ms) => { if (!this.on) return; requestAnimationFrame(loop); if (document.hidden) return; const dt = Math.min(.05, (ms - last) / 1000); last = ms; this.tick?.(dt, ms / 1000); this.r.render(this.scene, this.cam); this._pins(); }; requestAnimationFrame(loop);
  }
  size() { const w = this.root.clientWidth, h = this.root.clientHeight; if (!w || !h) return; this.r.setSize(w, h, false); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.w = w; this.h = h; }
  ndc(x, y) { const b = this.cv.getBoundingClientRect(); return [(x - b.left) / b.width * 2 - 1, 1 - (y - b.top) / b.height * 2]; }
  ray(x, y) { const r = new T.Raycaster(); r.setFromCamera(new T.Vector2(x, y), this.cam); return r; }
  /** items: [{text, pos: Vector3, hide?: () => bool}] — çakışan etiketler gizlenir, sıra önceliktir. */
  labels(items) { this.pins.forEach((p) => p.n.remove()); this.pins = items.map((i) => ({ ...i, n: el('span.pin', {}, i.text) })); this.root.append(...this.pins.map((p) => p.n)); this.pins.forEach((p) => { p.w = p.n.offsetWidth; }); }
  _pins() {
    const used = [], v = this._v ||= new T.Vector3();
    for (const p of this.pins) {
      v.copy(p.pos).project(this.cam); const x = (v.x + 1) / 2 * this.w + 8, y = (1 - v.y) / 2 * this.h - 11;
      const hide = v.z > 1 || p.hide?.() || x < 0 || y < 0 || x > this.w || y > this.h || used.some((u) => x < u[0] + u[2] && x + p.w > u[0] && Math.abs(y - u[1]) < 24);
      if (p.off !== hide) { p.n.style.visibility = hide ? 'hidden' : 'visible'; p.off = hide; }
      if (!hide) { used.push([x, y, p.w]); p.n.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; }
    }
  }
  static free(o) { o.traverse((c) => { c.geometry?.dispose(); for (const m of [c.material].flat()) m?.dispose?.(); }); o.removeFromParent(); }
  close() { this.on = false; this.ro.disconnect(); View.free(this.scene); this.r.dispose(); this.r.forceContextLoss(); }
}
