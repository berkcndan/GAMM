// Masaüstü uygulamasının gerçek Electron testi.  ELECTRON=<electron yolu> node tests/e2e/uygulama.mjs [görüntü klasörü]
import { createRequire } from 'node:module';
import http from 'node:http';
import net from 'node:net';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const { _electron } = createRequire(import.meta.url)('playwright');
const ROOT = path.resolve(import.meta.dirname, '../..'), home = fs.mkdtempSync(path.join(os.tmpdir(), 'gamm-app-')), shots = process.argv[2], OLL = 11997;
const TRAIT = JSON.stringify({ ozellikler: [{ baslik: 'Sorumluluk alıyor', aciklama: 'İşi üstleniyor', mesajlar: [2, 7, 17] }], yaklasim: 'Net saat ver.' });
const ollama = http.createServer(async (q, s) => { let b = ''; for await (const c of q) b += c; if (q.url === '/api/tags') return s.end('{"models":[{"name":"gemma3:4b"}]}'); if (q.url === '/api/show') return s.end('{"capabilities":[]}'); s.end(JSON.stringify({ message: { content: b.includes('nasıl biri') ? TRAIT : 'Merhaba, uygulamadan yazıyorum.' } }) + '\n'); }).listen(OLL, '127.0.0.1');
// Kayıt tutan vekil: uygulamanın kendiliğinden kurduğu her dış bağlantı burada görünür.
const seen = [], up = process.env.HTTPS_PROXY && new URL(process.env.HTTPS_PROXY), relay = http.createServer().on('connect', (q, c, head) => { seen.push(q.url); const [h, p] = q.url.split(':'), s = up ? net.connect(+up.port || 80, up.hostname) : net.connect(+p, h);
  s.on('connect', () => { if (up) s.write(`CONNECT ${q.url} HTTP/1.1\r\nHost: ${q.url}\r\n${up.username ? `Proxy-Authorization: Basic ${Buffer.from(`${decodeURIComponent(up.username)}:${decodeURIComponent(up.password)}`).toString('base64')}\r\n` : ''}\r\n`); else c.write('HTTP/1.1 200 OK\r\n\r\n'); if (head.length) s.write(head); s.pipe(c); c.pipe(s); }); s.on('error', () => c.destroy()); c.on('error', () => s.destroy()); }).listen(11996, '127.0.0.1');
