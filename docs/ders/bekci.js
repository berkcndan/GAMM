// Sayfa açılamazsa (tarayıcı eski ve yeni dosyaları karıştırdıysa) bütün dosyaları tazeleyip sayfayı bir kez yeniden açar.
(() => {
  const DOSYA = ['./', 'sayfa.css', 'ders.css', 'sayfa.js', 'js/dom.js', 'js/hat.js', 'js/ss.js', 'js/stages/ders.js', 'js/ders/ogretmen.js', 'js/ders/notlar.js', 'js/ders/parca.js']; let bitti = false;
  const tazele = async () => {
    if (bitti || document.body.dataset.hazir) return; bitti = true; const h = document.getElementById('hat'), adres = location.href; let son = 0; try { son = +sessionStorage.tazelendi || 0; } catch { /* gizli sekme */ }
    if (Date.now() - son < 60000) { h.textContent = 'Sayfa açılamadı. İnternetini denetleyip sayfayı yenile.'; return; } h.textContent = 'Sayfa yenileniyor…'; try { sessionStorage.tazelendi = Date.now(); } catch { /* gizli sekme */ }
    await Promise.allSettled([...DOSYA, `sayfa.js${V}`, `sayfa.css${V}`, `ders.css${V}`].map((f) => fetch(f, { cache: 'reload' }))); if (location.href !== adres) history.replaceState(null, '', adres); location.reload();
  }, V = document.currentScript.src.replace(/^[^?]*/, '');
  addEventListener('error', (e) => { if (e.target !== window || /module|import|null|undefined/i.test(e.message || '')) tazele(); }, true); setTimeout(tazele, 12000);
})();
