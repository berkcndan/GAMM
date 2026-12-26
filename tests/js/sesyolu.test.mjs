import assert from 'node:assert/strict'; import { test } from 'node:test'; import { CoreVoice, Tts, ilk } from '../../gamm/ui/js/tts.js';
const wait = (ms) => new Promise((r) => setTimeout(r, ms)), buf = { duration: 2, voice: 'x', getChannelData: () => new Float32Array(1000).fill(.5) };
test('tek bir ses hatası sesi kalıcı kapatmaz: sonraki cümle yine denenir', async () => {
  let n = 0; const ok = [], core = { ready: true, load: async () => { if (++n <= 4) throw new Error('model takıldı'); return buf; }, play: (b, f, end) => { ok.push(1); setTimeout(end, 1); return () => 0; } }, uyari = [], t = new Tts({ synth: null, core }); t.onFail = (w) => uyari.push(w);
  t.say('Bir.'); t.say('İki.'); for (let i = 0; i < 40 && t.busy; i++) await wait(100); assert.equal(ok.length, 0); assert.ok(core.ready); assert.deepEqual(uyari, ['model takıldı']); t.say('Üçüncü cümle duyulur.'); await wait(30); assert.equal(ok.length, 1); assert.equal(t.durum().neden, '');
});
test('donan ses motoru yenilenir, cümle kaldığı yerden sürer; hepsi ölüyse sıra kilitlenmez', async () => {
  const made = []; globalThis.AudioContext = class { constructor() { this.canli = globalThis.AudioContext.canli.includes(made.length); this.t0 = performance.now(); this.destination = {}; this.state = 'running'; made.push(this); } get currentTime() { return this.canli ? (performance.now() - this.t0) / 1000 : 0; } resume() {} close() { return Promise.resolve(); } createAnalyser() { return { connect() {}, disconnect() {}, frequencyBinCount: 8 }; } createBufferSource() { return { playbackRate: {}, connect() {}, start: (a, from) => { this.from = from; }, stop() {} }; } };
  globalThis.AudioContext.canli = [1]; const c = new CoreVoice(); c.ctx = new AudioContext(); const dur = c.play(buf, .7, () => {}); await wait(1900); assert.equal(made.length, 2); assert.equal(made[1].from, .7); const at = dur(); assert.ok(at > .7 && at < 2.5, String(at));
  globalThis.AudioContext.canli = []; let bitti = 0; const d = new CoreVoice(); d.ctx = new AudioContext(); d.play(buf, 0, () => { bitti++; }); await wait(5200); assert.equal(bitti, 1); assert.match(d.sorun, /çıkış/); delete globalThis.AudioContext;
});
test('bekletme sonsuza kadar sürmez', (q) => { q.mock.timers.enable({ apis: ['setTimeout'] }); const t = new Tts({ synth: null, core: { ready: true } }); t.hold(); assert.ok(t.held); q.mock.timers.tick(45001); assert.ok(!t.held); });
test('uzun ilk cümle virgülden bölünür, kısa olan ve sayılar bölünmez', () => {
  const u = 'Bugün hava yedi derece ve parçalı bulutlu, öğleden sonra yağmur bekleniyor, şemsiyenizi almanızı öneririm efendim.'; const [a, b] = ilk(u); assert.equal(`${a} ${b}`, u); assert.ok(a.length < 76 && a.endsWith(',')); assert.deepEqual(ilk('Merhaba efendim, hoş geldiniz.'), ['Merhaba efendim, hoş geldiniz.']);
  const n = 'Gram altın bugün öğle saatlerinde 6.412,50 liradan satılıyormuş ve dünkü kapanışa göre biraz yükselmiş efendim'; assert.deepEqual(ilk(n), [n]);
});
