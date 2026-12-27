// Arkadaşına ders erişimi: anahtar ver, bağlantıyı gönder, kapat, sil. Arkadaşının ne çalıştığı gösterilmez.
import { btn, el, toast } from './dom.js';
import { call } from './net.js';
const kopya = (t, ne) => navigator.clipboard.writeText(t).then(() => toast(`${ne} kopyalandı. Yalnızca arkadaşına gönder.`), () => toast('Kopyalanamadı. Kutudaki yazıyı seçip kopyala.'));
let is = null;      // sürmekte olan anahtar: panel yeniden çizilse de kaybolmaz  {ad, adim: 'sor'|'bekle'|'hata'|'hazir', metin, link, kod}
const sureli = (p) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error('GAMM’ın arka plandaki kısmı cevap vermedi. Birazdan “Yeniden dene”ye bas; olmazsa GAMM’ı kapatıp aç.')), 12000))]);
/** Onay ve anahtar, basılan düğmenin hemen altında çıkar. */
function kutu(ciz) {
  if (!is) return ''; const { ad, adim } = is, vazgec = (t = 'Vazgeç') => btn(t, () => { is = null; ciz(); }, '.sm');
  const ver = async () => { is = { ad, adim: 'bekle' }; ciz(); try { const l = await sureli(call('guest.add', { ad, onay: true })), g = l.at(-1); is = { ad, adim: 'hazir', link: g.link, kod: g.kod }; } catch (e) { is = { ad, adim: 'hata', metin: e.message }; } ciz(); };
  return el('div.anahtar', { role: 'status' }, ...({
    sor: () => [el('b', {}, `${ad} ders kısmını telefonundan kullansın mı?`), el('p', {}, 'Yalnızca ders ekranını kullanır; dosyalarına, mesajlarına, ekranına ve sohbetine erişemez. Soruları ve yüklediği fotoğraflar senin Groq ve Gemini hesabınla cevaplanır, kotandan düşer (günde en çok 150 istek). GAMM açıkken bilgisayarın PeerJS buluşma sunucusuna bağlı kalır; bağlanırken PeerJS, Cloudflare ve Google sunucuları IP adresini görür, içeriği göremez.'), el('div.row', {}, btn('Evet, anahtar ver', ver, '.main'), vazgec('Hayır'))],
    bekle: () => [el('p', {}, `${ad} için anahtar oluşturuluyor…`)],
    hata: () => [el('p.bad', {}, is.metin), el('div.row', {}, btn('Yeniden dene', ver, '.sm.main'), vazgec())],
    hazir: () => [el('b', {}, `${ad} için ders anahtarı hazır`), el('p', {}, 'Bağlantıyı arkadaşına gönder; dokununca ders ekranı açılır.'), el('input.field', { readOnly: true, value: is.link, 'aria-label': 'Arkadaşının bağlantısı', onfocus: (e) => e.target.select() }), el('div.row', { style: 'margin-top:8px' }, btn('Bağlantıyı kopyala', () => kopya(is.link, 'Bağlantı'), '.main'), vazgec('Tamam'))],
  }[adim])());
}
export async function arkadas(show) {
  const l = await call('guest.view'), act = (p) => p.then(() => show('gamm'), (e) => toast(e.message)), ad = el('input.field', { placeholder: 'Arkadaşının adı', 'aria-label': 'Arkadaşının adı', maxLength: 40 }), yer = el('div');
  const ciz = () => { const k = kutu(ciz); yer.replaceChildren(k); if (k) k.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); if (is?.adim === 'hazir' && !l.some((g) => g.link === is.link)) show('gamm').then(() => document.querySelector('.anahtar')?.scrollIntoView({ block: 'nearest' })); }; yer.append(kutu(ciz));
  return [el('h3', {}, 'Arkadaşına ders erişimi'), el('p', {}, 'Arkadaşın telefonundan yalnızca ders kısmını kullanır. Çalıştıkları kendisine özeldir, sana gelmez. Bilgisayarın ve GAMM açık olmalı.'),
    ...l.map((g) => el('div.item', { style: 'flex-wrap:wrap' }, el('div', { style: 'flex:1 0 100%' }, g.ad, el('small', { className: g.on && g.hazir ? 'good' : '' }, !g.on ? 'Kapalı' : !g.izin ? 'Gizlilik izni kapalı' : g.hazir ? 'Hazır' : 'Bağlanılıyor…')), g.on ? btn('Bağlantıyı kopyala', () => kopya(g.link, 'Bağlantı'), '.sm.main') : '', g.on ? btn('Anahtarı kopyala', () => kopya(g.kod, 'Anahtar'), '.sm') : '', btn(g.on ? 'Kapat' : 'Aç', () => act(call('guest.set', { id: g.id, on: !g.on })), '.sm'), btn('Sil', () => { if (confirm(`${g.ad} için anahtar ve ders kaydı silinsin mi?`)) act(call('guest.drop', { id: g.id })); }, '.sm'))),
    el('form.row', { style: 'margin-top:8px', onsubmit: (e) => { e.preventDefault(); const a = ad.value.trim(); if (!a) { ad.focus(); return toast('Önce arkadaşının adını yaz.'); } is = { ad: a, adim: 'sor' }; ciz(); } }, ad, el('button.btn.sm', {}, 'Anahtar oluştur')), yer];
}
