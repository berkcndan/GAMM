import test from 'node:test';
import assert from 'node:assert/strict';
import { Glide, Pinch, read } from '../../gamm/ui/js/smooth.js';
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
