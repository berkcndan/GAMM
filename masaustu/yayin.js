'use strict';
// Yayın modu: ekranın üstünde tıklanamayan saydam işaret katmanı ve küçük komut çubuğu. İkisi de ekran görüntüsüne çıkmaz.
const { BrowserWindow, desktopCapturer, ipcMain, screen, shell } = require('electron'), path = require('path');
module.exports = ({ main, tell, app }) => {
  let ust = null, cubuk = null, ekran = null, son = null;
  const WP = { sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false, preload: path.join(__dirname, 'yayin-onyukleme.js'), backgroundThrottling: false };
  const pencere = (o) => { const w = new BrowserWindow({ frame: false, transparent: true, hasShadow: false, resizable: false, maximizable: false, minimizable: false, fullscreenable: false, skipTaskbar: true, show: false, title: 'GAMM yayın', webPreferences: WP, ...o }); w.setAlwaysOnTop(true, 'screen-saver'); w.setContentProtection(true); w.webContents.on('will-navigate', (e) => e.preventDefault()); w.webContents.setWindowOpenHandler(() => ({ action: 'deny' })); return w; };
  ipcMain.on('yayin', (e, m) => { if (!cubuk || e.sender !== cubuk.webContents || !m || !['komut', 'kapat', 'devam', 'tekrar', 'boy'].includes(m.ne)) return; if (m.ne === 'boy') { const b = cubuk.getBounds(), h = Math.max(56, Math.min(320, Math.round(+m.h || 56))); if (h !== b.height) cubuk.setBounds({ ...b, y: b.y + b.height - h, height: h }); return; } tell({ event: 'yayin', ne: m.ne, metin: String(m.metin || '').slice(0, 500) }); });
  const kapat = () => { for (const w of [ust, cubuk]) if (w && !w.isDestroyed()) w.destroy(); ust = cubuk = son = ekran = null; };
  return {
    async yayin_ac() {
      kapat(); ekran = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()); const b = ekran.bounds, a = ekran.workArea, G = Math.min(620, a.width - 24);
      ust = pencere({ ...b, focusable: false }); ust.setIgnoreMouseEvents(true); cubuk = pencere({ x: a.x + Math.round((a.width - G) / 2), y: a.y + a.height - 56 - 14, width: G, height: 56, focusable: true });
      const c = cubuk; c.on('closed', () => { if (cubuk === c) { cubuk = null; tell({ event: 'yayin', ne: 'kapat' }); } });
      await Promise.all([ust.loadFile(path.join(__dirname, 'yayin.html')), cubuk.loadFile(path.join(__dirname, 'cubuk.html'))]); ust.showInactive(); cubuk.show(); main()?.minimize(); return { w: b.width, h: b.height };
    },
    /** O anki tek kare. Bellekte durur; çevresini büyütmek için bir sonraki kareye dek saklanır. */
    async yayin_kare() {
      if (!ekran) throw new Error('yayın kapalı'); const m = main(); if (m?.isVisible() && !m.isMinimized()) { m.minimize(); await new Promise((r) => setTimeout(r, 420)); }
      const d = screen.getAllDisplays().find((x) => x.id === ekran.id) || screen.getPrimaryDisplay(), k = d.scaleFactor || 1, w = Math.round(d.size.width * k), h = Math.round(d.size.height * k), src = await desktopCapturer.getSources({ types: ['screen'], thumbnailSize: { width: w, height: h } }), s = src.find((x) => x.display_id === String(d.id)) || src[0];
      if (!s || s.thumbnail.isEmpty()) throw new Error('ekran görüntüsü alınamadı'); son = s.thumbnail; const p = screen.dipToScreenPoint ? screen.dipToScreenPoint({ x: d.bounds.x, y: d.bounds.y }) : { x: d.bounds.x, y: d.bounds.y }, q = son.getSize(), en = Math.min(1600, q.width);
      return { jpg: (en < q.width ? son.resize({ width: en, quality: 'best' }) : son).toJPEG(84).toString('base64'), w, h, x0: p.x, y0: p.y };
    },
    yayin_kes({ x, y, w, h }) { if (!son) throw new Error('kare yok'); const q = son.getSize(), r = { x: Math.round(x * q.width), y: Math.round(y * q.height), width: Math.round(w * q.width), height: Math.round(h * q.height) }; r.width = Math.min(r.width, q.width - r.x); r.height = Math.min(r.height, q.height - r.y); const c = son.crop(r); return (r.width < 900 ? c.resize({ width: 900, quality: 'best' }) : c).toJPEG(88).toString('base64'); },
    yayin_isaret(m) { const { id: _, op: __, ...v } = m; for (const w of [ust, cubuk]) if (w && !w.isDestroyed()) w.webContents.send('isaret', v); return null; },
    yayin_kapat() { kapat(); const m = main(); if (m?.isMinimized()) { m.restore(); m.show(); m.focus(); } return null; },
    indirilenler: () => app.getPath('downloads'),
    goster({ yol }) { const p = path.resolve(String(yol)), kok = path.resolve(app.getPath('downloads')) + path.sep; if (!p.startsWith(kok)) throw new Error('bu dosya gösterilemez'); shell.showItemInFolder(p); return null; },
  };
};
