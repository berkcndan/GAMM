// Elin üstündeki analiz göstergesi: köşe çizgileri ve yanında küçük bilgi kutusu. Elin kendisi kapanmaz. Hesaplar tarayıcısız test edilir.
import { TR } from './iz.js';
import { kis, yay, yum } from './kask-cizgi.js';
const D = (a, b, k) => Math.hypot((a.x - b.x) * k, a.y - b.y), AVUC = .095, F = .785;      // bilekten orta parmak köküne ortalama 9,5 cm; 65 derecelik kamerada odak = genişliğin 0,785'i
const JEST = { acik: 'Açık el', yumruk: 'Yumruk', isaret: 'İşaret ediyor', zafer: 'Zafer', basparmak: 'Onay' };
/** Kaç parmak açık? */
export function parmak(lm, k = 16 / 9) { const w = lm[0], n = [[8, 6], [12, 10], [16, 14], [20, 18]].filter(([u, o]) => D(lm[u], w, k) > D(lm[o], w, k) * 1.12).length, s = Math.max(.02, D(lm[0], lm[9], k)); return n + (D(lm[4], lm[17], k) > s * 1.15 && D(lm[4], lm[5], k) > s * .45 ? 1 : 0); }
/** Kameraya yaklaşık uzaklık (cm). El yan dönünce avuç kısalır; bu yüzden en ve boydan büyük olanı alınır. */
export function uzaklik(lm, k = 16 / 9) { const boy = D(lm[0], lm[9], k), en = D(lm[5], lm[17], k) * 1.45, q = Math.max(boy, en, .02); return Math.round(kis(F * k * AVUC / q * 100, 10, 300)); }
/** Tanınan nesnelerden elde duran: elin çerçevesiyle en çok örtüşen, insan olmayan. */
export function elde(found, [x0, y0, x1, y1]) {
  let best = null; const a = (x1 - x0) * (y1 - y0) || 1;
  for (const f of found) { if (f.ad === 'person' || !TR[f.ad] || f.p < .42) continue; const w = Math.min(x1, f.x + f.w) - Math.max(x0, f.x), h = Math.min(y1, f.y + f.h) - Math.max(y0, f.y); if (w <= 0 || h <= 0 || f.w * f.h > a * 9) continue; const s = w * h / Math.min(a, f.w * f.h) * f.p; if (s > .16 && s > (best?.s || 0)) best = { ad: TR[f.ad], p: f.p, s }; }
  return best;
}
export const kutusu = (lm, pay = .22) => { const x = lm.map((p) => p.x), y = lm.map((p) => p.y), a = Math.min(...x), b = Math.max(...x), c = Math.min(...y), d = Math.max(...y), p = (b - a) * pay, q = (d - c) * pay; return [a - p, c - q, b + p, d + q]; };

