// Dünya + Tanrı'nın Gözü: olaylar, taramalar, işaretler ve filtreler tek kürede.
import { btn, el } from '../dom.js';
import { circle, toLatLon, toVec, turn } from '../geo.js';
import { T, View } from '../view3d.js';

const LAYER = { isaret: ['İşaretlerim', '#ff9d5c'], kisi: ['Kişiler', '#7cc7d9'], deprem: ['Depremler', '#ff6b5e'], olay: ['Doğa olayları', '#e8c268'], sehir: ['Şehirler', '#8f97a8'] };
let atlas = null;
const saved = { off: new Set() };

export default async function (root, ctx, arg) {
  atlas ??= await fetch('data/world.json').then((r) => r.json());
  document.body.classList.add('wide');
  let data = await ctx.call('world.view'), lat = 39, lon = 35, dist = 3.1, goal = null, vel = [0, 0], sweep = null, sel = null, scan = null;
  const v = new View(root, { tick, onDrag: (dx, dy) => { const k = (dist - 1) * .1; goal = null; vel = [-dx * k, dy * k]; lon += vel[0]; lat = Math.max(-85, Math.min(85, lat + vel[1])); },
    onZoom: (f) => { dist = Math.max(1.12, Math.min(4, 1 + (dist - 1) / f)); if (goal) goal[2] = dist; }, onTap: tap });
  const vec = (a, b, r) => new T.Vector3(...toVec(a, b, r));
  const ball = new T.Mesh(new T.SphereGeometry(.995, 64, 48), new T.MeshBasicMaterial({ color: '#12151c' }));
  const seg = (rings, r, color, opacity) => { const p = []; for (const l of rings) for (let i = 0; i + 3 < l.length; i += 2) p.push(...toVec(l[i + 1], l[i], r), ...toVec(l[i + 3], l[i + 2], r)); const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); return new T.LineSegments(g, new T.LineBasicMaterial({ color, transparent: true, opacity })); };
  const grid = []; for (let a = -60; a <= 60; a += 30) { const l = []; for (let b = -180; b <= 180; b += 4) l.push(b, a); grid.push(l); } for (let b = -180; b < 180; b += 30) { const l = []; for (let a = -88; a <= 88; a += 4) l.push(b, a); grid.push(l); }
  v.scene.add(ball, seg(atlas.lines, 1, '#6f7a90', .9), seg(grid, .998, '#2a2d35', .6));
  const glow = new T.Mesh(new T.SphereGeometry(1.06, 48, 32), new T.ShaderMaterial({ side: T.BackSide, transparent: true, depthWrite: false, uniforms: { c: { value: new T.Color(ctx.prefer().color) } }, vertexShader: 'varying vec3 n;void main(){n=normalize(normalMatrix*normal);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'uniform vec3 c;varying vec3 n;void main(){gl_FragColor=vec4(c,pow(max(0.,-n.z)*1.6,3.)*.5);}' }));
  v.scene.add(glow);
  let dots = new T.Group(), ring = null; v.scene.add(dots);

  const items = () => [...data.marks, ...data.people, ...Object.values(data.feeds).flatMap((f) => f.items)].filter((i) => !saved.off.has(i.layer));
  const facing = (p) => () => p.dot(v.cam.position) < 1 + .13 * (dist - 1);                      // kürenin arka yüzündekiler gizli
  let band = -1, sets = [], at = 0;
  function place() {                                                              // işaretler ekranda hep benzer boyda
    at = dist; const o = new T.Object3D(), k = Math.min(1, (dist - 1) / 2);
    for (const [m, l] of sets) { l.forEach((i, n) => { const p = vec(i.lat, i.lon, 1.003 + n * 1e-6); o.position.copy(p); o.lookAt(p.clone().multiplyScalar(2)); o.scale.setScalar(k * .012 * (i.mag ? .5 + Math.max(0, i.mag - 2) * .6 : 1.3)); o.updateMatrix(); m.setMatrixAt(n, o.matrix); }); m.instanceMatrix.needsUpdate = true; }
  }
  function draw() {
    View.free(dots); dots = new T.Group(); v.scene.add(dots); sets = [];
    const it = items();
    for (const [k, [, color]] of Object.entries(LAYER)) {
      const l = it.filter((i) => i.layer === k); if (!l.length) continue;
      const m = new T.InstancedMesh(new T.CircleGeometry(1, 20), new T.MeshBasicMaterial({ color, transparent: true, opacity: .85, side: T.DoubleSide, depthWrite: false }), l.length);
      m.frustumCulled = false; sets.push([m, l]); dots.add(m);
    }
    place(); label();
  }
  function label() {
    band = dist < 1.35 ? 3 : dist < 1.8 ? 2 : dist < 2.6 ? 1 : 0;
    const own = [...items()].sort((a, b) => (b.mag || 9) - (a.mag || 9)).slice(0, 60).map((i) => { const pos = vec(i.lat, i.lon, 1.01); return { text: i.mag ? `${i.mag.toFixed(1).replace('.', ',')} ${i.name}` : i.name, pos, hide: facing(pos) }; });
    const c = saved.off.has('sehir') ? [] : (band ? atlas.places.filter((p) => p[5] > [0, 3e6, 6e5, 5e4][band] && Math.abs(p[3] - lat) < 60 && Math.abs(turn(lon, p[4])) < 80).slice(0, 90).map((p) => [p[0], p[3], p[4]]) : atlas.countries.slice().sort((a, b) => Math.abs(a[1] - 40) - Math.abs(b[1] - 40)).slice(0, 110)).map(([t, a, b]) => { const pos = vec(a, b, 1.003); return { text: t, pos, hide: facing(pos) }; });
    v.labels([...own, ...c]);
  }
  function tick(dt, t) {
    if (goal) { const k = 1 - Math.exp(-dt / .3); lat += (goal[0] - lat) * k; lon += turn(lon, goal[1]) * k; dist += (goal[2] - dist) * k; if (Math.abs(goal[0] - lat) < .02 && Math.abs(turn(lon, goal[1])) < .02) goal = null; }
    else { vel = vel.map((x) => x * Math.exp(-dt / .25)); lon += vel[0] * dt * 8; lat = Math.max(-85, Math.min(85, lat + vel[1] * dt * 8)); }
    v.cam.position.set(...toVec(lat, lon, dist)); v.cam.lookAt(0, 0, 0);
    if (Math.abs(Math.log((dist - 1) / (at - 1 || 1))) > .08) place();
    if (ring) ring.material.opacity = .55 + .3 * Math.sin(t * 2);
    if (sweep) { sweep.t += dt / 1.6; const r = sweep.km * (sweep.t % 1); sweep.line.geometry.setFromPoints(circle(sweep.lat, sweep.lon, Math.max(1, r)).map(([a, b]) => vec(a, b, 1.005))); sweep.line.material.opacity = 1 - (sweep.t % 1); if (sweep.t > 2) { View.free(sweep.line); sweep = null; } }
    const b = dist < 1.35 ? 3 : dist < 1.8 ? 2 : dist < 2.6 ? 1 : 0; if (b !== band || (b && (Math.abs(lat - (tick.lat ?? 999)) > 12 || Math.abs(turn(lon, tick.lon ?? 0)) > 16))) { tick.lat = lat; tick.lon = lon; label(); }
  }
  const fly = (a, b, d = 1.9) => { goal = [a, b, d]; };
  function tap(x, y) {
    const hit = v.ray(x, y).intersectObject(ball)[0]; if (!hit) return;
    const [a, b] = toLatLon(hit.point.toArray()), near = items().map((i) => [i, vec(i.lat, i.lon, 1).distanceTo(hit.point)]).sort((p, q) => p[1] - q[1])[0];
    choose(near && near[1] < .02 * (dist - 1) + .006 ? near[0] : { lat: a, lon: b });
  }
  function choose(s) { sel = s; if (ring) View.free(ring); ring = new T.Line(new T.BufferGeometry().setFromPoints(circle(s.lat, s.lon, 90 * (dist - 1) + 15, 40).map(([a, b]) => vec(a, b, 1.006))), new T.LineBasicMaterial({ color: '#ece8e1', transparent: true })); v.scene.add(ring); side(); }
  async function doScan(r) {
    const s = sel; ctx.scan(3200); if (sweep) View.free(sweep.line);
    sweep = { lat: s.lat, lon: s.lon, km: r, t: 0, line: new T.Line(new T.BufferGeometry(), new T.LineBasicMaterial({ color: '#7cc7d9', transparent: true })) }; v.scene.add(sweep.line);
    scan = await ctx.call('world.scan', { lat: s.lat, lon: s.lon, km: r }); side();
  }
  const run = (p) => p.catch((e) => ctx.toast(e.message));
  const panel = el('div.side'); root.append(panel);
  function side() {
    const q = el('input.field', { type: 'search', placeholder: 'Şehir ya da ülke ara', 'aria-label': 'Yer ara' }), note = el('input.field', { placeholder: 'İşaretin adı', 'aria-label': 'İşaretin adı' }), R = saved.r || 300;
    const r = el('select.field.narrow', { 'aria-label': 'Tarama yarıçapı', onchange: (e) => { saved.r = +e.target.value; } }, [100, 300, 1000, 3000].map((x) => el('option', { value: x, selected: x === R }, `${x} km`)));
    panel.replaceChildren(...[
      el('form', { onsubmit: (e) => { e.preventDefault(); run(ctx.call('world.find', { q: q.value }).then((p) => { if (!p) return ctx.toast('Bu yeri haritamda bulamadım.'); fly(p.lat, p.lon, 1.5); choose(p); })); } }, q),
      sel ? [el('h3', {}, sel.name || 'Seçilen nokta'), el('p', {}, [sel.country, sel.detail, sel.note, `${sel.lat.toFixed(2)}, ${sel.lon.toFixed(2)}`].filter(Boolean).join(' · ')),
        sel.layer === 'isaret' ? btn('İşareti sil', () => run(ctx.call('world.remove', { id: sel.id, name: sel.name }).then(() => { sel = null; side(); })), '.sm')
          : sel.layer ? '' : el('form.row', { onsubmit: (e) => { e.preventDefault(); run(ctx.call('world.add', { name: note.value || sel.name || '', lat: sel.lat, lon: sel.lon }).then((m) => { sel = m; side(); })); } }, note, el('button.btn.sm', {}, 'İşaretle')),
        el('div.row', { style: 'margin-top:8px' }, btn('Çevresini tara', () => run(doScan(+r.value)), '.sm'), r)] : el('p', { style: 'margin-top:10px' }, 'Bir noktaya tıkla: işaretle ya da çevresini tara.'),
      scan ? [el('h3', {}, `${scan.near.name} çevresi, ${scan.radius} km`), scan.hits.length ? '' : el('p', {}, 'Açık katmanlarda kayıt yok.'), ...scan.hits.slice(0, 12).map((h) => el('div.item', {}, el('button.pick', { onclick: () => { fly(h.lat, h.lon, 1.4); choose(h); } }, h.name, el('small', {}, `${h.km} km · ${LAYER[h.layer][0]}${h.detail ? ` · ${h.detail}` : ''}`)))),
        scan.missing.length ? el('p', {}, `Taramaya girmeyen katmanlar: ${scan.missing.join(', ')}.`) : ''] : '',
      el('h3', {}, 'Katmanlar'),
      ...Object.entries(LAYER).map(([k, [t, c]]) => { const f = Object.entries(data.feeds).find(([, x]) => x.layer === k), n = f ? f[1].items.length : k === 'isaret' ? data.marks.length : k === 'kisi' ? data.people.length : null;
        return el('div.check', {}, el('input', { type: 'checkbox', id: `l-${k}`, checked: !saved.off.has(k), onchange: (e) => { e.target.checked ? saved.off.delete(k) : saved.off.add(k); draw(); } }), el('label', { htmlFor: `l-${k}`, style: 'flex:1' }, el('i.dot', { style: `display:inline-block;margin-right:7px;background:${c}` }), t, n ? ` (${n})` : ''),
          f ? btn(f[1].ts ? 'Yenile' : 'Yükle', () => run(ctx.call('world.feed', { source: f[0] })), '.sm') : ''); })].flat().filter(Boolean));
  }
  const off = ctx.on('world.changed', () => run(ctx.call('world.view').then((d) => { data = d; draw(); side(); })));
  const show = (p) => { if (!p) return; fly(p.lat, p.lon, 1.5); choose(p); if (p.scan) run(doScan(p.scan)); };
  draw(); side(); show(arg);
  const done = () => { off(); v.close(); }; done.api = { ...v.api, show }; return done;
}
