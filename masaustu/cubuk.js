// Yayın çubuğu: komut yaz, cevabı ve öğretmenin adımını gör.
const $ = (i) => document.getElementById(i), boy = () => requestAnimationFrame(() => window.yayin.yolla('boy', { h: $('k').offsetHeight })), yaz = (...p) => { $('c').replaceChildren(...p); $('c').hidden = !p.length; boy(); }, el = (t, s) => { const n = document.createElement(t); n.textContent = s; return n; };
document.querySelector('form').onsubmit = (e) => { e.preventDefault(); const t = $('g').value.trim(); if (!t) return; $('g').value = ''; yaz(el('span', 'Bakıyorum…')); window.yayin.yolla('komut', { metin: t }); };
$('kp').onclick = () => window.yayin.yolla('kapat'); $('dv').onclick = () => window.yayin.yolla('devam'); $('an').onclick = () => window.yayin.yolla('tekrar');
let ders = false;
window.yayin.al((m) => {
  if (m.ogretmen !== undefined) { $('d').hidden = !m.ogretmen; ders = false; if (!m.ogretmen) yaz(); boy(); }
  if (m.bekle) yaz(el('span', m.bekle)); if (m.ders) { $('d').hidden = false; ders = true; yaz(el('b', `${m.ders.no}. ${m.ders.adim}`), el('span', m.ders.neden)); }
  if (m.cevap) { if (ders) ders = false; else yaz(el('div', m.cevap)); }      // adım zaten yazıldıysa aynısı ikinci kez yazılmaz
});
$('g').focus();
