// Ekran görüntüsü: yapıştırma ve sürükleyerek parça seçme. Seçilmeyen kısım hiçbir yere gitmez.
import { btn, el } from './dom.js';
/** Ctrl+V ile yapıştırılan görüntüyü yakalar. -> dinlemeyi bırakan fonksiyon */
export function ssYapistir(fn) {
  const f = (e) => { const i = [...(e.clipboardData?.items || [])].find((x) => x.type.startsWith('image/')); if (!i) return; e.preventDefault(); const r = new FileReader(); r.onload = () => fn(r.result); r.readAsDataURL(i.getAsFile()); }; addEventListener('paste', f); return () => removeEventListener('paste', f);
}
/** Seçimi görüntü noktasına çevirir; çok küçükse null. */
export function alan(r, w, h) { if (!r) return null; const [x, y, g, b] = [r[0] * w, r[1] * h, r[2] * w, r[3] * h].map(Math.round); return g > 24 && b > 16 ? [x, y, Math.min(g, w - x), Math.min(b, h - y)] : null; }
export function kes(kutu, src, { baslik, geri, sec }) {
  const img = el('img', { alt: 'Ekran görüntüsü', draggable: false }), isaret = el('div.kes-isaret'), sar = el('div.kes', {}, img, isaret); let a = null, r = null; img.src = src;
  const at = (e) => { const b = img.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - b.left) / b.width)), Math.max(0, Math.min(1, (e.clientY - b.top) / b.height))]; };
  const ver = (p) => { const [x, y, w, h] = p, k = Math.min(1.6, 1600 / Math.max(w, h)), c = el('canvas', { width: Math.round(w * k), height: Math.round(h * k) }), g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.imageSmoothingQuality = 'high'; g.drawImage(img, x, y, w, h, 0, 0, c.width, c.height); sec(c.toDataURL('image/jpeg', .9).split(',')[1]); };
  sar.onpointerdown = (e) => { a = at(e); r = null; sar.setPointerCapture(e.pointerId); };
  sar.onpointermove = (e) => { if (!a) return; const b = at(e); r = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])]; Object.assign(isaret.style, { display: 'block', left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${r[2] * 100}%`, height: `${r[3] * 100}%` }); };
  sar.onpointerup = () => { a = null; const p = alan(r, img.naturalWidth, img.naturalHeight); if (p) ver(p); else isaret.style.display = 'none'; };
  kutu.replaceChildren(el('div.kalem-ust', {}, el('h2', {}, baslik), btn('Tamamını kullan', () => ver([0, 0, img.naturalWidth, img.naturalHeight]), '.sm'), btn('Vazgeç', geri, '.sm')), el('p', {}, 'Sorunun çevresini sürükleyerek seç. Yalnızca seçtiğin parça modele gider.'), sar);
}
