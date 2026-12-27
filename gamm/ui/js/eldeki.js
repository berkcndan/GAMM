// "Elimde ne var": kameradan tek kare alınır, sonuç küçük bir kartta gösterilir. Kare saklanmaz.
import { btn, el } from './dom.js';

/** Elin çevresini keser (el görünmüyorsa ortayı): yüz ve oda mümkün olduğunca dışarıda kalır. */
export function crop(w, h, c) {
  const s = Math.round(Math.min(w, h * 1.15, w * (c ? .55 : .8))), t = Math.min(s, h), x = c ? (1 - c.x) * w : w / 2, y = c ? c.y * h - t * .12 : h / 2;
  return [Math.max(0, Math.min(w - s, x - s / 2)), Math.max(0, Math.min(h - t, y - t / 2)), s, t].map(Math.round);
}
export function eldeki(ctx) {
  let card = null, busy = false; const close = () => { card?.remove(); card = null; };
  const show = (...k) => { close(); card = el('div.eldeki', { role: 'dialog', 'aria-label': 'Elindeki' }, el('button.kose-x', { type: 'button', 'aria-label': 'Kapat', onclick: close }, '×'), ...k); document.body.append(card); };
  async function look() {
    if (busy) return; busy = true;
    try {
      const was = ctx.camera.state === 'live'; if (!await ctx.openCamera()) return;
      show(el('p', {}, 'Elindekini göster…')); await new Promise((ok) => setTimeout(ok, was ? 700 : 2200)); if (ctx.camera.state !== 'live') return close();
      const v = document.getElementById('cam'), [x, y, w, h] = crop(v.videoWidth, v.videoHeight, ctx.hands.on ? ctx.hands.hands[0]?.c : null), k = Math.min(1, 900 / w), c = el('canvas', { width: Math.round(w * k), height: Math.round(h * k) });
      c.getContext('2d').drawImage(v, x, y, w, h, 0, 0, c.width, c.height); show(el('p', {}, 'Bakıyorum…'));
      const r = await ctx.call('held.look', { image: c.toDataURL('image/jpeg', .85).split(',')[1] }); if (!card) return;
      if (!r.name) { show(el('h3', {}, 'Seçemedim'), el('p', {}, 'Biraz yaklaştır, ışığa tut ve tekrar dene.'), btn('Tekrar bak', look, '.sm')); return; }
      const tl = (n) => n.toLocaleString('tr-TR'), fiyat = r.price ? (r.price[0] === r.price[1] ? `${tl(r.price[0])} TL` : `${tl(r.price[0])} – ${tl(r.price[1])} TL`) : '';
      show(el('h3', {}, r.name), r.sure === 'yuksek' ? '' : el('p.faded', {}, r.sure === 'orta' ? 'Büyük ihtimalle bu.' : 'Emin değilim.'), el('ul', {}, r.features.map((f) => el('li', {}, f))), fiyat ? el('p', {}, el('b', {}, fiyat), el('small', {}, ' Tahmini fiyat; güncel olmayabilir.')) : el('p.faded', {}, 'Fiyat tahmin edemedim.'),
        el('div.row', {}, btn('Güncel fiyatlara bak', () => ctx.call('held.prices', { q: r.search }).catch((e) => ctx.toast(e.message)), '.sm.main'), btn('3B modelini çıkar', () => { close(); ctx.stage.open('sekil', { scan: true }); }, '.sm'), btn('Tekrar bak', look, '.sm')));
      if (ctx.tts.able) ctx.tts.say(`${r.sure === 'dusuk' ? 'Emin değilim ama ' : ''}${r.name}.${r.price ? ` Tahminen ${tl(r.price[0])} ile ${tl(r.price[1])} lira arası.` : ''}`);
    } catch (e) { close(); ctx.toast(e.message); } finally { busy = false; }
  }
  return { look, close };
}