export class ElAnaliz {
  constructor(video) { this.v = video; this.son = 0; this.bul = []; this.st = new Map(); this.kur(); }
  /** Nesne tanıma kuruluysa elindekini de adlandırır; kurulu değilse yalnızca el ölçülür. */
  async kur() { if (!await fetch('varlik/nesne/nesne.tflite', { method: 'HEAD' }).then((r) => r.ok, () => false) || this.bitti) return; this.w = new Worker('js/goz-worker.js', { type: 'module' }); this.bekle = true; this.w.onmessage = ({ data: d }) => { this.bekle = false; if (d.error) { this.w.terminate(); this.w = null; } else if (d.found) this.bul = d.found; }; this.w.onerror = () => { this.w = null; }; this.w.postMessage({ init: true }); }
  kapat() { this.bitti = true; this.w?.terminate(); this.w = null; }
  /** Saniyede iki kez bakar: el takibini yavaşlatmaz. */
  bak(t) { if (!this.w || this.bekle || t - this.son < .5 || this.v.readyState < 2) return; this.son = t; this.bekle = true; createImageBitmap(this.v, { resizeWidth: 480, resizeHeight: Math.round(480 * this.v.videoHeight / this.v.videoWidth) }).then((frame) => { if (this.w) this.w.postMessage({ frame, t: performance.now() }, [frame]); else frame.close(); }, () => { this.bekle = false; }); }
  /** eller: [{side, lm, jest}], yer: (x, y) -> ekran noktası */
  ciz(x, eller, yer, t, dt, renk, W, H) {
    if (eller.length) this.bak(t); for (const k of this.st.keys()) if (!eller.some((h) => h.side === k)) this.st.delete(k); const dolu = [];
    for (const h of eller) {
      const o = this.st.get(h.side) || { k: 0, bas: t }, b = kutusu(h.lm), [p, q] = [yer(b[0], b[1]), yer(b[2], b[3])], hedef = { x0: Math.min(p[0], q[0]), y0: Math.min(p[1], q[1]), x1: Math.max(p[0], q[0]), y1: Math.max(p[1], q[1]) };
      for (const [a, v] of Object.entries(hedef)) { o[a] ??= v; yay(o, a, v, dt, .16); } const u = uzaklik(h.lm, h.k); o.cm = o.cm ? o.cm + (u - o.cm) * .12 : u; this.st.set(h.side, o);
      const ac = yum((t - o.bas) / .45), n = elde(this.bul, b); if (n) { o.ne = n; o.nt = t; } else if (t - (o.nt || 0) > 1.6) o.ne = null;
      const w = o.x1 - o.x0, g = o.y1 - o.y0, L = Math.min(w, g) * .2 * ac; x.save(); x.lineCap = 'round'; x.globalAlpha = ac;
      const yol = () => { x.beginPath(); for (const [cx, cy, sx, sy] of [[o.x0, o.y0, 1, 1], [o.x1, o.y0, -1, 1], [o.x0, o.y1, 1, -1], [o.x1, o.y1, -1, -1]]) { x.moveTo(cx + sx * L, cy); x.lineTo(cx, cy); x.lineTo(cx, cy + sy * L); } x.stroke(); };
      x.strokeStyle = '#000a'; x.lineWidth = 4.5; yol(); x.strokeStyle = renk; x.lineWidth = 2; yol();
      const tara = (t - o.bas) / .9; if (tara < 1) { const y = o.y0 + g * tara, z = x.createLinearGradient(0, y - 40, 0, y); z.addColorStop(0, '#fff0'); z.addColorStop(1, `${renk}55`); x.fillStyle = z; x.fillRect(o.x0, y - 40, w, 40); }      // el görününce bir kez tarar
      const satir = [[h.side === 'Left' ? 'Sol el' : h.side === 'Right' ? 'Sağ el' : 'El', `${parmak(h.lm, h.k)} parmak`], ['Durum', h.held ? 'Tutuyor' : JEST[h.jest] || (o.ne ? 'Tutuyor' : 'Serbest')], ['Uzaklık', `≈ ${Math.round(o.cm / 5) * 5} cm`], ...(o.ne ? [['Elinde', `${o.ne.ad} %${Math.round(o.ne.p * 100)}`]] : [])];
      const KW = 178, KH = 16 + satir.length * 21, sag = o.x1 + 26 + KW < W; let kx = sag ? o.x1 + 26 : o.x0 - 26 - KW, ky = kis(o.y0, 64, H - KH - 100); if (kx < 8) { kx = kis(o.x0 + w / 2 - KW / 2, 8, W - KW - 8); ky = kis(o.y1 + 14, 64, H - KH - 8); } for (const d of dolu) if (Math.abs(d[0] - kx) < KW && Math.abs(d[1] - ky) < KH + 8) ky = d[1] + KH + 10; dolu.push([kx, ky]);
      const bx = sag ? o.x1 : o.x0, by = kis(ky + 18, o.y0, o.y1); x.strokeStyle = `${renk}aa`; x.lineWidth = 1.5; x.beginPath(); x.moveTo(bx, by); x.lineTo(sag ? kx : kx + KW, ky + 18); x.stroke();
      x.beginPath(); x.roundRect(kx, ky, KW, KH, 4); x.fillStyle = '#0b0e14dc'; x.fill(); x.strokeStyle = '#ffffff22'; x.lineWidth = 1; x.stroke(); x.fillStyle = renk; x.fillRect(sag ? kx : kx + KW - 2.5, ky + 6, 2.5, KH - 12);
      satir.forEach(([a, s], i) => { const y = ky + 22 + i * 21, v = kis((t - o.bas - .15 - i * .08) / .25, 0, 1); x.globalAlpha = ac * v; x.font = '500 13px "Segoe UI", system-ui, sans-serif'; x.textAlign = 'left'; x.fillStyle = '#9aa3b2'; x.fillText(a, kx + 12, y); x.font = '600 13px "Segoe UI", system-ui, sans-serif'; x.textAlign = 'right'; x.fillStyle = a === 'Elinde' ? renk : '#f2efe9'; x.fillText(s, kx + KW - 12, y); }); x.restore();
    }
  }
}
