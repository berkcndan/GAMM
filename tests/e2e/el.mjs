// El kontrolü, 3B atölye ve "elimde ne var": gerçek tarayıcı, sahte el.  node tests/e2e/el.mjs [ekran klasörü]
// GAMM_TEST_MODELS ve GAMM_TEST_VIDEO=eller.y4m verilirse gerçek el modeliyle okların çizimi de denenir.
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const { chromium } = createRequire(import.meta.url)('playwright');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gamm-')), shots = process.argv[2], PORT = 8791, OLL = 11991, U = `http://127.0.0.1:${PORT}`, { GAMM_TEST_MODELS: MODELS, GAMM_TEST_VIDEO: VIDEO } = process.env; let kare = 0;
const SAY = [[/elinde tuttuğu/, '{"nesne":"Logitech M185 fare","emin":"yuksek","ozellikler":["Kablosuz fare","Gri plastik gövde","Tek pille çalışır"],"fiyat":{"en_az":450,"en_cok":700},"arama":"logitech m185"}'], [/basit cisimlerle kur/, JSON.stringify({ parcalar: [{ t: 'kup', p: [0, .7, 0], s: [3, .7, 1.4], c: '#e2574c' }, { t: 'kup', p: [-.1, 1.3, 0], s: [1.5, .6, 1.2], c: '#4c8ee2' }, ...[[-1, .7], [1, .7], [-1, -.7], [1, -.7]].map(([x, z]) => ({ t: 'silindir', p: [x, .35, z], r: [90, 0, 0], s: [.7, .25, .7], c: '#2a2c33' }))] })]];
const ollama = http.createServer(async (q, s) => { let b = ''; for await (const c of q) b += c; if (q.url === '/api/tags') return s.end('{"models":[{"name":"gemma3:4b"}]}'); if (q.url === '/api/show') return s.end('{"capabilities":["vision"]}'); if (/"images"/.test(b)) kare++; s.end(JSON.stringify({ message: { content: SAY.find(([r]) => r.test(b))?.[1] || 'Tamam.' } }) + '\n'); }).listen(OLL, '127.0.0.1');
fs.mkdirSync(path.join(tmp, 'data')); if (MODELS) fs.symlinkSync(path.resolve(MODELS), path.join(tmp, 'data/models'));
const core = spawn(process.env.PYTHON || 'python3', ['-m', 'gamm', '--tarayici-acma'], { env: { ...process.env, GAMM_DATA: path.join(tmp, 'data'), GAMM_PORT: PORT, OLLAMA_HOST: `127.0.0.1:${OLL}`, GROQ_API_KEY: '', GEMINI_API_KEY: '', DISCORD_BOT_TOKEN: '' }, stdio: 'inherit' });
let code = 0, browser, page; const errors = [], foreign = [];
const T = async (n, f) => { const t = Date.now(); try { const x = await f(); console.log('  ✓', n, x || '', `(${Date.now() - t} ms)`); } catch (e) { code = 1; console.error('  ✗', n, e.message.split('\n').slice(0, 4).join(' | ')); await page.screenshot({ path: path.join(shots || tmp, 'hata-el.png') }).catch(() => {}); } };
const shot = (n) => shots && page.screenshot({ path: path.join(shots, `${n}.png`) }), bekle = (ms) => page.waitForTimeout(ms);
async function ac(sahte) {
  const c = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ['camera', 'microphone'], acceptDownloads: true }); page = await c.newPage(); page.setDefaultTimeout(8000);
  page.on('pageerror', (e) => errors.push(e.message)); page.on('request', (r) => { if (!/^(data:|blob:|(http|ws):\/\/127\.0\.0\.1)/.test(r.url())) foreign.push(r.url()); });
  if (sahte) await page.route('**/hand_landmarker.task', (r) => r.fulfill({ status: 200, body: '' }));
  if (sahte) await page.addInitScript(() => {
    const W = Worker; window.eller = [];      // [{tur: 'acik'|'isaret'|'cimdik'|'yumruk', x, y}]: işaret ve çimdik ekran konumudur, diğerleri avuç konumu
    const el = ({ tur, x, y }) => {
      const v = document.getElementById('cam'), a = v.videoWidth / v.videoHeight, L = Array.from({ length: 21 }, () => [0, 0]); L[1] = [-.05, -.05]; L[2] = [-.08, -.09]; L[3] = [-.11, -.12]; L[4] = [-.15, -.15];
      [-.06, -.02, .02, .06].forEach((dx, i) => { const up = tur === 'acik' || (tur === 'isaret' && !i), k = 5 + i * 4; [-.2, -.27, -.32, -.37].forEach((dy, j) => { L[k + j] = [dx, up ? dy : [-.2, -.24, -.19, -.13][j]]; }); });
      if (tur === 'yumruk') L[4] = [-.02, -.14]; if (tur === 'cimdik') { L[4] = [-.08, -.27]; L[8] = [-.075, -.27]; }
      let ox, oy; if (tur === 'isaret' || tur === 'cimdik') { ox = 1 - (.18 + x * .64) - (L[4][0] + L[8][0]) / 2 / a; oy = .14 + y * .58 - (L[4][1] + L[8][1]) / 2; } else { ox = 1 - x; oy = y + .13; }
      return L.map(([p, q]) => ({ x: ox + p / a, y: oy + q }));
    };
    window.Worker = function (u, o) { if (!String(u).includes('hand-worker')) return new W(u, o); this.terminate = () => {}; this.postMessage = (m) => { if (m.init) return void setTimeout(() => this.onmessage({ data: { ready: true } })); m.frame.close(); setTimeout(() => this.onmessage({ data: { t: m.t, hands: window.eller.map(el), sides: window.eller.map((_, i) => 'RL'[i]) } }), 8); }; };
  });
  await page.goto(U); await page.waitForSelector('body[data-orb="gl"]');
}
const el = (...h) => page.evaluate((h) => { window.eller = h; }, h), P = (tur, x, y) => ({ tur, x: x / 1280, y: y / 800 }), orta = async (q) => { const b = await page.locator(q).first().boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
const tik = async (q) => { const [x, y] = await orta(q); await el(P('isaret', x, y)); await bekle(350); await el(P('cimdik', x, y)); await bekle(170); await el(P('isaret', x, y)); await bekle(250); };
const savur = async (x0, x1, y0 = .5, y1 = .5) => { for (let i = 0; i <= 7; i++) { await el({ tur: 'acik', x: x0 + (x1 - x0) * i / 7, y: y0 + (y1 - y0) * i / 7 }); await bekle(38); } await bekle(150); await el(); await bekle(1400); };
try {
  for (let i = 0; i < 100; i++) { try { if ((await fetch(U + '/health')).ok) break; } catch {} await new Promise((r) => setTimeout(r, 100)); }
  browser = await chromium.launch({ args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--enable-unsafe-swiftshader', ...(VIDEO ? [`--use-file-for-fake-video-capture=${VIDEO}`] : [])] });
  await ac(true);
  await T('elle menüde gezinme', async () => { await page.click('#plus'); await page.click('#menu >> text="El takibi"'); await page.waitForSelector('#cam.live'); await el(); await savur(.3, .75); assert.ok(await page.isVisible('#menu')); const [x, y] = await orta('#menu >> text="Oyunlar"'); await el(P('isaret', x, y)); await bekle(500); assert.equal(await page.locator('.el-ustu').count(), 1); await shot('el-menu'); await tik('#menu >> text="Oyunlar"'); await page.waitForSelector('body[data-stage="oyun"]'); await tik('#stage-close'); await page.waitForSelector('body:not(.staged)'); });
  await T('savurunca brifing ilerler', async () => { await page.click('#plus'); await page.click('.kare >> text="Demo göster"').catch(() => {}); await page.click('#menu >> text="Aydınlat beni"'); await page.locator('.br-nav').or(page.locator('.brifing >> text="Demo veriyle göster"')).first().waitFor(); if (!await page.locator('.br-nav').count()) await page.click('text="Demo veriyle göster"'); await page.waitForSelector('.br-nav'); await page.click('text="Duraklat"').catch(() => {}); const n = () => page.locator('.br-iz .on').count(), a = await n(); await savur(.3, .75); const b = await n(); assert.equal(b, a + 1); await savur(.75, .3); assert.equal(await n(), a); await page.click('#stage-close'); return `${a} → ${b} → ${a}`; });
  await T('onay elle verilemez', async () => { await page.evaluate(() => { const b = document.getElementById('approval'); b.dataset.eski = b.hidden; b.hidden = false; window.bas = 0; const d = document.createElement('button'); d.id = 'dene'; d.textContent = 'İzin ver'; d.onclick = () => window.bas++; b.append(d); }); await tik('#dene'); assert.equal(await page.evaluate(() => window.bas), 0); await page.evaluate(() => { const b = document.getElementById('approval'); document.getElementById('dene').remove(); b.hidden = true; }); });
  await T('elle fare Windows dışında dürüstçe reddedilir', async () => { await el(); await page.click('#plus'); await page.click('#menu >> text="Elle fare"'); await page.waitForSelector('#toast.show >> text=/yalnızca Windows/'); });
  await T('3B atölye: elle tut, taşı, büyüt, çiz', async () => {
    await page.click('#plus'); await page.click('#menu >> text="3B atölye"'); await page.waitForSelector('.sekil'); await page.click('.sekil >> text="Küp"'); await bekle(500); const oku = () => page.evaluate(async () => { await new Promise((r) => setTimeout(r, 900)); return (await (await import('/js/net.js')).call('shape.view')).items; });
    const a = (await oku())[0]; const c = await page.evaluate(() => { const b = document.querySelector('.stage3d').getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; });
    let yer = null; for (const [dx, dy] of [[0, 0], [0, 40], [-60, 40], [60, 40], [-90, 30], [-120, 60], [0, 80], [-60, 80]]) { await page.mouse.click(c[0] + dx, c[1] + dy); if (await page.locator('.sekil [role=status] >> text=/Tut ve taşı/').count()) { yer = [c[0] + dx, c[1] + dy]; break; } } assert.ok(yer, 'küp bulunamadı');
    await el(P('isaret', ...yer)); await bekle(400); await el(P('cimdik', ...yer)); await bekle(200); for (let i = 1; i <= 8; i++) { await el(P('cimdik', yer[0] + i * 22, yer[1] - i * 8)); await bekle(60); } await bekle(200); await shot('el-3b-tut');
    const at = [yer[0] + 176, yer[1] - 64]; await el(P('cimdik', ...at), P('cimdik', at[0] + 120, at[1])); await bekle(250); for (let i = 1; i <= 8; i++) { await el(P('cimdik', ...at), P('cimdik', at[0] + 120 + i * 20, at[1] + i * 10)); await bekle(60); } await el(P('isaret', ...at)); await bekle(300); await el();
    const b = (await oku())[0]; assert.ok(Math.hypot(...a.p.map((x, i) => x - b.p[i])) > .5, 'taşınmadı'); assert.ok(b.s[0] > a.s[0] * 1.3, `büyümedi ${b.s[0]}`); assert.ok(Math.abs(b.r[2]) + Math.abs(b.r[0]) > 5, 'dönmedi');
    await page.click('.sekil >> text="Kalem"'); await el(P('isaret', 700, 300)); await bekle(350); for (let i = 0; i <= 14; i++) { await el(P('cimdik', 700 + i * 22, 300 + Math.sin(i / 2) * 70)); await bekle(55); } await el(P('isaret', 1008, 300)); await bekle(300); await el(); const d = await oku(); assert.ok(d.length === 2 && d[1].t === 'cizgi' && d[1].pts.length > 5, JSON.stringify(d).slice(0, 200)); await shot('el-3b-ciz'); return `büyüme ×${(b.s[0] / a.s[0]).toFixed(1)}, çizgi ${d[1].pts.length} nokta`; });
  await T('sözle nesne ve STL', async () => { await page.click('.sekil >> text="Kalem"'); await page.fill('.sekil input', 'kırmızı araba'); await page.click('.sekil >> text="Yap"'); await page.waitForSelector('.sekil >> text=/6 parça/'); await bekle(400); await shot('el-3b-araba'); const [d] = await Promise.all([page.waitForEvent('download'), page.click('.sekil >> text="STL indir"')]), b = fs.readFileSync(await d.path()), n = b.readUInt32LE(80); assert.equal(b.length, 84 + n * 50); await page.click('.sekil >> text="Geri al"'); await page.waitForSelector('.sekil >> text=/2 parça/'); await page.click('#stage-close'); return `${n} üçgen`; });
  await T('elimde ne var', async () => { await page.fill('#input', 'elimde ne var'); await page.press('#input', 'Enter'); await page.waitForSelector('.eldeki >> text="Logitech M185 fare"', { timeout: 15000 }); assert.match(await page.textContent('.eldeki'), /450 – 700 TL.*Tahmini/); assert.equal(kare, 1); await shot('el-eldeki'); await page.click('.eldeki [aria-label=Kapat]'); });
  await page.context().close();
  if (MODELS && VIDEO) { await ac(false); await T('gerçek el modeli ve oklar', async () => { await page.click('#plus'); await page.click('#menu >> text="El takibi"'); await page.waitForSelector('#cam.live'); await page.waitForFunction(() => { const c = document.getElementById('hand'); return c?.width && c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some((v, i) => i % 4 === 3 && v > 60); }, null, { timeout: 30000, polling: 400 }); await bekle(1000); await shot('el-oklar'); }); }
  assert.deepEqual(foreign, []); assert.deepEqual(errors, []); console.log('  ✓ konsol temiz, dış istek yok');
} catch (e) { console.error(e); code = 1; } finally { await browser?.close(); core.kill('SIGKILL'); ollama.close(); ollama.closeAllConnections(); fs.rmSync(tmp, { recursive: true, force: true }); }
process.exit(code);
