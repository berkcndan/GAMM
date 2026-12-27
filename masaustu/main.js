// GAMM masaüstü uygulaması. Python çekirdeğini gizli çalıştırır, arayüzü kendi penceresinde gösterir.
// Çekirdekle stdin/stdout üzerinden konuşur (gamm/core/kabuk.py); uzaktan denetim portu açılmaz.
const { app, BrowserWindow, Menu, desktopCapturer, dialog, ipcMain, nativeTheme, Tray, session, shell, globalShortcut, powerMonitor, screen } = require('electron');
const { nobet } = require('./nobet');
const { spawn } = require('node:child_process');
const fs = require('node:fs'), net = require('node:net'), path = require('node:path'), readline = require('node:readline');

const WIN = process.platform === 'win32', RES = process.resourcesPath, MARK = '@@GAMM ';
const CODE = process.env.GAMM_KOD || path.join(RES, 'kod'), PYTHON = process.env.GAMM_PYTHON || path.join(RES, 'python', WIN ? 'python.exe' : 'bin/python3');
const ICON = path.join(__dirname, WIN ? 'gamm.ico' : 'gamm.png'), LINKS = new Set(['wa.me', 'ig.me', 'www.instagram.com', 'instagram.com', 'console.groq.com', 'aistudio.google.com', 'ollama.com', 'github.com', 'subscribe.linphone.org', 'discord.com', 'www.aa.com.tr', 'www.trthaber.com', 'www.ntv.com.tr', 'www.hurriyet.com.tr', 'www.sozcu.com.tr', 'www.cnnturk.com']);
const UP = global.GAMM_GUNCELLEME || { state: '', ok() {}, pending: () => false, rollback: () => false };
let tray = null, back = { on: true, login: false }, exiting = false;
let main = null, core = null, url = '', quitting = false, logFile = null, tail = [];

app.setName('GAMM'); if (WIN) app.setAppUserModelId('GAMM.Asistan');
if (process.env.GAMM_KULLANICI) app.setPath('userData', process.env.GAMM_KULLANICI);
nativeTheme.themeSource = 'dark'; Menu.setApplicationMenu(null);
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
for (const s of ['enable-unsafe-swiftshader', 'ignore-gpu-blocklist', 'disable-gpu-process-crash-limit']) app.commandLine.appendSwitch(s);      // ekran kartı düşerse 3B bırakılmaz
const YAZILIM = path.join(app.getPath('userData'), 'yazilim-cizim'), gpu = []; try { if (Date.now() - fs.statSync(YAZILIM).mtimeMs < 7 * 864e5) app.disableHardwareAcceleration(); } catch {}      // sürücü üst üste çöktüyse bir hafta işlemciyle çizilir
app.on('child-process-gone', (_, d) => { log(`${d.type} süreci düştü: ${d.reason}`); if (d.type !== 'GPU' || d.reason === 'clean-exit') return; gpu.push(Date.now()); if (gpu.filter((t) => Date.now() - t < 600000).length === 3) try { fs.writeFileSync(YAZILIM, ''); } catch {} });
for (const s of ['disable-component-update', 'disable-background-networking', 'disable-domain-reliability', 'no-pings']) app.commandLine.appendSwitch(s);      // Chromium kendi başına Google'a bağlanmasın
app.on('session-created', (s) => { s.setSpellCheckerLanguages([]); s.setSpellCheckerEnabled(false); s.setSpellCheckerDictionaryDownloadURL('http://127.0.0.1:9/'); });      // yoksa açılışta sözlük indirir
if (!app.requestSingleInstanceLock()) app.quit(); else { app.on('second-instance', raise); app.whenReady().then(start).catch(fail); }

function raise() { if (!main) return; if (main.isMinimized()) main.restore(); main.show(); main.focus(); }
function log(line) { tail.push(line); if (tail.length > 60) tail.shift(); logFile?.write(line + '\n'); }
const own = (u) => { try { return new URL(u).origin === url; } catch { return false; } };
const freePort = () => new Promise((ok, no) => { const s = net.createServer(); s.on('error', no); s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => ok(port)); }); });

