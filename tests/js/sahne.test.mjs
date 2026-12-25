import test from 'node:test';
import assert from 'node:assert/strict';
import { bands } from '../../gamm/ui/js/orb-look.js';
import { Tts, plausible } from '../../gamm/ui/js/tts.js';
import { timing } from '../../gamm/ui/js/zaman.js';
import { Hold, gesture } from '../../gamm/ui/js/smooth.js';
import { ANA, step } from '../../gamm/ui/js/yorunge.js';
import { KONTROLLER } from '../../gamm/ui/js/kontroller.js';
import { seal, unseal } from '../../gamm/ui/js/tasima.js';

const tick = () => new Promise((r) => setTimeout(r, 1)), buf = (dur, v = .5, voice = 'fettah') => ({ duration: dur, voice, getChannelData: () => new Float32Array(1000).fill(v) });
function core(script) { const c = { ready: true, calls: [], played: [], load: async (t, r) => { c.calls.push([t, r]); const x = script(t, c.calls.length); if (!x) throw new Error('yok'); return x; }, play: (b, from, end) => { c.played.push([b.voice, from]); c.end = end; return () => .4; } }; return c; }
test('Ses kimliği cevap boyunca kilitli: hız ayarı ortada değişmez', async () => {
  const c = core(() => buf(2)), lines = [], t = new Tts({ synth: { getVoices: () => [{ lang: 'tr-TR', localService: true }], speak() { assert.fail('sistem sesine geçti'); }, cancel() {} }, core: c, onLine: (l) => lines.push(l) }); t.rate = 1;
  t.say('Birinci cümle burada bitiyor. İkinci cümle de geliyor.'); await tick(); t.rate = 1.5; c.ready = false; c.end(); await tick(); await tick();
  assert.deepEqual([...new Set(c.calls.map((x) => x[1]))], [1]); assert.equal(c.played.length, 2); c.end(); await tick(); assert.equal(lines.at(-1), null); assert.equal(t.lock, null); assert.equal(lines[0].text, 'Birinci cümle burada bitiyor.');
});
test('Bozuk ses bir kez daha istenir; yine bozuksa ses değişmez, altyazı sürer', async () => {
  const bad = core((t, n) => (n === 1 ? buf(2, 0) : buf(2))), a = new Tts({ synth: null, core: bad }); a.say('Bu cümle ilk seferde sessiz geldi.'); await tick(); assert.equal(bad.calls.length, 2); assert.equal(bad.played.length, 1); a.stop();
  const lines = [], dead = core(() => null), b = new Tts({ synth: { getVoices: () => [{ lang: 'tr', localService: true }], speak() { assert.fail(); }, cancel() {} }, core: dead, onLine: (l) => lines.push(l) }); b.say('Ses hiç gelmeyen cümle.'); await tick(); await tick(); assert.equal(lines[0].text, 'Ses hiç gelmeyen cümle.'); assert.ok(lines[0].dur > 1); b.stop();
});
test('Ses doğrulama: sessiz, kesik ve başka kimlik reddedilir', () => { const t = 'yirmi beş harflik bir cümle'; assert.ok(plausible(buf(2), t, 'fettah')); assert.ok(!plausible(buf(2, 0), t)); assert.ok(!plausible(buf(.1), t)); assert.ok(!plausible(buf(20), t)); assert.ok(!plausible(buf(2, .5, 'baska'), t, 'fettah')); });
test('Altyazı zamanı: artan, uzun kelime daha uzun', () => { const w = timing('Bu olağanüstü, güzel'); assert.equal(w[0][1], 0); assert.ok(w[2][1] - w[1][1] > w[1][1] - w[0][1]); assert.ok(w.at(-1)[1] < 1); });
// el: bilek altta, parmaklar yukarı
function hand(up, thumb = 'yan') { const l = Array.from({ length: 21 }, () => ({ x: .5, y: .7 })); l[0] = { x: .5, y: .9 }; const X = [.44, .48, .52, .56]; [5, 9, 13, 17].forEach((b, i) => { l[b] = { x: X[i], y: .68 }; l[b + 1] = { x: X[i], y: .6 }; l[b + 3] = up[i] ? { x: X[i] + (i - 1.5) * .02, y: .42 } : { x: X[i], y: .72 }; }); l[4] = thumb === 'yukari' ? { x: .4, y: .48 } : up.every(Boolean) ? { x: .34, y: .62 } : { x: .47, y: .7 }; return l; }
test('Jestler', () => { assert.equal(gesture(hand([1, 1, 1, 1])), 'acik'); assert.equal(gesture(hand([0, 0, 0, 0])), 'yumruk'); assert.equal(gesture(hand([0, 0, 0, 0], 'yukari')), 'basparmak'); const z = hand([1, 1, 0, 0]); z[8].x = .4; z[12].x = .52; assert.equal(gesture(z), 'zafer'); assert.equal(gesture(hand([1, 0, 0, 0])), 'isaret'); });
test('Yumruk -> açma dalgası; tek karelik titreme sayılmaz', () => {
  const h = new Hold(); let t = 0; const run = (g, s) => { const o = []; for (let i = 0; i < s * 20; i++) { t += .05; o.push(h.push(g, t)); } return o; };
  run('yumruk', .6); h.push('acik', t += .05); h.push('yumruk', t += .05); assert.equal(h.g, 'yumruk'); assert.ok(run('acik', .4).includes('dalga')); assert.ok(h.held(t) > .2); run(null, 1); assert.ok(!run('acik', .5).includes('dalga'));
});
test('Kontrol listesi geçerli ve hiçbir jest onay veremez', () => { for (const k of KONTROLLER) { assert.ok(['basparmak', 'zafer', 'yumruk', 'acik', 'isaret'].includes(k.jest) && k.sure >= .5 && k.ad); assert.ok(k.eylem.soyle || ['sustur', 'mikrofon'].includes(k.eylem.yap)); } });
test('Gezegen: fırlatılır, kenardan seker, ekrandan kaçmaz, yörüngeye döner', () => {
  const b = { ...ANA[2], x: 0, y: 0, vx: 26, vy: 9, s: 1, a: 0, free: true }; let hit = false; for (let i = 0; i < 1200; i++) { step(b, 1 / 60, 9, 5); if (b.vx < 0) hit = true; assert.ok(Math.abs(b.x) <= 9 && Math.abs(b.y) <= 5); } assert.ok(hit && Math.hypot(b.vx, b.vy) < 2);
  b.back = true; for (let i = 0; i < 600; i++) step(b, 1 / 60, 9, 5); assert.ok(!b.free && Math.abs(Math.hypot(b.x, b.y / .55) - b.orbit) < .1);
});
test('Devam dosyası: doğru parolayla açılır, yanlışla açılmaz, içerik okunmaz', async () => {
  const f = await (await seal({ messages: [{ text: 'gizli söz' }] }, 'dogru-parola')).arrayBuffer(); assert.equal((await unseal(f, 'dogru-parola')).messages[0].text, 'gizli söz'); await assert.rejects(unseal(f, 'yanlis-parola'), /Parola yanlış/); assert.ok(!Buffer.from(f).toString().includes('gizli')); await assert.rejects(seal({}, '123')); await assert.rejects(unseal(new ArrayBuffer(9), 'x'), /değil/);
});
test('Küre sesi: sessizlikte durur, kalın ve tiz ses ayrı bantlara düşer', () => {
  const at = (hz, v = 230) => { const b = new Uint8Array(512); const h = 22050 / 512; for (let i = 0; i < 512; i++) if (i * h > hz[0] && i * h < hz[1]) b[i] = v; return bands(b, 44100); };
  assert.deepEqual(at([0, 0]), [0, 0, 0]); const lo = at([80, 360]), hi = at([1800, 6500]); assert.ok(lo[0] > .9 && lo[2] === 0); assert.ok(hi[2] > .9 && hi[0] === 0); assert.deepEqual(at([80, 6500], 12), [0, 0, 0]);
});
