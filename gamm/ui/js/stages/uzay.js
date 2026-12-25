// Uzay: gezegenleri çimdikle (ya da fareyle) tut, taşı, iki elle büyüt, fırlat. Yumruk -> açma dalgası hepsini savurur.
import { btn, el } from '../dom.js';
import { T, View } from '../view3d.js';
import { ANA, step } from '../yorunge.js';
export default async function (root, ctx) {
  document.body.classList.add('wide'); const bodies = ANA.map((a, i) => ({ ...a, x: a.orbit * Math.cos(i * 1.9), y: a.orbit * Math.sin(i * 1.9) * .55, vx: 0, vy: 0, s: 1, a: i * 1.9, free: false }));
  const v = new View(root, { fov: 40, onZoom: (f) => { const b = held.size ? [...held.values()][0].b : pick; if (b) b.s = Math.max(.4, Math.min(4, b.s * f)); }, tick }); v.cam.position.z = 15; v.scene.background = new T.Color('#07080b');
  const held = new Map(); let pick = null; const ray = (x, y) => { const [a, b] = v.ndc(x, y), h = Math.tan(20 * Math.PI / 180) * 15; return [a * h * v.cam.aspect, b * h]; };
  const stars = new Float32Array(2400).map(() => (Math.random() - .5) * 60); for (let i = 2; i < stars.length; i += 3) stars[i] = -12 - Math.random() * 20; const sg = new T.BufferGeometry(); sg.setAttribute('position', new T.BufferAttribute(stars, 3)); v.scene.add(new T.Points(sg, new T.PointsMaterial({ color: '#b9c2d6', size: .06 })));
  const sun = new T.Mesh(new T.SphereGeometry(1.05, 40, 28), new T.MeshBasicMaterial({ color: '#ffb35c' })); v.scene.add(sun, new T.PointLight('#fff1dc', 160), new T.AmbientLight('#3a4258', 1.4));
  for (const b of bodies) { const m = new T.Mesh(new T.SphereGeometry(b.r, 36, 24), new T.MeshStandardMaterial({ color: b.color, roughness: .85 })); if (b.ring) { const g = new T.Mesh(new T.RingGeometry(b.r * 1.35, b.r * 2.1, 64), new T.MeshBasicMaterial({ color: '#cbb58a', side: T.DoubleSide, transparent: true, opacity: .6 })); g.rotation.x = 1.25; m.add(g); } b.m = m; v.scene.add(m); const p = []; for (let i = 0; i <= 96; i++) p.push(new T.Vector3(b.orbit * Math.cos(i / 96 * 6.2832), b.orbit * Math.sin(i / 96 * 6.2832) * .55, -.02)); v.scene.add(new T.Line(new T.BufferGeometry().setFromPoints(p), new T.LineBasicMaterial({ color: '#2a3040' }))); }
  v.labels(bodies.map((b) => ({ text: b.name, pos: b.m.position })));
  function tick(dt) { const h = Math.tan(20 * Math.PI / 180) * 15; for (const b of bodies) { step(b, dt, h * v.cam.aspect, h, [...held.values()].some((q) => q.b === b)); b.m.position.set(b.x, b.y, 0); b.m.scale.setScalar(b.s); b.m.rotation.y += dt * .5; } }
  const near = (x, y) => bodies.map((b) => [b, Math.hypot(b.x - x, b.y - y) - b.r * b.s]).sort((a, b) => a[1] - b[1])[0];
  const api = { zoom: v.api.zoom,
    grab(id, sx, sy) { const [x, y] = ray(sx, sy), [b, d] = near(x, y); if (d > .7) return false; held.set(id, { b, dx: b.x - x, dy: b.y - y }); pick = b; b.free = true; b.vx = b.vy = 0; return true; },
    move(id, sx, sy) { const q = held.get(id); if (!q) return; const [x, y] = ray(sx, sy); q.b.x = x + q.dx; q.b.y = y + q.dy; },
    drop(id, vx, vy) { const q = held.get(id); held.delete(id); if (!q) return; const k = 2 * Math.tan(20 * Math.PI / 180) * 15 / v.h; q.b.vx = Math.max(-26, Math.min(26, vx * k)); q.b.vy = Math.max(-26, Math.min(26, -vy * k)); },
    wave(sx, sy) { const [x, y] = ray(sx, sy); for (const b of bodies) { const dx = b.x - x, dy = b.y - y, d = Math.max(.6, Math.hypot(dx, dy)); b.free = true; b.vx += dx / d * 22 / d; b.vy += dy / d * 22 / d; } } };
  let last = null; const cv = v.cv; cv.onpointerdown = (e) => { if (api.grab('fare', e.clientX, e.clientY)) { cv.setPointerCapture(e.pointerId); last = [e.clientX, e.clientY, performance.now(), 0, 0]; } };
  cv.onpointermove = (e) => { if (!last) return; const t = performance.now(), dt = Math.max(4, t - last[2]) / 1000; last = [e.clientX, e.clientY, t, last[3] * .5 + (e.clientX - last[0]) / dt * .5, last[4] * .5 + (e.clientY - last[1]) / dt * .5]; api.move('fare', e.clientX, e.clientY); };
  cv.onpointerup = cv.onpointercancel = () => { if (last) { const old = performance.now() - last[2] > 90; api.drop('fare', old ? 0 : last[3], old ? 0 : last[4]); } last = null; }; cv.ondblclick = (e) => api.wave(e.clientX, e.clientY);
  root.append(el('div.side', { style: 'bottom:auto' }, el('h3', {}, 'Uzay'), el('p', {}, 'Bir gezegeni çimdikle ya da fareyle tut; taşı, fırlat. İki elle ya da tekerlekle büyüt. Yumruğunu açınca hepsi savrulur (fareyle çift tık).'), el('div.row', {}, btn('Yörüngeye döndür', () => bodies.forEach((b) => { b.back = true; b.s = 1; }), '.sm'), ctx.hands.on ? '' : btn('El takibini aç', () => ctx.hands.toggle(), '.sm')), el('p', { style: 'margin-top:8px' }, 'Boyut ve uzaklıklar gerçek ölçekte değildir.')));
  const done = () => v.close(); done.api = api; return done;
}
