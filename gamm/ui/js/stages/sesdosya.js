// Yazıdan ses dosyası.
import { btn, el, seg } from '../dom.js';
const V = { derin: 'Derin', tok: 'Tok', sakin: 'Sakin', net: 'Net', canli: 'Canlı' };
let metin = '';
export default async function (root, ctx) {
  document.body.classList.add('wide'); let ses = V[ctx.prefs.voice] ? ctx.prefs.voice : 'sakin', hiz = 1, alive = true; const d = await ctx.call('setup.view'), run = (p) => p.catch((e) => alive && ctx.toast(e.message));
  const ta = el('textarea.field', { rows: 9, placeholder: 'Okunacak metni buraya yaz ya da yapıştır.', 'aria-label': 'Okunacak metin', value: metin, maxLength: 20000, oninput: () => { metin = ta.value; say(); } }), st = el('small', { role: 'status' }), out = el('div'), ayar = el('div');
  const say = () => { const n = ta.value.trim().length, s = Math.round(n / 15 / hiz); st.textContent = n ? `${n.toLocaleString('tr-TR')} harf, yaklaşık ${s < 60 ? `${s} saniye` : `${Math.floor(s / 60)} dk ${s % 60} sn`}` : ''; };
  const ciz = () => ayar.replaceChildren(...(d.natural ? [el('h3', {}, 'Ses'), seg(Object.entries(V), ses, (v) => { ses = v; ciz(); })] : []), el('h3', {}, 'Hız'), seg([[.85, 'Yavaş'], [1, 'Normal'], [1.2, 'Hızlı']], hiz, (h) => { hiz = h; ciz(); say(); }));
  const yap = btn('Ses dosyası yap', () => run((async () => {
    if (!ta.value.trim()) return ta.focus(); yap.disabled = true; out.replaceChildren(el('p', {}, 'Hazırlıyorum…'), el('div.meter', {}, el('i', { style: 'width:0%' })));
    try { const r = await ctx.call('voicefile.make', { text: ta.value, voice: ses, speed: hiz }); if (!alive) return; const sn = Math.round(r.sn); out.replaceChildren(el('div.item', {}, el('div', {}, r.ad, el('small.good', {}, `${sn < 60 ? `${sn} saniye` : `${Math.floor(sn / 60)} dk ${sn % 60} sn`}, İndirilenler klasöründe`)), btn('Klasörde göster', () => run(ctx.call('voicefile.show', { yol: r.yol })), '.sm'))); }
    catch (e) { out.replaceChildren(); throw e; } finally { yap.disabled = false; }
  })()), '.main');
  root.append(el('div.sheet', {}, el('div.in', {}, el('h2', {}, 'Ses dosyası'), el('p', {}, 'Yazdığını GAMM’ın sesiyle ses dosyası yapar. Metin bilgisayarından çıkmaz.'), ta, st, ayar, el('div.row', { style: 'margin:16px 0' }, yap, btn('Başını dinle', () => run(ctx.tts.core.load(ta.value.trim().slice(0, 160) || 'Merhaba efendim.', hiz, ses).then((b) => { ctx.tts.stop(); ctx.tts.core.play(b, 0, () => {}); })))), out)));
  ciz(); say(); const off = ctx.on('voicefile.progress', (p) => { const i = out.querySelector('.meter i'); if (i) i.style.width = `${Math.round(100 * p.i / p.n)}%`; }); return () => { alive = false; off?.(); };
}