let izle = null;
async function start() {
  const home = app.getPath('userData'), data = path.join(home, 'veri'); fs.mkdirSync(data, { recursive: true });
  const lp = path.join(home, 'gamm.log'); try { if (fs.statSync(lp).size > 2e6) fs.renameSync(lp, lp + '.eski'); } catch {}
  logFile = fs.createWriteStream(lp, { flags: 'a' }); if (UP.state) log(`güncelleme: ${UP.state}`); log(`--- ${new Date().toISOString()} GAMM ${app.getVersion()}`);
  const port = await freePort(); url = `http://127.0.0.1:${port}`; guard(); await session.defaultSession.setProxy({ mode: 'direct' });      // arayüz yalnızca bu bilgisayarla konuşur; VPN'in vekil ayarına uğramaz
  main = new BrowserWindow({ width: 1280, height: 820, minWidth: 420, minHeight: 560, backgroundColor: '#0b0c0f', show: false, icon: ICON, title: 'GAMM', webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false, backgroundThrottling: false } });
  main.once('ready-to-show', () => { if (!process.argv.includes('--gizli')) main.show(); });
  main.on('close', (e) => { if (back.on && tray && !exiting && !quitting && !failed) { e.preventDefault(); main.hide(); if (!told) { told = true; tray.displayBalloon?.({ iconType: 'none', title: 'GAMM çalışmaya devam ediyor', content: 'Sağ alttaki simgeden açabilir ya da çıkabilirsin.' }); } } }); main.on('closed', () => { main = null; app.quit(); }); main.on('page-title-updated', (e) => e.preventDefault());
  main.webContents.setWindowOpenHandler(({ url: u }) => { try { const p = new URL(u); if (p.protocol === 'https:' && LINKS.has(p.hostname)) shell.openExternal(u); } catch {} return { action: 'deny' }; });
  main.webContents.on('will-navigate', (e, u) => { if (!own(u)) e.preventDefault(); });
  main.webContents.on('before-input-event', (e, i) => { if (i.type === 'keyDown' && i.key === 'F11') main.setFullScreen(!main.isFullScreen()); });
  main.webContents.on('render-process-gone', (_, d) => { log(`arayüz düştü: ${d.reason}`); if (!quitting && main) main.loadURL(url); });
  makeTray();
  await main.loadFile(path.join(__dirname, 'acilis.html'));
  globalShortcut.register('Control+Alt+G', () => (main?.isFocused() ? main.minimize() : raise()));
  globalShortcut.register('Control+Alt+S', () => shoot().then(() => { raise(); setTimeout(() => tell({ event: 'shot' }), 300); }).catch((e) => log(`ekran alınamadı: ${e.message}`)));
  launch(port, data, home);
  for (let i = 0; i < 480; i++) {
    if (!core || quitting) return; try { if ((await fetch(url + '/health')).ok) { if (UP.pending()) { UP.ok(); log('güncelleme tamam'); } if (main) await main.loadURL(url); if (!izle) izle = nobet({ url: () => url, pencere: () => main, hazir: () => core && !quitting && !failed && !toparla, yeniden: () => { toparla = true; tail = []; core?.kill('SIGKILL'); }, log, dokum: () => tail.slice(-60), uyandi: (f) => powerMonitor.on('resume', f) }); return; } } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  fail(new Error('Çekirdek iki dakikada açılmadı.'));
}

