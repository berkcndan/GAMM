// Arkadaşına ders erişimi: anahtar ver, bağlantıyı gönder, kapat, sil. Arkadaşının ne çalıştığı gösterilmez.
import { btn, el, toast } from './dom.js';
import { call } from './net.js';
const kopya = (t, ne) => navigator.clipboard.writeText(t).then(() => toast(`${ne} kopyalandı. Yalnızca arkadaşına gönder.`), () => toast('Kopyalanamadı.'));
export async function arkadas(show) {
  const l = await call('guest.view'), act = (p) => p.then(() => show('gamm'), (e) => toast(e.message)), ad = el('input.field', { placeholder: 'Arkadaşının adı', 'aria-label': 'Arkadaşının adı', maxLength: 40 });
  return [el('h3', {}, 'Arkadaşına ders erişimi'), el('p', {}, 'Arkadaşın telefonundan yalnızca ders kısmını kullanır. Çalıştıkları kendisine özeldir, sana gelmez. Bilgisayarın ve GAMM açık olmalı.'),
    ...l.map((g) => el('div.item', { style: 'flex-wrap:wrap' }, el('div', { style: 'flex:1 0 100%' }, g.ad, el('small', { className: g.on && g.hazir ? 'good' : '' }, !g.on ? 'Kapalı' : !g.izin ? 'Gizlilik izni kapalı' : g.hazir ? 'Hazır' : 'Bağlanılıyor…')), g.on ? btn('Bağlantıyı kopyala', () => kopya(g.link, 'Bağlantı'), '.sm.main') : '', g.on ? btn('Anahtarı kopyala', () => kopya(g.kod, 'Anahtar'), '.sm') : '', btn(g.on ? 'Kapat' : 'Aç', () => act(call('guest.set', { id: g.id, on: !g.on })), '.sm'), btn('Sil', () => { if (confirm(`${g.ad} için anahtar ve ders kaydı silinsin mi?`)) act(call('guest.drop', { id: g.id })); }, '.sm'))),
    el('form.row', { style: 'margin-top:8px', onsubmit: (e) => { e.preventDefault(); act(call('guest.add', { ad: ad.value })); } }, ad, el('button.btn.sm', {}, 'Anahtar oluştur'))];
}
