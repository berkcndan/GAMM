// 3B atölye: çimdikle tut-taşı, iki elle büyüt ve çevir, boşlukta kalemle çiz, sözle nesne yaptır, 3B yazıcı için indir.
import { btn, el } from '../dom.js';
import { T, View } from '../view3d.js';
import { pack, tara, unpack } from '../tarama-ekran.js';

const RAD = Math.PI / 180, ADLAR = { kup: 'Küp', kure: 'Küre', silindir: 'Silindir', koni: 'Koni', halka: 'Halka' };
const GEO = { kup: () => new T.BoxGeometry(1, 1, 1), kure: () => new T.SphereGeometry(.5, 40, 28), silindir: () => new T.CylinderGeometry(.5, .5, 1, 40), koni: () => new T.ConeGeometry(.5, 1, 40), halka: () => new T.TorusGeometry(.36, .14, 20, 48) };
const tube = (pts) => { const v = pts.map((p) => new T.Vector3(...p)); return new T.TubeGeometry(new T.CatmullRomCurve3(v), Math.min(600, v.length * 4), .07, 10); };
/** Bütün parçalar tek ikili STL: 1 birim = 10 mm, z yukarı. */
export function stl(meshes) {
  const tris = []; const v = new T.Vector3();
  for (const m of meshes) { m.updateMatrixWorld(true); const g = m.geometry.index ? m.geometry.toNonIndexed() : m.geometry, p = g.attributes.position; for (let i = 0; i < p.count; i += 3) { const t = []; for (let k = 0; k < 3; k++) { v.fromBufferAttribute(p, i + k).applyMatrix4(m.matrixWorld); t.push(v.x * 10, -v.z * 10, v.y * 10); } tris.push(t); } }
  const b = new DataView(new ArrayBuffer(84 + tris.length * 50)); b.setUint32(80, tris.length, true);
  tris.forEach((t, i) => { const o = 84 + i * 50, a = [t[3] - t[0], t[4] - t[1], t[5] - t[2]], c = [t[6] - t[0], t[7] - t[1], t[8] - t[2]], n = [a[1] * c[2] - a[2] * c[1], a[2] * c[0] - a[0] * c[2], a[0] * c[1] - a[1] * c[0]], l = Math.hypot(...n) || 1; n.forEach((x, k) => b.setFloat32(o + k * 4, x / l, true)); t.forEach((x, k) => b.setFloat32(o + 12 + k * 4, x, true)); });
  return b.buffer;
}
export default async function (root, ctx, arg) {
  document.body.classList.add('wide'); const first = await ctx.call('shape.view'); let color = first.colors[4], pen = false, pick = null, undo = [], alive = true, timer = null, dist = 9, th = .6, ph = .42, tth = th, tph = ph;
  const turn = (dx, dy) => { tth = th = th - dx * .006; tph = ph = Math.max(-.2, Math.min(1.5, ph + dy * .006)); };
  const v = new View(root, { fov: 45, onDrag: turn, onZoom: (f) => zoom(f), tick }), all = new T.Group(), held = new Map(), at = new T.Vector3(0, 1, 0); v.scene.add(all);
  const grid = new T.GridHelper(12, 24, '#3a3f4c', '#1d2029'), sun = new T.DirectionalLight('#fff4e6', 2.2); sun.position.set(4, 8, 6); v.scene.add(grid, sun, new T.HemisphereLight('#cfd8ea', '#2a2420', 1.3));
  function tick(dt) { const k = 1 - Math.exp(-dt / .12); th += (tth - th) * k; ph += (tph - ph) * k; v.cam.position.set(at.x + dist * Math.cos(ph) * Math.sin(th), at.y + dist * Math.sin(ph), at.z + dist * Math.cos(ph) * Math.cos(th)); v.cam.lookAt(at); }
  const cache = new Map(), scanGeo = (m) => { const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(m.pos, 3)); g.setAttribute('color', new T.BufferAttribute(Float32Array.from(m.col, (c) => (c / 255) ** 2.2), 3)); g.setIndex(new T.BufferAttribute(m.idx, 1)); g.computeVertexNormals(); return g; };
  const make = (i) => { const scan = i.t === 'tarama', m = new T.Mesh(scan ? new T.BufferGeometry() : i.t === 'cizgi' ? tube(i.pts) : GEO[i.t](), new T.MeshStandardMaterial({ color: i.c, roughness: scan ? .8 : .55, vertexColors: scan })); if (scan) (async () => { try { await null; if (!cache.has(i.id)) cache.set(i.id, unpack(await ctx.call('shape.mesh_get', { id: i.id }))); if (alive && m.parent) m.geometry = scanGeo(cache.get(i.id)); } catch (e) { if (alive) ctx.toast(e.message); } })(); m.position.set(...(i.t === 'cizgi' && !i.p ? [0, 0, 0] : i.p)); m.rotation.set(...i.r.map((x) => x * RAD)); m.scale.set(...i.s); m.userData = { t: i.t, pts: i.pts, id: i.id }; all.add(m); return m; };
  const dump = () => all.children.filter((m) => !m.userData.taslak).map((m) => ({ t: m.userData.t, ...(m.userData.pts ? { pts: m.userData.pts } : {}), ...(m.userData.id ? { id: m.userData.id } : {}), p: m.position.toArray(), r: [m.rotation.x, m.rotation.y, m.rotation.z].map((x) => x / RAD), s: m.scale.toArray(), c: `#${m.material.color.getHexString()}` }));
  const load = (list) => { select(null); [...all.children].forEach(View.free); list.forEach(make); };
  const mark = () => { undo.push(JSON.stringify(dump())); if (undo.length > 40) undo.shift(); };
  const save = () => { clearTimeout(timer); timer = setTimeout(() => ctx.call('shape.save', { items: dump() }).catch((e) => ctx.toast(e.message)), 500); info(); };
  function select(m) { if (pick) pick.material.emissive.set(0); pick = m; if (m) m.material.emissive.set('#3a2a18'); info(); }
  function add(t) { mark(); const n = all.children.length, m = make({ t, p: [(n % 5 - 2) * .35, .5, (n % 3 - 1) * .35], r: [0, 0, 0], s: [1, 1, 1], c: color }); select(m); save(); }
  function zoom(f) { if (pick && held.size) { const k = Math.max(.05 / Math.min(...pick.scale), Math.min(20 / Math.max(...pick.scale), f)); pick.scale.multiplyScalar(k); } else dist = Math.max(2.5, Math.min(30, dist / f)); }
  const plane = (x, y, p) => { const [a, b] = v.ndc(x, y), n = v.cam.getWorldDirection(new T.Vector3()); return v.ray(a, b).ray.intersectPlane(new T.Plane().setFromNormalAndCoplanarPoint(n, p), new T.Vector3()); };
  function hit(x, y) {
    const r = v.ray(...v.ndc(x, y)).intersectObjects(all.children)[0]; if (r) return r.object; const b = v.cv.getBoundingClientRect(), q = new T.Vector3();      // elle nişan için yakındaki de sayılır
    return all.children.map((m) => { q.copy(m.position).project(v.cam); return [m, Math.hypot((q.x + 1) / 2 * b.width + b.left - x, (1 - q.y) / 2 * b.height + b.top - y)]; }).filter((q) => q[1] < 42 && !q[0].userData.pts).sort((a, b) => a[1] - b[1])[0]?.[0] || null;
  }
  const api = { drag: turn, zoom,
    twist(a) { if (pick && held.size) pick.rotateOnWorldAxis(v.cam.getWorldDirection(new T.Vector3()), a); },
    grab(id, x, y) {
      if (pen) { const p = plane(x, y, at); if (!p) return false; mark(); held.set(id, { pts: [p.toArray()] }); return true; }
      const m = hit(x, y) || (held.size ? pick : null); if (!m) return false; if (!held.size) mark(); select(m);
      const p = plane(x, y, m.position); held.set(id, { m, off: m.position.clone().sub(p) }); return true;
    },
    move(id, x, y) {
      const h = held.get(id); if (!h) return;
      if (h.pts) { const p = plane(x, y, at)?.toArray(), q = h.pts.at(-1); if (!p || Math.hypot(...p.map((n, i) => n - q[i])) < .05 || h.pts.length >= 400) return; h.pts.push(p); if (h.m) View.free(h.m); h.m = make({ t: 'cizgi', pts: h.pts, r: [0, 0, 0], s: [1, 1, 1], c: color }); h.m.userData.taslak = true; return; }
      if ([...held.keys()][0] !== id) return; const p = plane(x, y, h.m.position); if (p) h.m.position.copy(p.add(h.off)).clampScalar(-20, 20);      // ikinci el yalnızca büyütür ve çevirir
    },
    drop(id) { const h = held.get(id); if (!h) return; held.delete(id); if (h.pts) { if (h.m) { delete h.m.userData.taslak; select(h.m); } else undo.pop(); } for (const q of held.values()) if (q.m && !q.pts) q.off.set(0, 0, 0); save(); },
    tap(x, y) { select(hit(x, y)); },
    swipe(d) { if (d === 'sag') tth += Math.PI / 4; if (d === 'sol') tth -= Math.PI / 4; if (d === 'yukari') tph = Math.min(1.5, tph + .4); if (d === 'asagi') tph = Math.max(-.2, tph - .4); },
    show: (a) => { if (a?.text) draft(a.text); if (a?.scan) scan(); } };
  const base = { d: v.cv.onpointerdown, m: v.cv.onpointermove, u: v.cv.onpointerup }; let mouse = false;
  v.cv.onpointerdown = (e) => { if (api.grab('fare', e.clientX, e.clientY)) { mouse = true; v.cv.setPointerCapture(e.pointerId); } else base.d(e); };
  v.cv.onpointermove = (e) => (mouse ? api.move('fare', e.clientX, e.clientY) : base.m(e)); v.cv.onpointerup = v.cv.onpointercancel = (e) => { if (mouse) { mouse = false; api.drop('fare'); } else base.u(e); };
  v.cv.addEventListener('keydown', (e) => { if (e.key === 'Delete') del(); if (e.ctrlKey && e.key === 'z') back(); });
  const del = () => { if (!pick) return; mark(); const m = pick; select(null); View.free(m); save(); }, back = () => { if (undo.length) { load(JSON.parse(undo.pop())); save(); } };
  const copy = () => { if (!pick) return; mark(); const i = dump()[all.children.indexOf(pick)]; i.p[0] += .6; select(make(i)); save(); };
  const paint = (c) => { color = c; if (pick) { mark(); pick.material.color.set(c); save(); } [...colors.children].forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.c === c))); };
  function download() { if (!all.children.length) return ctx.toast('Önce bir şekil ekle.'); const a = el('a', { href: URL.createObjectURL(new Blob([stl(all.children)], { type: 'model/stl' })), download: 'gamm-sekil.stl' }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); }
  async function draft(text) { say.textContent = 'Kuruyorum…'; try { const r = await ctx.call('shape.draft', { text }); if (!alive) return; mark(); if (!r.add) load(r.items); else select(make(r.items[0])); save(); } catch (e) { if (alive) { info(); ctx.toast(e.message); } } }
  let scanning = false; async function scan() { if (scanning) return; scanning = true; try { const m = await tara(root, ctx); if (!m || !alive) return; const id = await ctx.call('shape.mesh_put', pack(m)); if (!alive) return; cache.set(id, unpack(pack(m))); mark(); select(make({ t: 'tarama', id, p: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1], c: '#ffffff' })); save(); ctx.toast(m.cover < .82 ? 'Model hazır ama nesne dönerken kaymış olabilir; daha düzgün çevirip yeniden dene.' : 'Model hazır. İçi görünmeyen çukurlar dolu çıkar.'); } catch (e) { ctx.toast(e.message); } finally { scanning = false; } }
  const say = el('p', { role: 'status' }), penB = btn('Kalem', () => { pen = !pen; penB.setAttribute('aria-pressed', String(pen)); info(); }, '.sm'), ask = el('input', { type: 'text', placeholder: 'Örneğin: kırmızı araba', 'aria-label': 'Ne yapayım?', maxLength: 300 });
  const colors = el('div.row', {}, first.colors.map((c) => el('button.renk', { type: 'button', style: `background:${c}`, 'aria-label': `Renk ${c}`, 'data-c': c, 'aria-pressed': String(c === color), onclick: () => paint(c) })));
  function info() { say.textContent = pen ? 'Kalem açık: çimdikle ve havada çiz.' : pick ? 'Tut ve taşı. İki elle tutunca büyür ve döner.' : `${all.children.length} parça. Elini savurunca sahne döner.`; }
  root.append(el('div.side.sekil', { style: 'bottom:auto;max-height:calc(100% - 60px)' }, el('h3', {}, '3B atölye'), el('form.row', { onsubmit: (e) => { e.preventDefault(); if (ask.value.trim()) draft(ask.value.trim()); } }, ask, btn('Yap', () => ask.form.requestSubmit(), '.sm')), el('div.row', {}, Object.entries(ADLAR).map(([t, ad]) => btn(ad, () => add(t), '.sm')), penB), colors,
    el('div.row', {}, btn('Kopyala', copy, '.sm'), btn('Sil', del, '.sm'), btn('Geri al', back, '.sm'), btn('Temizle', () => { if (all.children.length) { mark(); load([]); save(); } }, '.sm'), btn('STL indir', download, '.sm'), btn('Kamerayla tara', scan, '.sm.main'), ctx.hands.on ? '' : btn('El takibini aç', () => ctx.hands.start(), '.sm')), say));
  load(first.items); info(); if (arg?.text) draft(arg.text); if (arg?.scan) scan();
  const done = () => { alive = false; clearTimeout(timer); ctx.call('shape.save', { items: dump() }).catch(() => {}); v.close(); }; done.api = api; return done;
}
