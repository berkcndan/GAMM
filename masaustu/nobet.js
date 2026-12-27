'use strict';
const os = require('os');
// Nöbetçi: çekirdek donarsa yeniden başlatır, pencere çekirdekten koparsa sayfayı tazeler, takıldığı yeri ekranda gösterir.
const ARA = 3000, DONUK = 5, KOPUK = 4;
/** Donma dökümünden (faulthandler ya da doktor.py) kısa bir özet: hangi dosya, hangi satır. Kullanıcı verisi içermez. */
function ozet(satirlar) {
  const out = []; let bas = false;
  for (const l of satirlar) {
    const d = /cevap vermiyor: (.+)$/.exec(l); if (d) { out.push(d[1].slice(0, 160)); continue; } if (/most recent call first/.test(l)) { bas = 3; continue; }
    const m = /File "(?:[^"]*[\\/])?([^"\\/]+)", line (\d+) in (\S+)/.exec(l); if (m && bas) { bas--; out.push(`${m[1]}:${m[2]} ${m[3]}`); }
  }
  return [...new Set(out)].slice(0, 9).join(' < ');
}
/** o: {url, pencere(), cekirdek(), hazir(), yeniden(), log(), dokum(), uyandi(f)} */
function nobet(o) {
  let kac = 0, kopuk = 0, tazele = 0, mesgul = false, son = [], neden = '';
  o.uyandi(() => { kac = kopuk = -5; });
  const sayfa = (js) => Promise.race([o.pencere()?.webContents.executeJavaScript(js) ?? '', new Promise((r) => setTimeout(r, 2500, '?'))]).catch(() => '?');
  const goster = (metin) => sayfa(`dispatchEvent(new CustomEvent('gamm-takildi', { detail: ${JSON.stringify(`${metin}; boş bellek ${Math.round(os.freemem() / 1e6)} MB`)} }))`);
  const yeniden = (why) => { son = son.filter((t) => Date.now() - t < 600000); if (son.length >= 3 && Date.now() - son.at(-1) < 60000) return; son.push(Date.now()); kac = kopuk = -8; tazele = 0; o.log(why); o.yeniden(); };
  const tur = async () => {
    if (!o.hazir()) return; let saglam = false; try { saglam = (await fetch(o.url() + '/health', { signal: AbortSignal.timeout(ARA) })).ok; } catch (e) { neden = e.name === 'TimeoutError' ? 'cevap gelmiyor' : e.cause?.code || e.message; }
    if (!saglam) { kac++; kopuk = 0; if (kac === 3) goster(ozet(o.dokum()) || neden); if (kac >= DONUK) { goster(ozet(o.dokum()) || neden); yeniden(`çekirdek cevap vermiyor (${neden}, boş bellek ${Math.round(os.freemem() / 1e6)} MB), yeniden başlatılıyor`); } return; }
    if (kac > 0) kac = 0; else if (kac < 0) kac++;
    const hat = await sayfa("document.body?.dataset.hat || ''"); if (hat === 'var') { kopuk = Math.min(kopuk, 0); tazele = 0; if (kopuk < 0) kopuk++; return; }
    if (hat !== 'yok' || ++kopuk < KOPUK) return;      // çekirdek sağlam ama pencere ona bağlanamıyor
    kopuk = 0; if (tazele++ < 2) { o.log('pencere çekirdeğe bağlanamıyor, sayfa tazeleniyor'); o.pencere()?.loadURL(o.url()).catch(() => {}); } else yeniden('pencere çekirdeğe bağlanamıyor, çekirdek yeniden başlatılıyor');
  };
  return setInterval(() => { if (mesgul) return; mesgul = true; tur().finally(() => { mesgul = false; }); }, ARA);
}
module.exports = { nobet, ozet };