const PX = 'http://127.0.0.1:11996', env = { ...process.env, HTTPS_PROXY: PX, HTTP_PROXY: PX, https_proxy: PX, http_proxy: PX, ALL_PROXY: PX, all_proxy: PX, NO_PROXY: '127.0.0.1,localhost', no_proxy: '127.0.0.1,localhost', GAMM_KOD: ROOT, GAMM_PYTHON: process.env.PYTHON || 'python3', GAMM_KULLANICI: home, OLLAMA_HOST: `127.0.0.1:${OLL}`, GROQ_API_KEY: '', GEMINI_API_KEY: '' };
let code = 0; const ok = (n, x = '') => console.log('  ✓', n, x), t0 = Date.now();
const args = [path.join(ROOT, 'masaustu'), '--no-sandbox', '--enable-unsafe-swiftshader'], ap = await _electron.launch({ executablePath: process.env.ELECTRON, args, env });
try {
  const w = await ap.firstWindow(); w.setDefaultTimeout(12000); const errors = []; w.on('pageerror', (e) => errors.push(e.message)); const shot = (p, n) => shots && p.screenshot({ path: path.join(shots, n + '.png') });
  await w.waitForSelector('body[data-orb="gl"]', { timeout: 30000 }); ok('uygulama kendi penceresinde açıldı', `(${Date.now() - t0} ms)`);
  const info = await ap.evaluate(({ BrowserWindow, app }) => { const x = BrowserWindow.getAllWindows()[0]; return { title: x.getTitle(), menu: x.isMenuBarVisible(), port: process.argv.some((a) => /remote-debugging-port/.test(a)), data: app.getPath('userData') }; }); assert.equal(info.title, 'GAMM');
  await w.fill('#input', 'merhaba'); await w.press('#input', 'Enter'); await w.waitForSelector('text=/uygulamadan yazıyorum/'); assert.ok(fs.existsSync(path.join(home, 'veri/archive.db'))); ok('sohbet çalıştı, veri kullanıcı klasöründe'); await shot(w, 'app-1');
  assert.equal(await w.evaluate(() => fetch('https://example.com').then(() => 'gitti', () => 'engellendi')), 'engellendi'); assert.equal(await w.evaluate(() => navigator.permissions.query({ name: 'geolocation' }).then((p) => p.state)), 'denied'); ok('arayüz internete çıkamıyor');
  await w.click('#cam-btn').catch(() => {}); await w.waitForTimeout(800);
  // --- WhatsApp kendi penceresinde (sahte site; gerçek kabuk yolu) ---
  await ap.evaluate(({ session }, html) => { for (const [k, h] of Object.entries(html)) session.fromPartition(`persist:hesap-${k}`).protocol.handle('https', () => new Response(h, { headers: { 'content-type': 'text/html; charset=utf-8' } })); }, { whatsapp: fs.readFileSync(path.join(ROOT, 'tests/ornek/whatsapp.html'), 'utf8'), instagram: fs.readFileSync(path.join(ROOT, 'tests/ornek/instagram.html'), 'utf8') });
  await w.click('#open-panel'); await w.click('[data-tab="kopruler"]'); const nw = ap.waitForEvent('window'); await w.locator('#tab .item', { hasText: 'QR kodunu' }).locator('button').click(); await w.click('#approval >> text="Bu oturum"'); const wa = await nw; await wa.waitForFunction(() => window.login); assert.doesNotMatch(await wa.evaluate(() => navigator.userAgent), /Electron|gamm/i);
  await w.waitForSelector('text=/açılan pencerede giriş yap/'); await wa.evaluate(() => login()); await w.waitForSelector('#tab >> text="Ece Kaya"'); ok('WhatsApp GAMM’ın kendi penceresinde bağlandı');
  await ap.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find((x) => x.getTitle().startsWith('WhatsApp')).close()); assert.equal(await ap.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find((x) => x.getTitle().startsWith('WhatsApp'))?.isVisible()), false);
  const d = w.locator('#tab details:has(summary:text("nasıl biri"))').first(); await d.locator('summary').click(); await d.locator('text="Nasıl biri?"').click(); await w.waitForSelector('text=/Sorumluluk alıyor/', { timeout: 40000 }); ok('pencere gizliyken sohbet okundu, “nasıl biri” çıktı'); await shot(w, 'app-2');
  await d.locator('textarea').fill('Saat 5 uygun mu?\ngeç kalma'); await d.locator('text="Gönder (onay ister)"').click(); await w.click('#approval >> text="Onayla"'); await w.waitForSelector('#toast >> text="Gönderildi."', { timeout: 25000 }); assert.deepEqual(await wa.evaluate(() => sent), [['Ece Kaya', 'Saat 5 uygun mu?\ngeç kalma']]); ok('mesaj onaydan sonra birebir gitti');
  await w.click('[data-tab="gizlilik"]'); const gone = wa.waitForEvent('close'); await w.click('text="Dışarıya kapat"'); await gone; await w.click('text="Dışarıya kapalı. Yeniden aç"'); ok('dışarıya kapatınca WhatsApp penceresi kapandı'); await w.click('#close-panel');
  // --- ekran seçici ---
  await w.click('#plus'); await w.click('#menu >> text="Merak penceresi"'); const pw = ap.waitForEvent('window'); await w.click('text="Pencere seç"'); const pick = await pw; await pick.waitForSelector('button'); await shot(pick, 'app-3'); await pick.locator('button').first().click().catch(() => {}); await w.waitForSelector('text=/sürükleyerek seç/'); ok('ekran seçici çalıştı'); await w.click('#stage-close');
  await w.waitForTimeout(3000); assert.deepEqual(seen, []); ok('uygulama kendiliğinden hiçbir yere bağlanmadı');
  // --- içeriden kurulum (gerçek indirme) ---
  await w.click('#open-panel'); await w.click('[data-tab="gamm"]'); await w.locator('#tab .item', { hasText: 'Kamerayla el takibi' }).locator('button').click(); await w.waitForSelector('#toast >> text="Kuruldu."', { timeout: 45000 }); await w.waitForTimeout(400); assert.match(await w.locator('#tab .item', { hasText: 'Kamerayla el takibi' }).textContent(), /Kurulu/); ok('el takibi uygulamanın içinden kuruldu'); await w.locator('#tab h3', { hasText: 'Yerel özellikler' }).scrollIntoViewIfNeeded(); await shot(w, 'app-4');
  const vis = () => ap.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find((x) => x.getTitle().startsWith('GAMM')).isVisible()), shut = () => ap.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find((x) => x.getTitle().startsWith('GAMM')).close());
  await shut(); await new Promise((r) => setTimeout(r, 800)); assert.equal(await vis(), false); await w.evaluate(() => 1);
  await w.evaluate(async () => { const n = await import('/js/net.js'); await n.call('remind.test', { what: 'bilgisayar' }); }); await w.waitForSelector('.arama.cagri', { state: 'attached' }); await new Promise((r) => setTimeout(r, 800)); assert.equal(await vis(), true); await w.click('.arama >> text="Reddet"'); ok('pencere kapanınca arka planda kaldı, arama gelince öne çıktı');
  assert.deepEqual(errors, []);
} catch (e) { code = 1; console.error('  ✗', e.message.split('\n').slice(0, 5).join(' | ')); for (const [i, p] of ap.windows().entries()) await p.screenshot({ path: path.join(shots || home, `app-hata-${i}.png`) }).catch(() => {}); console.error(fs.readFileSync(path.join(home, 'gamm.log'), 'utf8').split('\n').slice(-25).join('\n')); }
const t = Date.now(); await Promise.race([ap.close(), new Promise((r) => setTimeout(r, 12000))]); const log = fs.readFileSync(path.join(home, 'gamm.log'), 'utf8');
if (/çekirdek kapandı \(0\)/.test(log)) ok('kapanınca çekirdek de düzgün kapandı', `(${Date.now() - t} ms)`); else { code = 1; console.error('  ✗ çekirdek düzgün kapanmadı', log.split('\n').slice(-6)); }
relay.close(); relay.closeAllConnections(); ollama.close(); ollama.closeAllConnections(); fs.rmSync(home, { recursive: true, force: true }); process.exit(code);
