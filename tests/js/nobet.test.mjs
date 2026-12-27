import test from 'node:test'; import assert from 'node:assert/strict'; import { createRequire } from 'node:module'; const { nobet, ozet } = createRequire(import.meta.url)('../../masaustu/nobet.js');
test('donma dökümünden yalnızca dosya ve satır alınır', () => { const s = ozet(['Thread 0x1 (most recent call first):', '  File "C:\\Users\\Berk\\GAMM\\kod\\gamm\\core\\kabuk.py", line 38 in read', 'Current thread 0x2 (most recent call first):', '  File "/a/tts.py", line 9 in _run']); assert.equal(s, 'kabuk.py:38 read < tts.py:9 _run'); assert.match(ozet(['x çekirdek 5 saniyedir cevap vermiyor: ders.py:3 x']), /ders\.py:3/); assert.equal(ozet(['merhaba']), ''); });
test('pencere kopuksa sayfa tazelenir, çekirdek donuksa yeniden başlatılır', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] }); let saglam = true, hat = 'yok', tazele = 0, yeniden = 0; const eski = globalThis.fetch; globalThis.fetch = async () => { if (!saglam) throw Object.assign(new Error('x'), { name: 'TimeoutError' }); return { ok: true }; };
  const say = async (n) => { for (let i = 0; i < n; i++) { t.mock.timers.tick(3000); for (let j = 0; j < 12; j++) await Promise.resolve(); await new Promise((r) => setImmediate(r)); } };
  nobet({ url: () => 'http://x', pencere: () => ({ webContents: { executeJavaScript: async () => hat }, loadURL: async () => { tazele++; } }), hazir: () => true, yeniden: () => yeniden++, log() {}, dokum: () => [], uyandi() {} });
  await say(4); assert.deepEqual([tazele, yeniden], [1, 0]); await say(4); assert.equal(tazele, 2); await say(4); assert.equal(yeniden, 1); hat = 'var'; await say(20); assert.deepEqual([tazele, yeniden], [2, 1]);
  saglam = false; await say(4); assert.equal(yeniden, 1); await say(1); assert.equal(yeniden, 2); globalThis.fetch = eski;
});
