// Gerçek tarayıcı testi: sahte kamera/mikrofon + sahte Ollama.  node tests/e2e/arayuz.mjs [ekran-görüntüsü-klasörü]
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const { chromium } = createRequire(import.meta.url)('playwright');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gamm-')), shots = process.argv[2];
const PORT = 8799, OLL = 11999, URL_ = `http://127.0.0.1:${PORT}`;
const ollama = http.createServer(async (q, s) => {
  if (q.url === '/api/tags') return s.end(JSON.stringify({ models: [{ name: 'gemma3:4b' }] }));
  let b = ''; for await (const c of q) b += c;
  const slow = b.includes('uzun anlat');
  for (const w of (slow ? 'kelime '.repeat(200) : 'Merhaba, buradayım. **Yerel** modelden yazıyorum.').split(/(?<= )/)) { s.write(JSON.stringify({ message: { content: w } }) + '\n'); await new Promise((r) => setTimeout(r, slow ? 40 : 15)); if (s.destroyed) return; }
  s.end(JSON.stringify({ done: true }) + '\n');
}).listen(OLL, '127.0.0.1');

// 2 sn sessizlik, 1 sn "konuşma", 7 sn sessizlik (Chromium döngüye alır)
const sr = 16000, pcm = Buffer.alloc(sr * 10 * 2);
for (let i = 0; i < sr; i++) pcm.writeInt16LE(Math.round(9000 * Math.sin(i * .12) * (.6 + .4 * Math.sin(i * .002))), (sr * 2 + i) * 2);
const h = Buffer.alloc(44); h.write('RIFF'); h.writeUInt32LE(36 + pcm.length, 4); h.write('WAVEfmt ', 8); h.writeUInt32LE(16, 16); h.writeUInt16LE(1, 20); h.writeUInt16LE(1, 22); h.writeUInt32LE(sr, 24); h.writeUInt32LE(sr * 2, 28); h.writeUInt16LE(2, 32); h.writeUInt16LE(16, 34); h.write('data', 36); h.writeUInt32LE(pcm.length, 40);
fs.writeFileSync(path.join(tmp, 'mic.wav'), Buffer.concat([h, pcm]));

