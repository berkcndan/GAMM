// İşaret katmanı: dokunulan nokta ve öğretmenin gösterdiği yer. Konumlar ekranın oranıdır (0-1).
const $ = (i) => document.getElementById(i), W = () => innerWidth, H = () => innerHeight, div = (c) => { const n = document.createElement('div'); n.className = c; document.body.append(n); setTimeout(() => n.remove(), 2100); return n; };
window.yayin.al((m) => {
  if (m.tur === 'dokun') { const n = div('nokta'), x = m.x * W(), y = m.y * H(); n.style.left = `${x}px`; n.style.top = `${y}px`; const a = div('ad'); a.textContent = m.metin || ''; a.style.left = `${Math.max(8, Math.min(W() - 350, x + 34))}px`; a.style.top = `${Math.max(8, Math.min(H() - 40, y - 16))}px`; $('yer').style.display = 'none'; }
  if (m.ders) { const q = m.ders.nerede, n = $('yer'); n.style.display = q ? 'block' : 'none'; if (q) { const p = 6; Object.assign(n.style, { left: `${q.x * W() - p}px`, top: `${q.y * H() - p}px`, width: `${Math.max(26, q.w * W()) + p * 2}px`, height: `${Math.max(20, q.h * H()) + p * 2}px` }); $('no').textContent = m.ders.no; $('no').style.top = q.y * H() < 44 ? 'calc(100% + 8px)' : '-34px'; } }
  if (m.bekle || m.ogretmen === false) $('yer').style.display = 'none';
});
