import assert from 'node:assert/strict'; import fs from 'node:fs'; import { test } from 'node:test'; import { Kilit, b64, mark, un64 } from '../../gamm/ui/js/hat.js'; import { layout } from '../../gamm/ui/js/dal.js';
test('Telefon sayfasındaki şifreleme dosyası uygulamadakiyle birebir aynı', () => assert.equal(fs.readFileSync(new URL('../../docs/ara/hat.js', import.meta.url), 'utf8'), fs.readFileSync(new URL('../../gamm/ui/js/hat.js', import.meta.url), 'utf8')));
test('Zarf: doğru anahtar, arama ve yön olmadan açılmaz', async () => {
  const s = b64(crypto.getRandomValues(new Uint8Array(32))), k = await Kilit.from(s), other = await Kilit.from(b64(crypto.getRandomValues(new Uint8Array(32)))), m = await k.pack({ k: 'teklif', sdp: 'v=0 gizli' }, 'a1', 'p');
  assert.deepEqual(await (await Kilit.from(s)).unpack(m, 'a1', 'p'), { k: 'teklif', sdp: 'v=0 gizli' }); assert.ok(!Buffer.from(un64(m)).includes('gizli'));
  for (const f of [() => other.unpack(m, 'a1', 'p'), () => k.unpack(m, 'a2', 'p'), () => k.unpack(m, 'a1', 't'), () => k.unpack(m.slice(0, -3) + 'AAA', 'a1', 'p')]) await assert.rejects(f);
});
test('Parmak izi SDP’den okunur', () => { assert.equal(mark('v=0\r\na=fingerprint:sha-256 aB:0c\r\n'), 'SHA-256 AB:0C'); assert.equal(mark('v=0'), ''); });
test('Anı ağacı: yakın kişi gövdeye daha yakın, adlar üst üste binmez', () => {
  const P = Array.from({ length: 14 }, (_, i) => ({ close: 95 - i * 6, mine: [], memories: [{ text: 'a' }], baski: [] })), L = layout(P, 1200, 700), d = (n) => Math.abs(n.x - L.base.x);
  assert.ok(d(L.nodes[0]) < d(L.nodes[12])); for (const a of L.nodes) for (const b of L.nodes) if (a !== b && a.side === b.side) assert.ok(Math.abs(a.y - b.y) >= 60); assert.ok(L.nodes.every((n) => n.y > 0 && n.y < L.h && n.x > 0 && n.x < 1200));
});