let core;
const start = async () => {
  core = spawn(process.env.PYTHON || 'python3', ['-m', 'gamm', '--tarayici-acma'], { env: { ...process.env, GAMM_DATA: path.join(tmp, 'data'), GAMM_PORT: PORT, OLLAMA_HOST: `127.0.0.1:${OLL}`, GROQ_API_KEY: 'test-anahtari', GEMINI_API_KEY: '' }, stdio: 'inherit' });
  for (let i = 0; i < 100; i++) { try { if ((await fetch(URL_ + '/health')).ok) return; } catch {} await new Promise((r) => setTimeout(r, 100)); }
  throw new Error('çekirdek açılmadı');
};
const ok = (n) => console.log('  ✓', n);
let browser, code = 0;
try {
  await start();
  browser = await chromium.launch({ args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', `--use-file-for-fake-audio-capture=${tmp}/mic.wav`, '--enable-unsafe-swiftshader'] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ['camera', 'microphone'] })).newPage();
  page.setDefaultTimeout(10000);
  const errors = [], foreign = [];
  page.on('pageerror', (e) => errors.push(e.message)); page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('request', (r) => { if (!/^(data:|blob:|(http|ws):\/\/127\.0\.0\.1)/.test(r.url())) foreign.push(r.url()); });
  await page.goto(URL_); await page.waitForSelector('body[data-orb="gl"]');
  const shot = async (n) => shots && page.screenshot({ path: path.join(shots, n + '.png') });
  const say = async (t) => { await page.fill('#input', t); await page.press('#input', 'Enter'); };
  await page.waitForTimeout(700); await shot('1-acilis');

  await say('bana bir şey anlat'); await page.waitForSelector('#approval:not([hidden])'); await shot('2-onay');
  await page.click('text="Hayır, bu oturumda sorma"'); await page.waitForSelector('.msg.assistant .via');
  assert.match(await page.textContent('.msg.assistant'), /Yerel modelden/); ok('buluta hayır -> Ollama cevapladı');
  await say('karar: açılış cuma günü'); await page.waitForSelector('text=Karar olarak kaydettim');

  // --- kamera: her karede beyaz piksel oranı ---
  const cdp = await page.context().newCDPSession(page), frames = [];
  cdp.on('Page.screencastFrame', (f) => { frames.push(f.data); cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {}); });
  await cdp.send('Page.startScreencast', { format: 'png', everyNthFrame: 1 });
  await page.evaluate(() => { window.log = []; new MutationObserver(() => window.log.push([document.body.dataset.cam, document.getElementById('cam').classList.contains('live')])).observe(document.body, { attributes: true, attributeFilter: ['data-cam'] }); });
  const box = () => page.evaluate(() => { const r = document.getElementById('orb-canvas').getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width }; });
  const before = await box(), size = await page.evaluate(() => document.getElementById('orb-canvas').width);
  for (let i = 0; i < 3; i++) { await page.click('#cam-btn'); await page.waitForSelector('#cam.live'); await page.waitForTimeout(900); if (i < 2) { await page.click('#cam-btn'); await page.waitForTimeout(500); } }
  await cdp.send('Page.stopScreencast');
  const after = await box(); await shot('3-kamera');
  assert.ok(after.x > 1000 && after.y < 200 && after.w < before.w * .4, JSON.stringify({ before, after }));
  assert.equal(await page.evaluate(() => document.getElementById('orb-canvas').width), size); ok('küre köşeye gitti, tuval yeniden boyutlanmadı');
  assert.deepEqual((await page.evaluate(() => window.log))[0], ['opening', false]); ok('küre kare gelmeden yola çıktı, video o an gizliydi');
  const white = await page.evaluate(async (fs_) => { let worst = 0; for (const f of fs_) { const i = new Image(); i.src = 'data:image/png;base64,' + f; await i.decode(); const c = new OffscreenCanvas(160, 100), x = c.getContext('2d'); x.drawImage(i, 0, 0, 160, 100); const d = x.getImageData(0, 0, 160, 100).data; let n = 0; for (let k = 0; k < d.length; k += 4) if (d[k] > 235 && d[k + 1] > 235 && d[k + 2] > 235) n++; worst = Math.max(worst, n / 16000); } return worst; }, frames);
  assert.ok(frames.length > 10 && white < .05, `beyaz oran ${white}, ${frames.length} kare`); ok(`${frames.length} karede en yüksek beyaz oran %${(white * 100).toFixed(1)}`);

  // --- görsel katman çökse de asistan sürer ---
  await page.evaluate(() => document.getElementById('orb-canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
  await page.waitForSelector('body[data-orb="css"]'); await say('saat kaç'); await page.waitForSelector('text=/Saat \\d\\d:\\d\\d/'); ok('WebGL çöktü, sohbet sürdü');
  await page.click('#cam-btn'); await page.waitForTimeout(700); assert.equal(await page.evaluate(() => document.getElementById('cam').srcObject), null);

  // --- kesme ---
  await say('uzun anlat'); await page.waitForFunction(() => [...document.querySelectorAll('.msg.assistant')].at(-1).textContent.split('kelime').length > 5);
  const t0 = Date.now(); await page.keyboard.press('Escape'); await page.waitForSelector('.msg.cancelled'); ok(`cevap ${Date.now() - t0} ms'de kesildi`);

  // --- mikrofon ---
  await page.click('#mic'); await page.waitForSelector('body[data-state="listening"]', { timeout: 15000 });
  await page.waitForSelector('text=Ses tanıma hazır değil', { timeout: 15000 }); await page.click('#mic'); ok('mikrofon -> VAD -> çekirdek zinciri çalıştı (motor yok uyarısı geldi)');

  // --- yeniden başlat: arşiv duruyor ---
  core.kill('SIGKILL'); await page.waitForSelector('text=Bağlantı yok'); await start(); await page.waitForSelector('#route[data-kind="cloud"], #route[data-kind="local"]', { timeout: 15000 });
  assert.match(await page.textContent('#stream'), /açılış cuma günü/); ok('zorla kapatıldı; sohbet ve arşiv geri geldi');
  for (const t of ['arsiv', 'hafiza', 'kisiler', 'kopruler', 'gamm', 'gizlilik']) { if (t === 'arsiv') await page.click('#open-panel'); await page.click(`[data-tab="${t}"]`); await page.waitForTimeout(350); assert.equal(await page.locator('#tab .bad').filter({ hasText: /koptu|Error/ }).count(), 0); await shot('4-' + t); }
  await page.click('[data-tab="gamm"]'); for (const c of ['Kristal', 'Düğüm', 'Kafes', 'Bulut', 'Yörünge', 'Dalga']) { await page.click(`#tab >> text="${c}"`); await page.waitForTimeout(250); } ok('altı sekme ve küre biçimleri açıldı');
  await page.reload(); await page.waitForSelector('body[data-orb="gl"]'); await page.waitForTimeout(600); await shot('5-kure-bulut');
  await page.setViewportSize({ width: 420, height: 800 }); await page.waitForTimeout(400); await shot('6-dar');
  assert.deepEqual(foreign, []); ok('sayfa hiçbir dış adrese istek atmadı');
  assert.deepEqual(errors.filter((e) => !/WebSocket|ERR_CONNECTION|CONTEXT_LOST|Context Lost/i.test(e)), []);
} catch (e) { console.error('  ✗', e); code = 1; } finally { await browser?.close(); core?.kill('SIGKILL'); ollama.close(); ollama.closeAllConnections(); fs.rmSync(tmp, { recursive: true, force: true }); }
process.exit(code);
