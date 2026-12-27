// Ders çalışma: süre, 10. sınıf konuları, anlatım, test, aralıklı tekrar ve ekran görüntüsünden soru çözme.
import { btn, el, seg } from '../dom.js';
import { hata, merdiven, prova, videolar } from '../ders/ogretmen.js';
import { notlar, pdf } from '../ders/notlar.js';
import { kes, ssYapistir } from '../ss.js';
const sure = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`, HARF = 'ABCDE', key = (d, u, k) => `${d.id}/${u}/${k}`;
let plan = null, son = null, bolum = 'konular', sinav = null;      // son: ekran kapanıp açılınca kaldığı ders
export default async function (root, ctx, arg) {
  document.body.classList.add('wide'); const box = el('div.in.ders'), sayac = el('section.sayac', { 'aria-label': 'Süre' }), say = (t, elle) => ctx.tts.say(t, elle); root.append(el('div.sheet', {}, sayac, box)); let v = null, alive = true, tick = 0, no = 0;
  const call = (n, d) => ctx.call(`study.${n}`, d), run = (p) => p.catch((e) => { if (alive) ctx.toast(e.message); });
  [plan, v] = await Promise.all([plan || call('plan'), call('view')]);
  const ders = (id) => plan.dersler.find((x) => x.id === id), bul = (k) => { const [d, u, i] = k.split('/'), c = ders(d); return { c, u: c.uniteler[u], ad: c.uniteler[u].konular[i] }; }, not = (k) => v.topics[k] || { d: 0, y: 0 }, puan = (k) => { const t = not(k), n = t.d + t.y; return n >= 3 ? Math.round(100 * t.d / n) : null; };
  const bekle = (t) => { const p = el('p.bekle', { role: 'status' }, t); box.replaceChildren(p); ctx.demoState?.('thinking', 60000); return ++no; }, bitti = () => ctx.demoState?.('idle', 1), ust = (t, ...b) => el('div.kalem-ust', {}, el('h2', {}, t), ...b);

  const sinavlar = (k) => { const [d, u, i] = k.split('/'); return v.moved[k] || ders(d).uniteler[u].sinav[i]; }; let notBirak = null;
  const o = { ctx, box, run, call, say, sus: () => ctx.tts.stop(), ust: (...a) => ust(...a), bekle: (t) => bekle(t), bitti: () => bitti(), canli: (n) => alive && (n === undefined || n === no), basa: () => { box.parentElement.scrollTop = 0; }, ana: () => ana(null), merdiven: (kim, z, geri) => merdiven(o, kim, z, geri) };
  const notAc = async (id) => { bolum = 'notlar'; notBirak = await notlar(o, plan, id); };

  // ---------- süre ----------
  function saat() {
    const t = v.timer, kalan = Math.max(0, Math.round(t.bitis - Date.now() / 1000)), n = t.mod ? kalan : v.set.calis * 60, oran = t.mod ? 1 - kalan / (t.dk * 60) : 0, today = v.week.at(-1).dk;
    const yuzuk = el('div.yuzuk', { style: `--o:${(oran * 360).toFixed(1)}deg` }, el('b', { role: 'timer', 'aria-label': 'Kalan süre' }, sure(n)), el('small', {}, { calis: 'Çalışıyorsun', mola: 'Mola' }[t.mod] || 'Hazır'));
    const op = (ne, x = {}) => () => run(call('timer', { op: ne, ...x }).then((m) => { if (ne === 'bitir' && m) { ctx.toast(`${m} dakika çalıştın.`); teslim(); } }));
    sayac.replaceChildren(yuzuk, el('div.sayac-yan', {}, t.mod === 'calis' && t.konu ? el('p', {}, t.konu) : '', el('div.row', {}, ...(t.mod ? [btn(t.mod === 'calis' ? 'Mola ver' : 'Çalışmaya dön', op(t.mod === 'calis' ? 'mola' : 'calis', t.mod === 'mola' ? { konu: t.konu } : {}), '.sm.main'), btn('Bitir', op('bitir'), '.sm')] : [btn('Başla', op('calis'), '.main'), seg([[25, '25 dk'], [40, '40 dk'], [50, '50 dk']], v.set.calis, (n) => run(call('set', { calis: n })))])),
      el('p', {}, `Bugün ${today} dakika`, v.seri > 1 ? `, ${v.seri} gündür aralıksız` : '', ctx.telefon ? '.' : '. Çalışırken mesaj bildirimleri susar.')), el('div.cubuk.hafta', { role: 'img', 'aria-label': `Son yedi gün: ${v.week.map((x) => x.dk).join(', ')} dakika` }, v.week.map((x) => el('div', { title: `${x.dk} dakika` }, el('i', { style: `height:${Math.max(3, Math.min(56, x.dk / Math.max(30, ...v.week.map((q) => q.dk)) * 56))}px` }), el('small', {}, new Date(`${x.gun}T12:00`).toLocaleDateString('tr-TR', { weekday: 'narrow' }))))));
  }
  /** Çalışma bitti: notları PDF olarak verir. */
  const teslim = () => ctx.call('notes.list').then((l) => { if (l.length && alive) box.prepend(el('div.oneri-satir', {}, el('span', {}, `Çalışma bitti. ${l.length} notunu PDF olarak vereyim mi?`), btn('PDF ver', (e) => { e.target.closest('.oneri-satir').remove(); run(pdf(o)); }, '.sm.main'), btn('Kalsın', (e) => e.target.closest('.oneri-satir').remove(), '.sm'))); }, () => {});
  const yenile = async () => { v = await call('view'); if (alive) saat(); };

  // ---------- dersler ve konular ----------
  const sekme = () => el('nav.ders-sekme', { 'aria-label': 'Ders bölümleri' }, [['konular', 'Konular'], ['sinav', 'Sınavlar'], ['notlar', 'Notlarım'], ['temel', 'Temelden anlat']].map(([k, ad]) => el('button', { type: 'button', 'aria-current': k === bolum ? 'page' : 'false', onclick: () => { bolum = k; son = null; ana(null); } }, ad)));
  function ana(id = son) {
    notBirak?.(); notBirak = null; no++; bitti(); if (bolum === 'notlar' && !id) return run(notAc()); if (bolum === 'sinav' && !id) return sinavEkrani(); if (bolum === 'temel' && !id) return temelSor(); if (id) bolum = 'konular'; const c = id && ders(id); son = c ? c.id : null;
    const ss = ctx.telefon ? el('div.row.ss-satir', {}, btn('Sorunun fotoğrafını çek', () => ctx.telefon.foto(secim), '.main')) : el('div.row.ss-satir', {}, btn('Ekrandan soru al', () => run(ekran()), '.main'), el('small', {}, v.shot ? 'Her yerden Ctrl+Alt+S. Ya da görüntüyü buraya Ctrl+V ile yapıştır.' : 'Görüntüyü buraya Ctrl+V ile yapıştırabilirsin.'));
    const tekrar = v.due ? el('div.oneri-satir', {}, el('span', {}, `Tekrar zamanı gelen ${v.due} soru var.`), btn('Tekrarla', () => run(tekrarla()), '.sm.main')) : '';
    if (!c) return box.replaceChildren(sekme(), ss, tekrar, ust('10. sınıf dersleri'), el('div.dersler', {}, plan.dersler.map((d) => { const all = d.uniteler.flatMap((u, i) => u.konular.map((_, j) => key(d, i, j))), n = all.filter((k) => not(k).oku || not(k).d + not(k).y).length; return el('button.ders-kart', { type: 'button', onclick: () => ana(d.id) }, el('b', {}, d.ad), el('small', {}, `${d.uniteler.length} ünite, ${all.length} konu`), el('div.meter', { title: `${n} konuya baktın` }, el('i', { style: `width:${n / all.length * 100}%` }))); })), el('p.kaynak', {}, `Konular: ${plan.kaynak}`));
    box.replaceChildren(sekme(), ss, tekrar, ust(c.ad, btn('‹ Dersler', () => ana(null), '.sm')), ...c.uniteler.map((u, i) => el('details.unite', { open: i === 0 || u.konular.some((_, j) => not(key(c, i, j)).oku) }, el('summary', {}, `${i + 1}. ${u.ad}`), ...u.konular.map((ad, j) => { const k = key(c, i, j), p = puan(k), t = not(k); return el('div.item', {}, el('button.pick', { type: 'button', onclick: () => run(anlat(k)) }, ad, el('small', {}, p !== null ? `Testlerde %${p} doğru` : t.oku ? 'Anlatıma baktın' : 'Henüz bakmadın')), p !== null ? el(`span.tag.${p >= 70 ? 'veri' : p >= 45 ? 'varsayim' : 'kotu'}`, {}, p >= 70 ? 'İyi' : p >= 45 ? 'Orta' : 'Zayıf') : '', btn('Test', () => run(test(k)), '.sm')); }))));
  }

  // ---------- sınavlar ----------
  function simdikiSinav() { const [m, g] = [new Date().getMonth() + 1, new Date().getDate()], t = m * 100 + g; return t >= 901 && t <= 1115 ? '1-1' : t > 1115 || t <= 120 ? '1-2' : t <= 410 ? '2-1' : '2-2'; }
  function sinavEkrani() {
    no++; bitti(); bolum = 'sinav'; sinav ||= simdikiSinav(); const DAYANAK = { 'bu yıl': 'MEB’in 2026-2027 tablosundan', 'geçen yıl': 'MEB’in 2025-2026 tablosundan, okulun değiştirebilir', tahmin: 'Konu sırasına göre tahmin; öğretmenine sor' };
    box.replaceChildren(sekme(), ust(plan.sinavlar[sinav]), seg(Object.entries(plan.sinavlar), sinav, (s) => { sinav = s; sinavEkrani(); }), el('p', {}, 'Yazılılarda çoktan seçmeli soru yok; prova da gerçek sınav gibi açık uçlu.'), ...plan.dersler.map((c) => { const ks = c.uniteler.flatMap((u, i) => u.konular.map((ad, j) => [key(c, i, j), ad])).filter(([k]) => sinavlar(k).includes(sinav)), iyi = ks.filter(([k]) => (puan(k) ?? 0) >= 70).length;
      return el('details.unite', {}, el('summary', {}, el('span', {}, c.ad), el('small', {}, ` ${ks.length} konu${iyi ? `, ${iyi} tanesi iyi` : ''}`)), el('div.row', { style: 'margin:6px 0' }, ks.length ? btn('Yazılı provası', () => run(prova(o, c, sinav, `${c.ad}, ${plan.sinavlar[sinav]}`, sinavEkrani)), '.sm.main') : '', el('small', {}, DAYANAK[c.dayanak[sinav[0] - 1]])),
        ...ks.map(([k, ad]) => { const p = puan(k), t = el('select.field.narrow', { 'aria-label': `${ad} hangi sınavda`, title: 'Okulunun takvimine göre taşı', onchange: () => run(call('move', { key: k, exams: t.value ? [t.value] : [] }).then(async () => { v = await call('view'); sinavEkrani(); })) }, el('option', { value: '' }, 'MEB’e göre'), ...Object.entries(plan.sinavlar).map(([s, a]) => el('option', { value: s, selected: v.moved[k]?.[0] === s }, a))); return el('div.item', {}, el('button.pick', { type: 'button', onclick: () => run(anlat(k)) }, ad, el('small', {}, p !== null ? `%${p} doğru` : not(k).oku ? 'Anlatıma baktın' : 'Henüz bakmadın')), t, btn('Test', () => run(test(k)), '.sm')); })); }), el('p.kaynak', {}, `Kaynak: ${plan.sinav_kaynagi}`));
  }
  // ---------- "şunu bilmiyorum" ----------
  function temelSor() {
    const q = el('input.field', { placeholder: 'Örneğin: üslü sayılar, kesirlerde bölme, mol kavramı', 'aria-label': 'Bilmediğin konu' }), d = el('select.field.narrow', { 'aria-label': 'Ders' }, plan.dersler.map((x) => el('option', { value: x.ad }, x.ad)));
    box.replaceChildren(sekme(), ust('Neyi bilmiyorsun?'), el('p', {}, 'Konuyu en basit hâliyle anlatırım. İçinde geçen bir şeyi de bilmiyorsan ona dokun; en temele kadar ineriz, anladıkça geri çıkarız.'), el('form.row', { onsubmit: (e) => { e.preventDefault(); if (q.value.trim()) merdiven(o, { ders: d.value }, [q.value.trim()], () => ana(null)); } }, d, q, el('button.btn.main', {}, 'Temelden anlat'))); q.focus();
  }

  // ---------- anlatım ----------
  async function anlat(k, fresh) {
    const { c, u, ad } = bul(k), n = bekle(`${ad} hazırlanıyor…`); let d; son = c.id; try { d = await call('lesson', { key: k, fresh }); } catch (e) { if (alive && n === no) ana(c.id); throw e; } if (!alive || n !== no) return; bitti();
    const oku = () => { ctx.tts.stop(); say([d.ozet, ...d.bolumler.map((b) => `${b.baslik}. ${b.metin}`)].join(' '), true); }, q = el('input.field', { placeholder: 'Neresini anlamadın?', 'aria-label': 'Anlamadığın yer' }), cevap = el('div', { role: 'status' }), adim = el('ol.adimlar', {}, d.ornek.adimlar.map((a) => el('li', {}, a)));
    box.replaceChildren(ust(ad, btn('‹ Konular', () => ana(c.id), '.sm')), el('p', {}, `${c.ad}, ${u.ad}`), el('div.row', {}, btn('Bu konudan test çöz', () => run(test(k)), '.main'), btn('Temelden anlat', () => { ctx.tts.stop(); merdiven(o, { key: k }, [ad], () => run(anlat(k))); }), btn('Nota çevir', () => run(ctx.call('notes.lesson', { key: k }).then((x) => notAc(x.id)))), btn('Sesli anlat', oku), btn('Sus', () => ctx.tts.stop()), btn('Yeniden yaz', () => run(anlat(k, true)))), el('p.giris', {}, d.ozet),
      ...d.bolumler.flatMap((b) => [el('h3', {}, b.baslik), el('p.metin', {}, b.metin)]), d.formuller.length ? el('div.formul', {}, el('h3', {}, 'Formüller'), ...d.formuller.map((f) => el('p', {}, f))) : '',
      d.ornek.soru ? el('details.ornek', {}, el('summary', {}, 'Çözümlü örnek'), el('p.metin', {}, d.ornek.soru), adim, el('p', {}, el('b', {}, `Cevap: ${d.ornek.cevap}`))) : '', d.hatalar.length ? [el('h3', {}, 'Sık yapılan hatalar'), el('ul', {}, d.hatalar.map((h) => el('li', {}, h)))] : '', d.kontrol ? [el('h3', {}, 'Kendini dene'), el('p.metin', {}, d.kontrol)] : '',
      el('h3', {}, 'Videolar'), videolar(o, k), el('h3', {}, 'Anlamadığın yer'), el('form.row', { onsubmit: (e) => { e.preventDefault(); if (!q.value.trim()) return; cevap.replaceChildren(el('p', {}, 'Başka türlü anlatıyorum…')); run(call('explain', { key: k, q: q.value }).then((t) => { if (alive) { cevap.replaceChildren(el('p.metin', {}, t)); say(t); } }, (x) => { cevap.replaceChildren(); throw x; })); } }, q, el('button.btn', {}, 'Sor')), cevap, el('p.kaynak', {}, `Çerçeve MEB programından; anlatımı ${ctx.provider(d.by)} yazdı, yanlış olabilir.`)); box.parentElement.scrollTop = 0;
  }

  // ---------- test ve tekrar ----------
  async function test(k, level = 'orta') {
    const { c, ad } = bul(k), n = bekle(`${ad} için sorular yazılıyor ve cevapları denetleniyor…`); let q; son = c.id; try { q = await call('quiz', { key: k, n: 5, level }); } catch (e) { if (alive && n === no) ana(c.id); throw e; } if (alive && n === no) { bitti(); sor(q, ad, () => [seg([['kolay', 'Kolay'], ['orta', 'Orta'], ['zor', 'Zor']], level, (l) => run(test(k, l))), btn('Yeni test', () => run(test(k, level)), '.main'), btn('Konuyu anlat', () => run(anlat(k)))], () => ana(c.id)); }
  }
  async function tekrarla() { const q = await call('review'); if (!q.length) { ctx.toast('Tekrar bekleyen soru yok.'); return ana(); } sor(q.map((x) => ({ ...x, denetli: true })), 'Tekrar', () => [], () => ana()); }
  function sor(liste, ad, sonra, geri) {
    let i = 0, d = 0, mine = ++no;
    const next = () => {
      if (!alive || mine !== no) return; const q = liste[i];
      if (!q) { const p = Math.round(100 * d / liste.length); say(`${liste.length} soruda ${d} doğru.`); return box.replaceChildren(ust(ad, btn('‹ Konular', geri, '.sm')), el('p.sonuc', {}, `${liste.length} soruda ${d} doğru`), el('p', {}, p === 100 ? 'Hepsi doğru, bu konu oturmuş.' : 'Yanlışların tekrar listene girdi; yarın yeniden soracağım.'), el('div.row', {}, ...sonra())); }
      const out = el('div', { role: 'status' }), sec = q.secenekler.map((s, m) => el('button.secenek', { type: 'button', onclick: () => cevap(m) }, el('b', {}, HARF[m]), el('span', {}, s))); let ok = false, sahne = [];
      const cevap = (m) => { if (ok) return; ok = true; const dogru = m === q.dogru; if (dogru) d++; sec.forEach((b, x) => { b.disabled = true; if (x === q.dogru) b.classList.add('dogru'); else if (x === m) b.classList.add('yanlis'); }); run(call('answer', { q, right: dogru }));
        out.replaceChildren(el('p', {}, el('b', { className: dogru ? 'good' : 'bad' }, dogru ? 'Doğru.' : `Yanlış, doğrusu ${HARF[q.dogru]}.`)), el('p.metin', {}, q.cozum), dogru ? '' : hata(o, { q, cevap: q.secenekler[m], dogru: q.secenekler[q.dogru] }, { key: q.konu }, () => { mine = ++no; box.replaceChildren(...sahne); }), btn(i + 1 < liste.length ? 'Sonraki soru' : 'Bitir', () => { i++; next(); }, '.main')); [...out.querySelectorAll('button')].at(-1).focus(); sahne = [...box.childNodes]; };
      box.replaceChildren(ust(ad, btn('‹ Konular', geri, '.sm')), el('p', {}, `${i + 1} / ${liste.length}${q.denetli ? '' : ' · cevabı ikinci kez denetlenemedi'}`), el('p.soru', {}, q.soru), el('div.secenekler', {}, sec), out);
    }; next();
  }

  // ---------- ekran görüntüsünden soru ----------
  async function ekran(last) { const img = await call('shot', { last }); if (img && alive) secim(`data:image/jpeg;base64,${img}`); }
  function secim(src) { no++; bitti(); kes(box, src, { baslik: 'Soruyu çerçevele', geri: () => ana(), sec: (jpg) => run(coz(jpg)) }); }
  async function coz(jpg) {
    const img = el('img.ss', { src: `data:image/jpeg;base64,${jpg}`, alt: 'Seçtiğin soru' }), n = bekle('Soruyu okuyor ve iki kez çözüyorum…'); box.append(img); let d; try { d = await call('solve', { image: jpg }); } catch (e) { if (alive && n === no) ana(); throw e; } if (!alive || n !== no) return; bitti();
    const govde = el('div'), ac = () => { govde.replaceChildren(el('h3', {}, 'Çözüm'), el('ol.adimlar', {}, d.adimlar.map((a) => el('li', {}, a))), d.cevap ? el('p.sonuc', {}, `Cevap: ${d.cevap}`) : '', d.neden ? el('p.metin', {}, d.neden) : '', d.ikinci ? [el('h3', {}, 'İkinci çözüm farklı çıktı'), el('ol.adimlar', {}, d.ikinci.adimlar.map((a) => el('li', {}, a))), el('p', {}, el('b', {}, `Cevap: ${d.ikinci.cevap}`))] : '');
      govde.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); ctx.tts.stop(); say(d.ikinci ? 'İki çözüm farklı sonuç verdi, ikisini de gösteriyorum. Öğretmenine danışmanı öneririm.' : `${d.adimlar.slice(0, 3).join(' ')} ${d.cevap ? `Cevap: ${d.cevap}.` : ''}`); };
    const DURUM = { tuttu: ['veri', 'İki çözüm aynı sonucu verdi'], tutmadi: ['kotu', 'İki çözüm farklı, dikkatli ol'], tek: ['varsayim', 'Bir kez çözüldü, denetlenemedi'] }[d.durum];
    box.replaceChildren(ust(d.konu || 'Sorun', btn('‹ Dersler', () => ana(), '.sm')), img, d.soru ? el('details', {}, el('summary', {}, 'Okuduğum soru'), el('p.metin', {}, d.soru)) : '', d.okunamayan ? el('p.bad', {}, `Okuyamadığım yer: ${d.okunamayan}`) : '', DURUM ? el(`span.tag.${DURUM[0]}`, {}, DURUM[1]) : '',
      d.ipucu && d.cevap ? el('p.giris', {}, `İpucu: ${d.ipucu}`) : '', el('div.row', {}, d.cevap ? btn('Çözümü göster', ac, '.main') : '', d.key ? btn('Bu konuyu anlat', () => run(anlat(d.key))) : '', d.key ? btn('Benzer sorular', () => run(test(d.key))) : '', btn('Başka soru', () => (ctx.telefon ? ctx.telefon.foto(secim) : run(ekran())))), govde, el('p.kaynak', {}, `${ctx.provider(d.by)} çözdü, yanlış olabilir.`)); if (!d.cevap) ac(); else if (d.ipucu) say(`İpucu vereyim: ${d.ipucu}`);
  }

  const show = (a) => { if (a?.notlar) { son = null; bolum = 'notlar'; return ana(null); } if (a?.temel) return merdiven(o, {}, [a.temel], () => ana(null)); if (a?.ss) return run(ekran(a.last === true)); if (a?.key) return run(a.test ? test(a.key) : anlat(a.key)); if (a?.tekrar) return run(tekrarla()); ana(a?.ders || son); };
  const off = [ctx.on('study.changed', () => run(yenile())), ssYapistir((src) => secim(src))]; tick = setInterval(() => v.timer.mod && saat(), 1000); saat(); show(arg);
  const done = () => { notBirak?.(); alive = false; clearInterval(tick); bitti(); off.forEach((f) => f?.()); }; done.api = { show }; return done;
}
