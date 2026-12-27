// Öğretmen ekranları: temele inen merdiven, "nerede hata yaptım", konu videoları, yazılı provası.
import { btn, el } from '../dom.js';
const liste = (a) => el('ol.adimlar', {}, a.map((x) => el('li', {}, x))), ornek = (o) => (o?.soru ? el('div.ornek-kutu', {}, el('b', {}, 'Örnek'), el('p.metin', {}, o.soru), liste(o.adimlar), o.cevap ? el('p', {}, el('b', {}, `Cevap: ${o.cevap}`)) : '') : '');

/** Konu -> onun temeli -> onun temeli... "Anladım" bir basamak yukarı çıkarır. zincir[0] asıl konudur. */
export function merdiven(o, kim, zincir, geri) {
  const yol = zincir.map((ad) => ({ ad, d: null }));
  async function git(onceki) {
    const b = yol.at(-1); if (!b.d || onceki) { const n = o.bekle(onceki ? 'Bir tur daha, başka türlü anlatıyorum…' : `${b.ad}: en baştan anlatıyorum…`); try { b.d = await o.call('step', { ...kim, zincir: yol.map((x) => x.ad), onceki }); } catch (e) { if (o.canli(n)) { if (yol.length > 1) { yol.pop(); ciz(); } else geri(); } throw e; } if (!o.canli(n)) return; o.bitti(); o.say(b.d.metin); } ciz();
  }
  function ciz() {
    const b = yol.at(-1), d = b.d; if (!d) return o.run(git()); const cevap = el('p.metin', { hidden: true }, d.kontrol.cevap);
    const yukari = () => { o.sus(); if (yol.length === 1) return geri(); yol.pop(); if (yol.at(-1).d) { o.say(`Güzel. Şimdi ${yol.at(-1).ad} konusuna dönelim.`); ciz(); } else o.run(git()); };
    o.box.replaceChildren(o.ust(b.ad, btn('‹ Çık', () => { o.sus(); geri(); }, '.sm')), el('ol.merdiven', { 'aria-label': 'Basamaklar' }, yol.map((x, i) => el(`li${i === yol.length - 1 ? '.simdi' : ''}`, {}, i < yol.length - 1 ? el('button', { type: 'button', onclick: () => { o.sus(); yol.length = i + 1; ciz(); } }, x.ad) : x.ad))),
      el('p.metin', {}, d.metin), ornek(d.ornek), d.kontrol.soru ? el('div.kontrol', {}, el('b', {}, 'Anladın mı? '), d.kontrol.soru, ' ', btn('Cevabı gör', (e) => { cevap.hidden = false; e.target.remove(); }, '.sm'), cevap) : '',
      el('div.row', {}, btn(yol.length > 1 ? `Anladım, “${yol.at(-2).ad}” konusuna dön` : 'Anladım', yukari, '.main'), btn('Anlamadım, bir tur daha anlat', () => o.run(git(d.metin))), btn('Sesli anlat', () => { o.sus(); o.say(d.metin, true); })),
      ...(d.temel.length ? [el('h3', {}, 'Bunun temelinde şunlar var. Bilmediğine dokun, oradan başlayalım.'), el('div.temeller', {}, d.temel.map((t) => el('button.temel', { type: 'button', onclick: () => { o.sus(); yol.push({ ad: t.ad, d: null }); o.run(git()); } }, el('b', {}, t.ad), el('small', {}, t.neden))))] : [el('p', {}, 'En temel basamaktasın, bunun altı yok.')]), el('p.kaynak', {}, `${o.ctx.provider(d.by)} anlattı, yanlış olabilir.`)); o.basa();
  }
  o.run(git());
}

/** Yanlış cevaptan sonra: hatanın yeri ve altındaki eksik konular. */
export function hata(o, veri, kim, geri) {
  const kutu = el('div.hata-kutu', { role: 'status' }), nasil = el('input.field', { placeholder: 'İstersen yaz: nasıl düşündün?', 'aria-label': 'Nasıl düşündün' });
  const bak = async () => { kutu.replaceChildren(el('p', {}, 'Nerede takıldığını arıyorum…')); let d; try { d = veri.hazir || await o.call('wrong', { ...veri, nasil: nasil.value }); } catch (e) { sor(); throw e; } if (!veri.hazir && !kutu.isConnected) return;
    kutu.replaceChildren(el('h3', {}, 'Hatanın yeri'), el('p.metin', {}, d.nerede), d.neden ? el('p.metin', {}, d.neden) : '', d.dogrusu ? el('p.metin.dogrusu', {}, d.dogrusu) : '', ...(d.eksik.length ? [el('h3', {}, 'Anlamadıysan buradan başlayalım'), el('div.temeller', {}, d.eksik.map((t) => el('button.temel', { type: 'button', onclick: () => { o.sus(); merdiven(o, kim, [t.ad], geri); } }, el('b', {}, t.ad), el('small', {}, t.neden))))] : [])); o.sus(); o.say(`${d.nerede} ${d.neden || ''}`); };
  const sor = () => kutu.replaceChildren(el('div.row', {}, nasil, btn('Nerede hata yaptım?', () => o.run(bak()), '.main'))); if (veri.hazir) o.run(bak()); else sor(); return kutu;
}

