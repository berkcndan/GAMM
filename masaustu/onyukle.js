// İlk çalışan dosya: hazır güncellemeyi yerleştirir, açılamayan sürümü geri alır, sonra main.js'i başlatır.
const fs = require('node:fs'), path = require('node:path');
const RES = path.dirname(__dirname), P = (...a) => path.join(RES, ...a), NEW = P('yeni'), OLD = P('eski'), MARK = P('denemede.json');
const PARTS = ['kod', 'app'], copy = (a, b) => fs.cpSync(a, b, { recursive: true, force: true });
// Windows'ta dosya bir an kilitli kalabilir: birkaç kez dene.
function move(a, b) { for (let i = 0; ; i++) { try { fs.renameSync(a, b); return; } catch (e) { if (i > 20) throw e; Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 150); } } }
function rollback() {
  if (!fs.existsSync(path.join(OLD, 'kod', 'gamm'))) return false;
  fs.rmSync(P('kod'), { recursive: true, force: true }); move(path.join(OLD, 'kod'), P('kod')); copy(path.join(OLD, 'app'), P('app')); fs.rmSync(OLD, { recursive: true, force: true }); fs.rmSync(MARK, { force: true }); return true;
}
function install() {
  const ready = JSON.parse(fs.readFileSync(path.join(NEW, 'hazir.json'), 'utf8')); fs.rmSync(OLD, { recursive: true, force: true }); fs.mkdirSync(OLD);
  copy(P('app'), path.join(OLD, 'app')); copy(P('kod'), path.join(OLD, 'kod')); fs.writeFileSync(MARK, JSON.stringify({ surum: ready.surum, deneme: 0 }));      // önce tam yedek, sonra değişiklik
  try { fs.rmSync(P('kod'), { recursive: true, force: true }); move(path.join(NEW, 'kod'), P('kod')); copy(path.join(NEW, 'app'), P('app')); } catch (e) { rollback(); throw e; } finally { fs.rmSync(NEW, { recursive: true, force: true }); }
}
const update = { state: '', ok() { fs.rmSync(MARK, { force: true }); fs.rmSync(OLD, { recursive: true, force: true }); }, pending: () => fs.existsSync(MARK), rollback };
try {
  if (fs.existsSync(path.join(NEW, 'hazir.json'))) { install(); update.state = 'kuruldu'; }
  if (fs.existsSync(MARK)) { const m = JSON.parse(fs.readFileSync(MARK, 'utf8')); if (m.deneme >= 2) { if (rollback()) update.state = 'geri'; } else fs.writeFileSync(MARK, JSON.stringify({ ...m, deneme: m.deneme + 1 })); }
} catch (e) { update.state = `hata: ${e.message}`; }
global.GAMM_GUNCELLEME = update;
try { require('./main.js'); } catch (e) { if (!update.pending() || !rollback()) throw e; const { app } = require('electron'); app.relaunch(); app.exit(); }
