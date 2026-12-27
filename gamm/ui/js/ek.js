// Sohbete görsel ekleme: düğme, Ctrl+V ya da sürükle bırak. Görsel küçültülür ve yalnızca gönderince gider.
import { el } from './dom.js';
const EN = 3;
/** Uzun kenar 1600 noktaya iner; ince yazılar okunur kalır. */
export async function kucult(dosya, uzun = 1600) { const b = await createImageBitmap(dosya), k = Math.min(1, uzun / Math.max(b.width, b.height)), c = el('canvas', { width: Math.max(1, Math.round(b.width * k)), height: Math.max(1, Math.round(b.height * k)) }), x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = 'high'; x.drawImage(b, 0, 0, c.width, c.height); b.close(); return c.toDataURL('image/jpeg', .88); }
export class Ek {
  liste = []; giden = [];
  constructor({ kutu, dugme, toast, serbest }) {
    this.toast = toast; this.serit = el('div.ekler', { hidden: true, 'aria-label': 'Eklenen görseller' }); kutu.before(this.serit);
    dugme.onclick = () => { const f = el('input', { type: 'file', accept: 'image/*', multiple: true }); f.onchange = () => this.ekle(f.files); f.click(); };
    addEventListener('paste', (e) => { const d = [...(e.clipboardData?.items || [])].filter((i) => i.type.startsWith('image/')).map((i) => i.getAsFile()); if (d.length && serbest()) { e.preventDefault(); this.ekle(d); } });
    const uze = (e) => [...(e.dataTransfer?.types || [])].includes('Files'); addEventListener('dragover', (e) => { if (uze(e)) { e.preventDefault(); kutu.classList.add('birak'); } }); addEventListener('dragleave', () => kutu.classList.remove('birak')); addEventListener('drop', (e) => { if (!uze(e)) return; e.preventDefault(); kutu.classList.remove('birak'); if (serbest()) this.ekle(e.dataTransfer.files); });
  }
  async ekle(dosyalar) { for (const d of [...dosyalar].filter((x) => x?.type.startsWith('image/'))) { if (this.liste.length >= EN) { this.toast(`Bir mesajda en çok ${EN} görsel.`); break; } try { this.liste.push(await kucult(d)); } catch { this.toast('Bu görsel açılamadı.'); } } if (![...dosyalar].some((x) => x?.type.startsWith('image/'))) this.toast('Yalnızca görsel ekleyebilirsin.'); this.ciz(); document.getElementById('input').focus(); }
  ciz() { this.serit.hidden = !this.liste.length; this.serit.replaceChildren(...this.liste.map((s, i) => el('span', {}, el('img', { src: s, alt: `Görsel ${i + 1}` }), el('button', { type: 'button', 'aria-label': 'Görseli çıkar', onclick: () => { this.liste.splice(i, 1); this.ciz(); } }, '×')))); }
  al() { this.giden = this.liste; return this.liste.map((s) => s.split(',')[1]); }
  yolda() { this.liste = []; this.ciz(); }
  geri() { this.giden = []; }
  /** Gönderilen mesajın altına küçük resimleri koyar. */
  goster(mesaj) { if (!this.giden.length) return; mesaj.append(el('div.mesaj-gorsel', {}, this.giden.map((s) => el('img', { src: s, alt: 'Eklediğin görsel' })))); this.giden = []; }
}