/** Konu videoları: yalnızca bulunan gerçek YouTube sayfaları; kullanıcının tarayıcısında açılır. */
export function videolar(o, key) {
  const kutu = el('div.videolar'), ac = (url) => o.run(o.call('open', { url }).then((t) => o.ctx.toast(t))), YT = 'https://www.youtube.com/';
  const getir = async (fresh) => { kutu.replaceChildren(el('p', {}, 'Bu konunun videolarını arıyorum…')); let d; try { d = await o.call('videos', { key, fresh }); } catch (e) { kutu.replaceChildren(btn('Videoları yeniden ara', () => o.run(getir(true)))); throw e; }
    kutu.replaceChildren(...d.videolar.map((v) => el('button.video', { type: 'button', onclick: () => ac(`${YT}watch?v=${v.id}`) }, el('i', { 'aria-hidden': 'true' }, '▶'), el('span', {}, v.ad))), d.videolar.length ? '' : el('p', {}, d.neden ? `Kendim arayamadım: ${d.neden}` : 'Doğrudan video bulamadım.'), el('div.row', {}, btn('YouTube’da hepsine bak', () => ac(d.ara), '.sm'), btn('Yeniden ara', () => o.run(getir(true)), '.sm')), el('p.kaynak', {}, 'Videolar tarayıcında açılır. İzledikten sonra anlamadıysan “Temelden anlat”a bas.')); };
  kutu.append(btn('Konu anlatım videoları bul', () => o.run(getir()))); return kutu;
}

/** Yazılı provası: açık uçlu sorular, yazılan cevap puanlanır. */
export async function prova(o, ders, sinav, ad, geri) {
  const n = o.bekle(`${ad} için açık uçlu yazılı provası hazırlıyorum…`); let q; try { q = await o.call('mock', { ders: ders.id, sinav }); } catch (e) { if (o.canli(n)) geri(); throw e; } if (!o.canli(n)) return; o.bitti(); let i = 0; const puan = [];
  const ciz = () => {
    const s = q[i]; if (!s) { const t = Math.round(puan.reduce((a, b) => a + b, 0) * 10 / puan.length); o.say(`Provan bitti. Yüz üzerinden ${t}.`); return o.box.replaceChildren(o.ust(ad, btn('‹ Sınav', geri, '.sm')), el('p.sonuc', {}, `100 üzerinden ${t}`), el('p', {}, t >= 85 ? 'Bu sınava hazırsın.' : 'Zayıf kalan konular sınav listesinde işaretlendi.'), el('div.row', {}, btn('Yeni prova', () => o.run(prova(o, ders, sinav, ad, geri)), '.main'))); }
    const ta = el('textarea.field', { rows: 6, placeholder: 'Cevabını, işlem adımlarınla birlikte yaz.', 'aria-label': 'Cevabın' }), out = el('div', { role: 'status' }), ver = btn('Cevabımı puanla', async () => { ver.disabled = true; out.replaceChildren(el('p', {}, 'Puanlıyorum…')); let g; try { g = await o.call('grade', { q: s, cevap: ta.value }); } catch (e) { ver.disabled = false; out.replaceChildren(); return o.ctx.toast(e.message); } if (!out.isConnected) return; puan.push(g.puan); ta.readOnly = true; ver.remove();
      out.replaceChildren(el(`p.sonuc${g.puan >= 6 ? '' : '.dusuk'}`, {}, `${g.puan} / 10`), g.dogru ? el('p.metin', {}, g.dogru) : '', g.nerede && g.puan < 10 ? hata(o, { hazir: g }, { ders: ders.ad }, geri) : '', el('details', {}, el('summary', {}, 'Örnek cevap'), el('p.metin', {}, s.cevap)), btn(i + 1 < q.length ? 'Sonraki soru' : 'Bitir', () => { o.sus(); i++; ciz(); }, '.main')); }, '.main');
    o.box.replaceChildren(o.ust(ad, btn('‹ Sınav', geri, '.sm')), el('p', {}, `${i + 1} / ${q.length}. Gerçek yazılı gibi, sorular açık uçlu.`), el('p.soru', {}, s.soru), ta, el('div.row', { style: 'margin:10px 0' }, ver), out); o.basa(); ta.focus();
  }; ciz();
}
