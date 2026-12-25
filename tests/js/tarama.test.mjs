import test from 'node:test';
import assert from 'node:assert/strict';
import { direction, period, rebuild, silhouette, volume } from '../../gamm/ui/js/tarama.js';

// Yazılımla çizilen dönen kutu (2 : 1 : 1.5) + tek yanında küçük kırmızı çıkıntı; ortografik kamera, dokulu arka plan.
const w = 200, h = 150, PX = 28, bgPix = (x, y) => [90 + (x * 7 + y * 3) % 23, 95 + (x * 5) % 17, 100 + (y * 11) % 19];
const bos = () => { const a = new Uint8ClampedArray(w * h * 4); for (let i = 0; i < w * h; i++) { const c = bgPix(i % w, i / w | 0); a.set([...c, 255], i * 4); } return a; };
function kare(th, eksen = 104) {
  const a = bos(), c = Math.cos(th), s = Math.sin(th);
  for (let v = 0; v < h; v++) for (let u = 0; u < w; u++) {
    const U = (u - eksen) / PX, Y = (130 - v) / PX; let best = -9, col = null;
    for (const [x0, x1, y0, y1, z0, z1, k] of [[-1, 1, 0, 1.5, -.5, .5, 0], [1, 1.45, .5, 1, -.2, .2, 1]]) { if (Y < y0 || Y > y1) continue; let t0 = -9, t1 = 9; for (const [o, d, lo, hi] of [[U * c, -s, x0, x1], [U * s, c, z0, z1]]) { if (Math.abs(d) < 1e-6) { if (o < lo || o > hi) t0 = 99; continue; } const p = (lo - o) / d, q = (hi - o) / d; t0 = Math.max(t0, Math.min(p, q)); t1 = Math.min(t1, Math.max(p, q)); } if (t0 < t1 && t1 > best) { best = t1; const X = U * c - t1 * s, Z = U * s + t1 * c; col = k ? [220, 40, 40] : [225 + ((X * 9 | 0) % 2) * 25, 210 - (Z > 0 ? 40 : 0), 60 + ((Y * 7 | 0) % 2) * 60]; } }
    if (col) a.set([...col, 255], (v * w + u) * 4);
  }
  return a;
}
const cek = (N, tur, yon = 1) => Array.from({ length: N }, (_, i) => { const rgb = kare(yon * i / tur * 2 * Math.PI); return { rgb, ...silhouette(rgb, bos(), w, h) }; });

test('Siluet: nesne bulunur, ışık değişimi ve gölge sayılmaz', () => {
  const k = kare(0), s = silhouette(k, bos(), w, h); assert.ok(Math.abs(s.size - (2 * 1.5 + .45 * .5) * PX * PX) < 220, String(s.size));
  assert.equal(silhouette(bos().map((v, i) => (i % 4 === 3 ? 255 : v * 1.15)), bos(), w, h).size, 0); assert.equal(silhouette(bos().map((v, i) => (i % 4 < 3 && (i / 4 % w) > 60 && (i / 4 % w) < 120 ? v * .75 : v)), bos(), w, h).size, 0);
});
test('Tarama: hacim, oran, çıkıntı ve renk doğru; dönüş yönü kendiliğinden bulunur', () => {
  for (const yon of [1, -1]) {
    const f = cek(40, 40, yon); assert.equal(direction(f, w), yon); const m = rebuild(f, w, h, { n: 64 }), k = 2 / 1.5, V = (2 * 1.5 * 1 + .45 * .5 * .4) * k ** 3; assert.ok(Math.abs(volume(m) / V - 1) < .15, `hacim oranı ${volume(m) / V}`);
    const lo = [9, 9, 9], hi = [-9, -9, -9]; for (let i = 0; i < m.pos.length; i++) { lo[i % 3] = Math.min(lo[i % 3], m.pos[i]); hi[i % 3] = Math.max(hi[i % 3], m.pos[i]); } assert.ok(Math.abs(hi[1] - lo[1] - 2) < .2 && Math.abs(hi[0] - 1.45 * k) < .2 && Math.abs(lo[0] + k) < .2 && Math.abs(hi[2] - lo[2] - k) < .25, `${lo} ${hi}`);
    let red = 0, rest = 0; for (let i = 0; i < m.pos.length / 3; i++) { const r = m.col[i * 3 + 1] < 90; if (m.pos[i * 3] > 1.2 * k) { red += r; } else if (m.pos[i * 3] < .8 * k) rest += r; } assert.ok(red > 10 && rest < red * .2, `${red} ${rest}`);
  }
});
test('Tarama: hızlı çevrilirse tur sonu bulunur; boş çekim dürüstçe reddedilir', () => { const f = cek(48, 38); assert.ok(Math.abs(period(f, w) - 38) <= 1, String(period(f, w))); assert.throws(() => rebuild(Array.from({ length: 30 }, () => ({ box: null })), w, h), /seçilemedi/); });
test('Siluet: kulp deliği açık kalır, iğne deliği kapanır', () => { const a = bos(); for (let y = 40; y < 110; y++) for (let x = 60; x < 130; x++) if (!(x > 80 && x < 105 && y > 60 && y < 85) && !(x === 70 && y === 50)) a.set([230, 40, 40, 255], (y * w + x) * 4); const s = silhouette(a, bos(), w, h); assert.equal(s.mask[72 * w + 92], 0); assert.equal(s.mask[50 * w + 70], 1); });