function launch(port, data, home) {
  const env = { ...process.env, ...(toparla ? { GAMM_TAKILDI: '1' } : {}), GAMM_PORT: String(port), GAMM_DATA: data, GAMM_ENV: path.join(home, 'anahtarlar.env'), PYTHONUTF8: '1', PYTHONUNBUFFERED: '1', PYTHONNOUSERSITE: '1' };
  for (const k of ['PYTHONHOME', 'PYTHONPATH', 'ELECTRON_RUN_AS_NODE']) delete env[k];
  core = spawn(PYTHON, ['-m', 'gamm', '--uygulama'], { cwd: CODE, env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
  core.on('error', fail); core.stdin.on('error', () => {});
  readline.createInterface({ input: core.stdout }).on('line', (l) => (l.startsWith(MARK) ? serve(l) : log(l))); readline.createInterface({ input: core.stderr }).on('line', log);
  core.on('exit', (c) => { core = null; log(`çekirdek kapandı (${c})`); if (toparla && !quitting) { launch(port, data, home); toparla = false; return; } if (!quitting) fail(new Error(`Çekirdek beklenmedik şekilde kapandı (${c}).`)); });
}
let toparla = false;
let told = false;
function makeTray() {
  try { tray = new Tray(ICON); } catch { return; }
  tray.setToolTip('GAMM'); tray.on('click', raise); tray.setContextMenu(Menu.buildFromTemplate([{ label: 'GAMM’ı aç', click: raise }, { type: 'separator' }, { label: 'Çık', click: () => { exiting = true; app.quit(); } }]));
}
let failed = false;
function fail(e) {
  if (failed || quitting) return; failed = true; log(`HATA ${e.stack || e}`);
  if (UP.pending()) { quitting = true; core?.kill(); setTimeout(() => { let ok = false; try { ok = UP.rollback(); } catch (x) { log(`geri alınamadı: ${x.message}`); } log(`yeni sürüm açılamadı, eskiye dönüş: ${ok}`); app.relaunch(); app.exit(); }, 1500); return; }      // bozuk güncelleme kendiliğinden geri alınır
  const n = dialog.showMessageBoxSync({ type: 'error', title: 'GAMM', message: 'GAMM açılamadı', detail: `${e.message}\n\n${tail.slice(-8).join('\n')}`, buttons: ['Yeniden dene', 'Günlüğü aç', 'Kapat'], defaultId: 0, cancelId: 2, noLink: true });
  if (n === 1) shell.showItemInFolder(path.join(app.getPath('userData'), 'gamm.log')); if (n === 0) app.relaunch(); app.quit();
}

// ---------- arayüz oturumu: yalnızca kendi adresi ----------
function guard() {
  const s = session.defaultSession, may = new Set(['media', 'display-capture', 'clipboard-read', 'clipboard-sanitized-write', 'notifications', 'fullscreen']);
  s.setPermissionRequestHandler((wc, p, cb, d) => cb(own(d.requestingUrl || wc.getURL()) && may.has(p))); s.setPermissionCheckHandler((_, p, origin) => own(origin) && may.has(p));
  s.webRequest.onBeforeRequest((d, cb) => cb({ cancel: !/^(file|data|blob|devtools):/.test(d.url) && !own(d.url.replace(/^ws:/, 'http:')) }));      // arayüz internete hiç çıkmaz
  s.setDisplayMediaRequestHandler((_, cb) => pickScreen().then((v) => (v ? cb({ video: v }) : cb(null))).catch(() => cb(null)));
}
async function pickScreen() {
  let src = [];
  for (let i = 0; i < 8 && !src.length; i++) {                                             // liste ilk istekte bazen boş döner
    if (i) await new Promise((r) => setTimeout(r, 250));
    src = (await desktopCapturer.getSources({ types: ['window', 'screen'], thumbnailSize: { width: 320, height: 200 } }).catch(() => [])).filter((x) => x.name !== 'GAMM');
  }
  const w = new BrowserWindow({ parent: main, modal: true, width: 760, height: 560, backgroundColor: '#14161b', title: 'Pencere seç', icon: ICON, webPreferences: { sandbox: true, contextIsolation: true, preload: path.join(__dirname, 'secici-onyukleme.js') } });
  return new Promise((ok) => {
    const got = (e, id) => { if (e.sender === w.webContents) { ok(src.find((x) => x.id === id) || null); w.close(); } }; ipcMain.on('secildi', got);
    w.on('closed', () => { ipcMain.off('secildi', got); ok(null); }); w.webContents.once('did-finish-load', () => w.webContents.send('kaynaklar', src.map((x) => ({ id: x.id, name: x.name, img: x.thumbnail.isEmpty() ? '' : x.thumbnail.toDataURL() })))); w.loadFile(path.join(__dirname, 'secici.html'));
  });
}

// ---------- hesap pencereleri: çekirdeğin izin kapısından geçen istekler ----------
const TITLES = { whatsapp: 'WhatsApp', instagram: 'Instagram', alisveris: 'Alışveriş' }, HOSTS = { whatsapp: /(^|\.)whatsapp\.com$/, instagram: /(^|\.)(instagram|facebook)\.com$/, alisveris: /(^|\.)(akakce\.com|amazon\.com\.tr|direnc\.net|hepsiburada\.com|idefix\.com|incehesap\.com|itopya\.com|koctas\.com\.tr|mediamarkt\.com\.tr|n11\.com|pttavm\.com|robolinkmarket\.com|robotistan\.com|teknosa\.com|trendyol\.com|vatanbilgisayar\.com)$/ }, wins = new Map(), KEYS = { Enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' }, Escape: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 } };
const part = (k) => session.fromPartition(`persist:hesap-${k}`);
const cdp = (k, m, p) => { const w = wins.get(k); if (!w) throw new Error('pencere kapalı'); return w.webContents.debugger.sendCommand(m, p); };
async function run(k, expression) { if (k === 'alisveris' && !HOSTS[k].test(new URL(wins.get(k)?.webContents.getURL() || 'about:blank').hostname)) throw new Error('mağaza sayfasında değil');      // banka ya da ödeme sayfasına GAMM hiç dokunmaz
  const r = await cdp(k, 'Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.split('\n')[0] || 'sayfa hatası'); return r.result.value; }
/** Farenin bulunduğu ekranın tek karesi. Bellekte durur, diske yazılmaz, istenince bir kez verilir. */
let shot = null;
async function shoot() {
  const d = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()), k = d.scaleFactor || 1, src = await desktopCapturer.getSources({ types: ['screen'], thumbnailSize: { width: Math.round(d.size.width * k), height: Math.round(d.size.height * k) } });
  const s = src.find((x) => x.display_id === String(d.id)) || src[0]; if (!s || s.thumbnail.isEmpty()) throw new Error('ekran görüntüsü alınamadı'); shot = s.thumbnail.toJPEG(92).toString('base64');
}
const OPS = {
  /** Ders notlarını PDF yapar: betiksiz, ağsız gizli pencere. Dosya İndirilenler'e yazılır, klasörü gösterilir. */
  async pdf({ html, name }) {
    const w = new BrowserWindow({ show: false, webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, javascript: false, partition: 'pdf' } }), tmp = path.join(app.getPath('temp'), `gamm-${process.pid}-${Date.now()}.html`);
    try {
      w.webContents.session.webRequest.onBeforeRequest((d, cb) => cb({ cancel: !d.url.startsWith('file:') })); fs.writeFileSync(tmp, String(html), 'utf8'); await w.loadFile(tmp);
      const b = await w.webContents.printToPDF({ pageSize: 'A4', printBackground: true, preferCSSPageSize: true, displayHeaderFooter: true, headerTemplate: '<span></span>', footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#888"><span class="pageNumber"></span> / <span class="totalPages"></span></div>' });
      const base = path.join(app.getPath('downloads'), path.basename(String(name)).slice(0, 90)); let to = `${base}.pdf`; for (let i = 2; fs.existsSync(to); i++) to = `${base} (${i}).pdf`;
      fs.mkdirSync(path.dirname(to), { recursive: true }); fs.writeFileSync(to, b); shell.showItemInFolder(to); return to;
    } finally { w.destroy(); fs.rmSync(tmp, { force: true }); }
  },
  async shot({ last }) {
    if (!last || !shot) { const v = main?.isVisible() && !main.isMinimized(); if (v) { main.hide(); await new Promise((r) => setTimeout(r, 380)); } try { await shoot(); } finally { if (v) { main.show(); main.focus(); } } }
    const s = shot; shot = null; return s;
  },
  async open({ k, url: u, quiet }) {
    if (!TITLES[k] || !HOSTS[k].test(new URL(u).hostname)) throw new Error('bilinmeyen hesap'); if (wins.has(k)) return quiet ? OPS.go({ k, url: u }) : OPS.show({ k });
    const s = part(k); s.setPermissionRequestHandler((_, p, cb) => cb(false)); s.setPermissionCheckHandler(() => false); s.removeAllListeners('will-download'); s.on('will-download', (e) => e.preventDefault());
    s.setUserAgent(s.getUserAgent().replace(/ (?:gamm|GAMM|Electron)\/\S+/g, ''));                       // Electron adı görünürse WhatsApp Web “tarayıcı desteklenmiyor” diyip açılmıyor
    const shop = k === 'alisveris', w = new BrowserWindow({ show: !quiet, width: 1180, height: 820, title: `${TITLES[k]} · GAMM`, icon: ICON, backgroundColor: '#14161b', webPreferences: { session: s, sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false, backgroundThrottling: false } });
    wins.set(k, w); w.on('page-title-updated', (e) => e.preventDefault());
    w.on('close', (e) => { if (!quitting && wins.get(k) === w) { e.preventDefault(); w.hide(); } });      // kullanıcı kapatınca gizlenir; bağlantı sürer
    w.webContents.on('render-process-gone', () => { if (wins.get(k) === w) { wins.delete(k); w.destroy(); tell({ event: 'closed', k }); } });
    w.webContents.setWindowOpenHandler(({ url: x }) => { if (shop && x.startsWith('https://') && HOSTS[k].test(new URL(x).hostname)) { w.loadURL(x).catch(() => {}); return { action: 'deny' }; } if (x.startsWith('https://')) shell.openExternal(x); return { action: 'deny' }; });
    w.webContents.on('will-navigate', (e, x) => { if (shop ? !x.startsWith('https://') : !HOSTS[k].test(new URL(x).hostname)) { e.preventDefault(); if (x.startsWith('https://')) shell.openExternal(x); } });
    try { await w.loadURL(u); w.webContents.debugger.attach('1.3'); await cdp(k, 'Emulation.setFocusEmulationEnabled', { enabled: true }); } catch (e) { wins.delete(k); w.destroy(); throw e; }
  },
  async go({ k, url: u }) { const w = wins.get(k); if (!w || k !== 'alisveris' || !HOSTS[k].test(new URL(u).hostname)) throw new Error('bilinmeyen adres'); await w.loadURL(u).catch((e) => { if (e.code !== 'ERR_ABORTED') throw e; }); return null; },      // ERR_ABORTED: site kendisi yönlendirdi
  js: ({ k, code }) => run(k, code),
  async click({ k, code }) {
    const p = await run(k, `(() => { const n = ${code}; if (!n) return null; n.scrollIntoView({ block: 'nearest' }); const r = n.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`); if (!p) return false;
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await cdp(k, 'Input.dispatchMouseEvent', { type, ...p, button: type === 'mouseMoved' ? 'none' : 'left', clickCount: type === 'mouseMoved' ? 0 : 1 }); return true;
  },
  type: ({ k, text }) => cdp(k, 'Input.insertText', { text }).then(() => null),
  async key({ k, name }) { const n = name.replace('Shift+', ''), q = { ...KEYS[n], modifiers: name.startsWith('Shift+') ? 8 : 0 }; if (!KEYS[n]) throw new Error('bilinmeyen tuş'); await cdp(k, 'Input.dispatchKeyEvent', { type: 'keyDown', ...q }); await cdp(k, 'Input.dispatchKeyEvent', { type: 'keyUp', ...q }); return null; },
  background({ on, login }) { back = { on: !!on, login: !!login }; if (WIN && app.isPackaged) app.setLoginItemSettings({ name: 'GAMM', openAtLogin: back.login, args: ['--gizli'] }); return null; },
  front() { if (!main) return null; main.show(); main.setAlwaysOnTop(true); main.setAlwaysOnTop(false); main.flashFrame(true); return null; },
  quit() { exiting = true; setTimeout(() => app.quit(), 300); return null; },
  hide() { main?.[tray ? 'hide' : 'minimize'](); return null; },
  full({ on }) { main?.setFullScreen(!!on); return null; },
  restart() { exiting = true; setTimeout(() => { app.relaunch(); app.quit(); }, 300); return null; },
  show({ k }) { const w = wins.get(k); w?.show(); w?.focus(); return null; },
  close({ k }) { const w = wins.get(k); wins.delete(k); w?.destroy(); return null; },
  async forget({ k }) { OPS.close({ k }); if (!TITLES[k]) throw new Error('bilinmeyen hesap'); await part(k).clearStorageData(); await part(k).clearCache(); return null; },
};
const tell = (m) => core?.stdin.write(JSON.stringify(m) + '\n'); Object.assign(OPS, require('./yayin')({ main: () => main, tell, app }));
async function serve(line) { let m; try { m = JSON.parse(line.slice(MARK.length)); } catch { return; } try { if (!Object.hasOwn(OPS, m.op)) throw new Error('bilinmeyen işlem'); tell({ id: m.id, ok: true, data: (await OPS[m.op](m)) ?? null }); } catch (e) { tell({ id: m.id, ok: false, error: e.message }); } }

// ---------- kapanış: çekirdek verisini kapatsın, sonra çık ----------
app.on('window-all-closed', () => app.quit());
app.on('before-quit', (e) => {
  if (quitting) return; quitting = true; globalShortcut.unregisterAll(); for (const w of wins.values()) w.destroy(); wins.clear(); if (!core) return;
  e.preventDefault(); const t = setTimeout(() => core?.kill(), 6000), c = core; c.once('exit', () => { clearTimeout(t); app.quit(); }); c.stdin.end();
});
