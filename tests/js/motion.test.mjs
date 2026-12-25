import test from 'node:test';
import assert from 'node:assert/strict';
import { Glide, Pinch, Swipe, reach, read } from '../../gamm/ui/js/smooth.js';
import { crop } from '../../gamm/ui/js/eldeki.js';
import { circle, km, toLatLon, toVec, turn } from '../../gamm/ui/js/geo.js';

test('El: 12 fps algılama 60 fps akıcı çizime dönüşür', () => {
  const g = new Glide(); let next = 0, prev = null, worst = 0, stuck = 0;
  for (let i = 0; i < 180; i++) { const t = i / 60; if (t >= next) { g.push(.2 + t * .2, .5, t); next += 1 / 12; } const p = g.at(t, 1 / 60); if (prev !== null && i > 30) { const d = p[0] - prev; worst = Math.max(worst, d); if (d < .0008) stuck++; } prev = p[0]; }
  assert.ok(worst < .0095, `en büyük sıçrama ${worst}`); assert.ok(stuck < 6, `${stuck} karede durdu`); assert.ok(Math.abs(prev - .8) < .05, `gecikme ${prev}`);
});
test('El: titreme süzülür, veri kesilince kaçmaz', () => {
  const g = new Glide(); let lo = 1, hi = 0; for (let i = 0; i < 120; i++) { const t = i / 60; if (i % 4 === 0) g.push(.5 + (i % 8 ? .006 : -.006), .5, t); const p = g.at(t, 1 / 60); if (i > 40) { lo = Math.min(lo, p[0]); hi = Math.max(hi, p[0]); } } assert.ok(hi - lo < .009, `${hi - lo}`);
  let p; for (let i = 0; i < 60; i++) p = [...g.at(2 + i / 60, 1 / 60)]; assert.ok(Math.abs(p[0] - .5) < .05);
});
test('Çimdik: dokun, sürükle, sınırda titremez', () => {
  const p = new Pinch(), at = (pinch, x = .5) => ({ x, y: .5, pinch }); assert.equal(p.push(at(.2), 0).type, 'down'); assert.equal(p.push(at(.35), .05), null); assert.equal(p.push(at(.6), .2).type, 'tap');
  p.push(at(.2), 1); const d = p.push(at(.2, .6), 1.1); assert.equal(d.type, 'drag'); assert.ok(Math.abs(d.dx - .1) < 1e-9); assert.equal(p.push(at(.6, .6), 1.2).type, 'up');
});
test('El okuma aynalıdır', () => { const lm = Array.from({ length: 21 }, () => ({ x: .5, y: .5 })); lm[0] = { x: .5, y: .9 }; lm[4] = { x: .2, y: .5 }; lm[8] = { x: .22, y: .5 }; const r = read(lm); assert.ok(Math.abs(r.x - .79) < 1e-9 && r.pinch < .28); });
test('Küre matematiği', () => {
  for (const [a, b] of [[41, 29], [-33, 151], [0, -179]]) { const [x, y] = toLatLon(toVec(a, b)); assert.ok(Math.abs(x - a) < 1e-9 && Math.abs(turn(y, b)) < 1e-9); }
  assert.ok(Math.abs(km([41.01, 28.96], [39.93, 32.86]) - 350) < 5); assert.equal(turn(170, -170), 20);
  for (const p of circle(41, 29, 500)) assert.ok(Math.abs(km([41, 29], p) - 500) < 1);
});

const savur = (s, pts, open = true) => pts.map(([x, y, t]) => s.push(x, y, open, t)).filter(Boolean);
const yol = (x0, x1, y0, y1, t0, s = .22, n = 6) => Array.from({ length: n + 1 }, (_, i) => [x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, t0 + s * i / n]);
test('Kaydırma: savurma bir kez sayılır, geri dönüş sayılmaz, yavaş hareket sayılmaz', () => {
  const s = new Swipe(); assert.deepEqual(savur(s, yol(.3, .7, .5, .52, 0)), ['sag']); assert.deepEqual(savur(s, yol(.7, .3, .5, .5, .7)), []); assert.deepEqual(savur(s, yol(.3, .7, .5, .5, 1.6)), ['sag']); assert.deepEqual(savur(s, yol(.7, .3, .5, .5, 4)), ['sol']);
  assert.deepEqual(savur(new Swipe(), yol(.5, .5, .8, .4, 0)), ['yukari']); assert.deepEqual(savur(new Swipe(), yol(.2, .8, .5, .5, 0, 2, 40)), []); assert.deepEqual(savur(new Swipe(), yol(.3, .7, .3, .7, 0)), []); assert.deepEqual(savur(new Swipe(), yol(.3, .7, .5, .5, 0), false), []);
});
test('Uzanma: kameranın ortası bütün ekrandır', () => { assert.equal(reach(.1, .2, .8), 0); assert.equal(reach(.9, .2, .8), 1); assert.ok(Math.abs(reach(.5, .2, .8) - .5) < 1e-9); });
test('Elindeki: kesit görüntünün içinde kalır ve eli ortalar', () => { for (const c of [null, { x: 0, y: 0 }, { x: 1, y: 1 }, { x: .3, y: .6 }]) { const [x, y, w, h] = crop(1280, 720, c); assert.ok(x >= 0 && y >= 0 && x + w <= 1280 && y + h <= 720 && w > 300); } const [x, , w] = crop(1280, 720, { x: .3, y: .5 }); assert.ok(Math.abs(x + w / 2 - 896) < 2); });
