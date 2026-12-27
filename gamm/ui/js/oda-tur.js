// Odayı tarama: kamerayla kendi etrafında bir tur dön, dönüş açısı görüntünün kayışından ölçülür, her 40 derecede bir kare alınır. Hesap kısmı tarayıcısız test edilir.
import { btn, el } from './dom.js';
export const ACI = 65, ADIM = 40, IW = 160, IH = 90;
/** Karenin sütun imzası: ışık değişiminden etkilenmesin diye sütun ortalamalarının türevi. */
export function imza(rgb, w = IW, h = IH) { const s = new Float32Array(w), y0 = h * .15 | 0, y1 = h * .85 | 0; for (let x = 0; x < w; x++) { let t = 0; for (let y = y0; y < y1; y++) { const i = (y * w + x) * 4; t += rgb[i] + rgb[i + 1] + rgb[i + 2]; } s[x] = t / (y1 - y0) / 3; } const d = new Float32Array(w); for (let x = 1; x < w - 1; x++) d[x] = s[x + 1] - s[x - 1]; return d; }
/** İki imza arasındaki kayma: sütun sayısı, artı = kamera sağa döndü. Emin değilse null. */
export function kayma(a, b, en = 48) {
  const w = a.length, e = []; let guc = 0; for (const v of a) guc += Math.abs(v); if (guc / w < .6) return null;      // düz duvar: ölçülecek bir şey yok
  for (let k = -en; k <= en; k++) { let t = 0, n = 0; for (let x = Math.max(2, -k + 2); x < Math.min(w - 2, w - k - 2); x++) { t += Math.abs(a[x + k] - b[x]); n++; } e.push(t / n); }
  const lo = Math.min(...e), i = e.indexOf(lo), ort = e.reduce((p, q) => p + q, 0) / e.length; if (lo > ort * .8 || i === 0 || i === e.length - 1) return null;
  const [p, q, r] = [e[i - 1], e[i], e[i + 1]], ince = p - 2 * q + r ? .5 * (p - r) / (p - 2 * q + r) : 0; return i - en + Math.max(-.5, Math.min(.5, ince));
}
/** Dönüşü biriktirir: açı (derece, sağa artı). Ölçülemeyen kısa anlarda son hız sürer. */
export class Donus {
  aci = 0; hiz = 0; son = null; kor = 0;
  al(rgb) { const s = imza(rgb); if (this.son) { const k = kayma(this.son, s); if (k === null) { if (++this.kor < 8) this.aci += this.hiz; } else { this.kor = 0; if (Math.abs(k) < .35) { this.hiz = 0; return this.aci; } this.hiz = k / IW * ACI; this.aci += this.hiz; } } this.son = s; return this.aci; }
}
/** Kareleri üçerli yan yana dizer: tek istekte bütün oda. */
function sayfalar(kareler) { const out = []; for (let i = 0; i < kareler.length; i += 3) { const g = kareler.slice(i, i + 3), W = 620, H = Math.round(W * g[0].c.height / g[0].c.width), c = el('canvas', { width: W * g.length, height: H + 34 }), x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.fillStyle = '#000'; x.font = '700 24px sans-serif'; g.forEach((k, j) => { x.fillText(`KARE ${i + j + 1}`, W * j + 10, 25); x.drawImage(k.c, W * j, 34, W, H); }); out.push(c.toDataURL('image/jpeg', .82).split(',')[1]); } return out; }

/** -> {images, yaws} ya da null (vazgeçildi) */
export async function odaTuru(root, ctx) {
  if (!await ctx.openCamera()) return null;
  return new Promise((bitti) => {
    const v = document.getElementById('cam'), oran = v.videoHeight / v.videoWidth, k = el('canvas', { width: IW, height: IH }), kx = k.getContext('2d', { willReadFrequently: true }), cv = el('canvas.tara-gor', { width: 640, height: Math.round(640 * oran) }), x = cv.getContext('2d'), say = el('p', { role: 'status' }), row = el('div.row'), box = el('div.tara', { role: 'dialog', 'aria-label': 'Odayı tara' }, el('h3', {}, 'Odayı tara'), cv, say, row);
    let on = true, d = null, kareler = [], sonraki = 0, dedi = ''; root.append(box); ctx.hands.stop(); const soyle = (t) => { say.textContent = t; if (t !== dedi) { dedi = t; ctx.tts.stop(); ctx.tts.say(t); } };
    const end = (r) => { if (!on) return; on = false; clearInterval(tm); ctx.tts.stop(); box.remove(); bitti(r); }, bit = () => { if (kareler.length < 3) return ctx.toast('En az üç yönden kare gerekiyor, biraz daha dön.'); end({ images: sayfalar(kareler), yaws: kareler.map((q) => Math.round(q.a)) }); };
    const cek = () => { const c = el('canvas', { width: 620, height: Math.round(620 * oran) }); c.getContext('2d').drawImage(v, 0, 0, c.width, c.height); kareler.push({ c, a: d.aci }); };
    const basla = () => { d = new Donus(); kareler = []; sonraki = 0; soyle('Şimdi olduğun yerde yavaşça sağa dön. Bir tam tur atacağız.'); row.replaceChildren(btn('Bu kadar yeter', bit, '.sm.main'), btn('Baştan', basla, '.sm'), btn('Vazgeç', () => end(null), '.sm')); };
    const tm = setInterval(() => {
      if (!on) return; if (ctx.camera.state !== 'live') return end(null); x.drawImage(v, 0, 0, cv.width, cv.height); if (!d) return; kx.drawImage(v, 0, 0, IW, IH); const a = Math.abs(d.al(kx.getImageData(0, 0, IW, IH).data));
      if (a >= sonraki) { cek(); sonraki += ADIM; if (kareler.length > 1) soyle(a >= 170 && a < 215 ? 'Yarısı bitti, aynı yöne devam et.' : a > 290 ? 'Az kaldı.' : 'Güzel, dönmeye devam et.'); }
      const cx = cv.width - 58, cy = 58, q = Math.min(1, a / 360); x.lineWidth = 11; x.strokeStyle = '#ffffff40'; x.beginPath(); x.arc(cx, cy, 38, 0, 7); x.stroke(); x.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--accent') || '#ff9d5c'; x.beginPath(); x.arc(cx, cy, 38, -Math.PI / 2, -Math.PI / 2 + q * 2 * Math.PI); x.stroke(); x.fillStyle = '#fff'; x.font = '600 20px sans-serif'; x.textAlign = 'center'; x.fillText(`${Math.round(Math.min(360, a))}°`, cx, cy + 7);
      if (d.kor > 25) say.textContent = 'Dönüşü göremiyorum: biraz yavaşla ya da düz duvar yerine eşyalara bak.'; if (a >= 345) bit();
    }, 66);
    soyle('Odanın ortasında dur, kamerayı göğüs hizasında tut ve etrafını çevirmeye hazırlan.'); row.replaceChildren(btn('Hazırım, başla', basla, '.sm.main'), btn('Vazgeç', () => end(null), '.sm'));
  });
}
