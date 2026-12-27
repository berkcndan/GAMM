// "Kamerayla tara" ekranı: boş görüntü -> nesneyi koy -> halkayla aynı hızda bir tam tur çevir -> model. Kareler bellekte kalır, saklanmaz.
import { btn, el } from './dom.js';
import { W, rebuild, silhouette } from './tarama.js';

export async function tara(root, ctx, { sure = 24, kare = 48 } = {}) {
  if (!await ctx.openCamera()) return null;
  return new Promise((bitti) => {
    const v = document.getElementById('cam'), H = Math.round(W * v.videoHeight / v.videoWidth), small = el('canvas', { width: W, height: H }), sx = small.getContext('2d', { willReadFrequently: true }), cv = el('canvas.tara-gor', { width: W * 2, height: H * 2 }), x = cv.getContext('2d'), say = el('p', { role: 'status' }), row = el('div.row'), box = el('div.tara', { role: 'dialog', 'aria-label': 'Kamerayla tara' }, el('h3', {}, 'Kamerayla tara'), cv, say, row);
    let bg = null, on = true, frames = null, t0 = 0, last = 0, seen = null; root.append(box); ctx.hands.stop();
    const end = (r) => { if (!on) return; on = false; clearInterval(timer); box.remove(); bitti(r); };
    const grab = () => { sx.drawImage(v, 0, 0, W, H); return sx.getImageData(0, 0, W, H).data; };
    const step = (t, ...b) => { say.textContent = t; ctx.tts.stop(); ctx.tts.say(t); row.replaceChildren(...b, btn('Vazgeç', () => end(null), '.sm')); };
    async function empty() {      // 10 karenin ortalaması: kamera gürültüsü silinir
      step('Kıpırdama, boş görüntüyü alıyorum…'); const sum = new Float32Array(W * H * 4); for (let i = 0; i < 10; i++) { const d = grab(); for (let k = 0; k < d.length; k++) sum[k] += d[k]; await new Promise((r) => setTimeout(r, 70)); } if (!on) return; bg = Uint8ClampedArray.from(sum, (s) => s / 10);
      step('Şimdi nesneyi ortaya koy. Yeşil alan yalnızca nesneyi kaplamalı; elini ve gövdeni kadrajdan çek.', btn('Çevirmeye başla', spin, '.sm.main'), btn('Boş görüntüyü yenile', first, '.sm'));
    }
    const first = () => { bg = null; frames = null; step('Kamerayı sabitle, önünü boşalt. Nesneyi bir tabağın ya da döner tabanın üstünde çevirmek en iyi sonucu verir.', btn('Önü boş, devam', empty, '.sm.main')); };
    function spin() { if (!seen?.box) return ctx.toast('Nesneyi göremiyorum. Daha belirgin bir yere koy.'); frames = []; t0 = performance.now() + 1500; step('Halkayla aynı hızda, bir tam tur çevir. Nesne yerinden kaymasın.'); }
    async function build() {
      const f = frames; frames = null; step('Modeli kuruyorum…'); await new Promise((r) => setTimeout(r, 60)); if (!on) return;
      try { end(rebuild(f, W, H));  } catch (e) { step(e.message, btn('Yeniden dene', first, '.sm.main')); }
    }
    const timer = setInterval(() => {
      if (!on) return; if (ctx.camera.state !== 'live') return end(null); const d = grab(), now = performance.now(); seen = bg && silhouette(d, bg, W, H); x.drawImage(small, 0, 0, cv.width, cv.height);
      if (seen?.box) { const m = sx.createImageData(W, H); for (let i = 0; i < W * H; i++) if (seen.mask[i]) m.data.set([80, 220, 130, 95], i * 4); sx.putImageData(m, 0, 0); x.drawImage(small, 0, 0, cv.width, cv.height); }
      if (!frames) return; const k = Math.max(0, (now - t0) / 1000 / sure), cx = cv.width - 62, cy = 62; x.lineWidth = 12; x.strokeStyle = '#ffffff40'; x.beginPath(); x.arc(cx, cy, 40, 0, 7); x.stroke(); x.strokeStyle = '#ff9d5c'; x.beginPath(); x.arc(cx, cy, 40, -Math.PI / 2, -Math.PI / 2 + Math.min(1, k) * 2 * Math.PI); x.stroke(); x.fillStyle = '#fff'; x.font = '600 24px "Segoe UI", sans-serif'; x.textAlign = 'center'; x.fillText(now < t0 ? Math.ceil((t0 - now) / 1000) : `%${Math.round(Math.min(1, k) * 100)}`, cx, cy + 8);
      if (now >= t0 && frames.length < kare && k >= frames.length / kare) { frames.push({ rgb: d, ...seen }); last = now; } if (frames.length >= kare) build();
    }, 50);
    first();
  });
}
const b64 = (a) => { const u = new Uint8Array(a.buffer, a.byteOffset, a.byteLength); let s = ''; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); }, raw = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer;
export const pack = (m) => ({ pos: b64(Int16Array.from(m.pos, (v) => Math.round(v * 4000))), col: b64(m.col), idx: b64(Uint32Array.from(m.idx)) });
export const unpack = (d) => ({ pos: Float32Array.from(new Int16Array(raw(d.pos)), (v) => v / 4000), col: new Uint8Array(raw(d.col)), idx: new Uint32Array(raw(d.idx)) });
