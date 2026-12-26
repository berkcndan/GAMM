import assert from 'node:assert/strict'; import fs from 'node:fs'; import { test } from 'node:test'; import { Iz, TR, iou } from '../../gamm/ui/js/iz.js';
const k = (ad, x, p = .8) => ({ ad, p, x, y: .2, w: .3, h: .3 });
test('aynı nesne numarasını korur, tek karelik yanlış çıkmaz, kaybolan silinir', () => {
  const z = new Iz(); assert.deepEqual(z.push([k('cup', .1)], 0), []); const a = z.push([k('cup', .13), k('cat', .6)], .2); assert.equal(a.length, 1); const b = z.push([k('cup', .16)], .4); assert.equal(b[0].i, a[0].i); assert.equal(b[0].x, .16); assert.ok(!z.push([k('cup', .17)], .9).some((q) => q.tur === 'cat')); for (let t = 1; t < 2; t += .2) z.push([k('cup', .17)], t); assert.equal(z.push([], 2.4).length, 1); assert.equal(z.push([], 3.2).length, 0);
});
test('ad bir an titreyince kutunun adı değişmez', () => { const z = new Iz(); for (let i = 0; i < 6; i++) z.push([k('truck', .1, .7)], i * .2); const r = z.push([k('car', .1, .6)], 1.3); assert.equal(r.length, 1); assert.equal(r[0].tur, 'truck'); });
test('yan yana iki nesne karışmaz, sayılarak söylenir', () => { const z = new Iz(); let r; for (let i = 0; i < 3; i++) r = z.push([k('person', .05), k('person', .5), k('bus', .2, .9)], i * .2); assert.equal(new Set(r.map((q) => q.i)).size, 3); const s = Iz.say(r); assert.match(s, /iki insan/); assert.match(s, /bir otobüs/); assert.equal(iou(k('a', 0), k('a', .9)), 0); });
test('modelin 80 nesnesinin hepsinin Türkçesi var', () => { assert.equal(Object.keys(TR).length, 80); });
test('telefon uygulaması sayfanın bütün dosyalarını taşır', () => { const d = fs.readFileSync(new URL('../../telefon/derle.py', import.meta.url), 'utf8'); for (const f of ['index.html', 'ara.js', 'ara.css', 'hat.js', 'goz.js']) assert.ok(d.includes(`"${f}"`), f); });
