import test from 'node:test';
import assert from 'node:assert/strict';
import { Vad, Barge, FRAME_MS } from '../../gamm/ui/js/vad.js';
import { Tts, sentences, speakable } from '../../gamm/ui/js/tts.js';
import { Camera } from '../../gamm/ui/js/camera.js';
import { ease } from '../../gamm/ui/js/orb-look.js';

const run = (v, ms, rms, sp = false) => { const out = []; for (let t = FRAME_MS; t <= ms; t += FRAME_MS) { const e = v.push(rms, sp); if (e) out.push([e, t]); } return out; };

test('VAD: 60 ms içinde başlar, 480 ms sessizlikte biter', () => {
  const v = new Vad(); run(v, 1000, .003);
  assert.deepEqual(run(v, 600, .1), [['start', 60]]);
  assert.deepEqual(run(v, 600, .003), [['pause', 200], ['end', 480]]);
});
test('VAD: kısa duraklama cümleyi bölmez, tıkırtı mesaj olmaz', () => {
  const v = new Vad(); run(v, 1000, .003); run(v, 500, .1);
  assert.deepEqual(run(v, 300, .003).map((x) => x[0]), ['pause']);
  assert.deepEqual(run(v, 200, .1).map((x) => x[0]), ['resume']);
  const w = new Vad(); run(w, 1000, .003); run(w, 80, .1);
  assert.equal(run(w, 600, .003).at(-1)[0], 'drop');
});
test('VAD: gürültülü odaya uyum sağlar', () => {
  const v = new Vad(); for (let i = 0; i < 100; i++) v.push(.02);
  v.reset(); assert.deepEqual(run(v, 500, .03), []); assert.equal(run(v, 200, .15)[0][0], 'start');
});
test('Lafa girme: kendi yankımız tetiklemez, kullanıcı 80 ms’de tetikler', () => {
  const v = new Vad(); run(v, 1000, .003);
  assert.deepEqual(run(v, 2000, .04, true), []);
  assert.deepEqual(run(v, 200, .15, true)[0], ['start', 80]);
});
test('Barge: anında susar; gerçek konuşmada susuk kalır, yankıda kaldığı yerden devam', () => {
  const log = [], tts = { hold: () => log.push('hold'), stop: () => log.push('stop'), release: () => log.push('release') };
  const b = new Barge(tts); let t = 0;
  b.begin(); assert.deepEqual(log, ['hold']);
  let r; do { r = b.push(true); t += 20; } while (!r);
  assert.equal(r, 'commit'); assert.equal(t, 320);
  b.begin(); do { r = b.push(false); } while (!r);
  assert.equal(r, 'echo'); assert.deepEqual(log, ['hold', 'hold', 'release']);
});
test('TTS: cümle cümle, yalnızca yerel ses, kaldığı yerden devam', () => {
  assert.deepEqual(sentences('Bugün hava çok güzel. Yarın da'), [['Bugün hava çok güzel.'], 'Yarın da']);
  assert.equal(speakable('- **Merhaba** `x` https://a.b/c'), 'Merhaba x bağlantı');
  const said = [], synth = { voices: [{ lang: 'tr-TR', localService: false }], getVoices() { return this.voices; }, speak: (u) => said.push(u), cancel() {} };
  const t = new Tts({ synth, make: (text) => ({ text }) });
  t.feed('Bulut sesi asla kullanılmaz. '); assert.equal(said.length, 0);
  synth.voices.push({ lang: 'tr-TR', localService: true });
  t.feed('Bu cümle yarıda kesilecek. '); assert.ok(t.speaking);
  said[0].onboundary({ charIndex: 9 }); t.hold(); assert.ok(!t.speaking);
  t.release(); assert.equal(said[1].text, 'yarıda kesilecek.');
  said[0].onend(); assert.ok(t.speaking);              // eski cümlenin geç gelen olayı yok sayılır
  t.stop(); assert.ok(!t.speaking);
});
test('Kamera: gerçek kareden önce görünmez; açılırken kapatılırsa akış sızmaz', async () => {
  const cls = new Set(), states = [], tracks = []; let frame;
  const video = { classList: { add: (c) => cls.add(c), remove: (c) => cls.delete(c) }, play: async () => {}, requestVideoFrameCallback: (f) => { frame = f; } };
  let give; const media = { getUserMedia: () => new Promise((ok) => { give = () => { const tr = { stop() { this.stopped = true; } }; tracks.push(tr); ok({ getTracks: () => [tr], getVideoTracks: () => [tr] }); }; }) };
  const c = new Camera(video, { onState: (s) => states.push(s), media });
  const p = c.open(); assert.deepEqual(states, ['opening']); give(); await new Promise((r) => setTimeout(r, 5));
  assert.ok(!cls.has('live')); frame(); await p; assert.ok(cls.has('live')); assert.equal(c.state, 'live');
  c.close(); assert.ok(tracks[0].stopped);
  const q = c.open(); c.close(); give(); await q; assert.ok(tracks[1].stopped); assert.equal(c.state, 'off');
});
test('Kamera: izin reddi anlaşılır hata verir', async () => {
  let err; const c = new Camera({ classList: { add() {}, remove() {} } }, { onState: (s, e) => { err = e; }, media: { getUserMedia: async () => { throw Object.assign(new Error(), { name: 'NotAllowedError' }); } } });
  await c.open(); assert.match(err, /izni verilmedi/); assert.equal(c.state, 'off');
});
test('Küre yumuşatması kare hızından bağımsız', () => {
  let a = 0, b = 0; for (let i = 0; i < 30; i++) a = ease(a, 1, 1 / 30); for (let i = 0; i < 144; i++) b = ease(b, 1, 1 / 144);
  assert.ok(Math.abs(a - b) < 1e-9);
});
test('VAD: konuşma sırasında fan açılırsa kayıt sonsuza dek sürmez', () => {
  const v = new Vad(); run(v, 1000, .003);
  const ev = run(v, 4000, .03); assert.equal(ev[0][0], 'start'); assert.ok(ev.some(([e, t]) => e === 'end' && t < 3000));
  assert.deepEqual(run(v, 3000, .03), []);
});
