// Beat stüdyosu: 16 adımlık çalıcı ve yanında adım adım öğreten, dinleyip düzelten öğretmen.
import { btn, el, seg } from '../dom.js';
import { GAM, GAM_AD, KANAL, N, TARZ, analiz, dersler, dok, kopya, masa, olcu, wav, yeni, zaman } from '../beat-motor.js';
const AD = 'gamm-beat', GUC = ['boş', 'hafif', 'orta', 'güçlü'];
const oku = () => { try { const s = JSON.parse(localStorage[AD]); return s.p?.kanal && TARZ[s.tarz] ? s : null; } catch { return null; } };
export default async function (root, ctx) {
  document.body.classList.add('wide'); const kayit = oku(); let { p, tarz, no } = kayit || { p: yeni(TARZ.trap.bpm), tarz: 'trap', no: 0 }, c = null, m = null, caliyor = false, adim = 0, t0 = 0, tm = 0, alive = true, geri = [], oneri = null, once = null, sonKanal = 'melodi';
  const izgara = el('div.beat-izgara'), ders = el('section.beat-ders', { 'aria-label': 'Öğretmen' }), ust = el('div.beat-ust'), hucre = {}, run = (x) => x.catch((e) => alive && ctx.toast(e.message));
  const sakla = () => { try { localStorage[AD] = JSON.stringify({ p: { ...p, sus: undefined }, tarz, no }); } catch { /* saklanamazsa da çalışır */ } }, iz = () => { geri.push(kopya(p)); if (geri.length > 50) geri.shift(); }, L = () => dersler(tarz), say = (t) => { ctx.tts.stop(); ctx.tts.say(t); };
  // ---------- çalma: sıradaki adımlar 0,12 sn önden ses saatine yazılır ----------
  const ses = () => { if (!c) { c = new AudioContext(); m = masa(c); } c.resume(); return c; };
  function don() { while (caliyor && t0 + zaman(adim, p.bpm, p.swing) < c.currentTime + .12) { olcu(c, m, p, t0, adim, adim + 1); const i = adim, w = Math.max(0, (t0 + zaman(i, p.bpm, p.swing) - c.currentTime) * 1000); setTimeout(() => { if (caliyor && alive) izgara.dataset.an = i; izgara.querySelectorAll('.an').forEach((x) => x.classList.remove('an')); if (caliyor) izgara.querySelectorAll(`[data-i="${i}"]`).forEach((x) => x.classList.add('an')); }, w); if (++adim === N) { adim = 0; t0 += zaman(N, p.bpm); } } }
  function basla() { ses(); ctx.tts.stop(); caliyor = true; adim = 0; t0 = c.currentTime + .06; clearInterval(tm); tm = setInterval(don, 25); don(); bas(); }
  function dur() { caliyor = false; clearInterval(tm); izgara.querySelectorAll('.an').forEach((x) => x.classList.remove('an')); bas(); }
  const tekSes = (k, g, n) => { if (caliyor) return; ses(); const q = yeni(p.bpm); q.kanal[k][0] = g; q.kok = p.kok; q.ses = p.ses; if (q.nota[k]) q.nota[k][0] = n; olcu(c, m, q, c.currentTime + .01, 0, 1); };
  // ---------- üst satır ----------
  function bas() {
    ust.replaceChildren(btn(caliyor ? '■ Durdur' : '▶ Çal', () => (caliyor ? dur() : basla()), '.main'), seg(Object.entries(TARZ).map(([k, t]) => [k, t.ad]), tarz, (k) => { tarz = k; no = 0; oneri = null; sakla(); bas(); ogret(); }),
      el('label.beat-ayar', {}, `Tempo ${p.bpm}`, el('input', { type: 'range', min: 60, max: 180, value: p.bpm, 'aria-label': 'Tempo', oninput: (e) => { p.bpm = +e.target.value; e.target.parentElement.firstChild.data = `Tempo ${p.bpm}`; degisti(); } })), el('label.beat-ayar', {}, `Swing ${p.swing}`, el('input', { type: 'range', min: 0, max: 80, value: p.swing, 'aria-label': 'Swing', oninput: (e) => { p.swing = +e.target.value; e.target.parentElement.firstChild.data = `Swing ${p.swing}`; degisti(); } })),
      el('button.btn.sm', { type: 'button', 'aria-pressed': String(p.yan), onclick: () => { p.yan = !p.yan; bas(); degisti(); } }, `Kick gelince bası kıs: ${p.yan ? 'açık' : 'kapalı'}`), btn('Geri al', () => { if (geri.length) { p = geri.pop(); hepsi(); } }, '.sm'), btn('Temizle', () => { iz(); const y = yeni(p.bpm); y.swing = p.swing; p = y; no = 0; hepsi(); }, '.sm'), btn('Ses dosyası (WAV)', () => run(indir()), '.sm'));
  }
  // ---------- ızgara ----------
  const hedef = () => (oneri ? { [oneri.kanal]: oneri.adimlar.map(([i]) => i) } : L()[no]?.hedef || {});
  function ciz() {
    const h = hedef(), kare = (k, i) => { const g = p.kanal[k][i], n = el(`button.vurus.g${g}${i % 4 ? '' : '.vur'}${h[k]?.includes(i) && !(oneri ? 0 : g) ? '.hedef' : ''}`, { type: 'button', 'data-i': i, 'aria-label': `${KANAL[k]} ${i + 1}: ${GUC[g]}`, onclick: () => { iz(); p.kanal[k][i] = [2, 0, 3, 1][g]; sonKanal = p.nota[k] ? k : sonKanal; if (p.kanal[k][i]) tekSes(k, p.kanal[k][i], p.nota[k]?.[i]); degisti(); ciz(); } }); if (p.nota[k] && g) n.textContent = GAM_AD[p.nota[k][i]]; return n; };
    izgara.replaceChildren(...Object.keys(KANAL).map((k) => el('div.beat-satir', { role: 'group', 'aria-label': KANAL[k] }, el('button.beat-ad', { type: 'button', 'aria-pressed': String(!!p.sus?.[k]), title: 'Sustur / aç', onclick: () => { p.sus = { ...p.sus, [k]: !p.sus?.[k] }; ciz(); } }, KANAL[k]), ...Array.from({ length: N }, (_, i) => kare(k, i)), el('input', { type: 'range', min: 0, max: 100, value: Math.round(p.ses[k] * 100), 'aria-label': `${KANAL[k]} sesi`, oninput: (e) => { p.ses[k] = e.target.value / 100; degisti(); } }))),
      el('div.beat-satir.nota', { role: 'group', 'aria-label': 'Notalar' }, el('button.beat-ad', { type: 'button', title: 'Hangi satırın notası', onclick: () => { sonKanal = sonKanal === 'bas' ? 'melodi' : 'bas'; ciz(); } }, `${sonKanal === 'bas' ? '808' : 'Melodi'} notası`), ...Array.from({ length: N }, (_, i) => { const var_ = p.kanal[sonKanal][i]; return el('button.vurus', { type: 'button', disabled: !var_, 'aria-label': `${i + 1}. adımın notası`, onclick: () => { iz(); p.nota[sonKanal][i] = (p.nota[sonKanal][i] + 1) % GAM.length; tekSes(sonKanal, 3, p.nota[sonKanal][i]); degisti(); ciz(); } }, var_ ? '♪' : ''); }), el('span')));
  }
  // ---------- öğretmen ----------
  const degisti = () => { sakla(); const l = L(); if (!oneri && l[no]?.tamam(p) && ders.dataset.tamam !== '1') ogret(); };
  function ogret(sesli) {
    const l = L(), d = l[no]; ders.dataset.tamam = ''; ciz();
    if (oneri) return oneriler();
    if (!d) return ders.replaceChildren(el('h3', {}, 'Beat’in hazır'), el('p', {}, 'Temel derslerin hepsini bitirdin. Şimdi dinletip düzelttirebilir ya da ses dosyası olarak alabilirsin.'), el('div.row', {}, btn('Beat’imi dinle, ne eksik?', dinle, '.main'), btn('Dersi baştan al', () => { no = 0; ogret(true); }, '.sm')));
    const ok = d.tamam(p); ders.dataset.tamam = ok ? '1' : ''; if (sesli) say(`${d.anlat} ${d.neden}`);
    ders.replaceChildren(el('div.beat-yol', { 'aria-label': `${no + 1}. ders, ${l.length} ders` }, l.map((x, i) => el(`button${i === no ? '.simdi' : ''}${x.tamam(p) ? '.oldu' : ''}`, { type: 'button', onclick: () => { no = i; ogret(true); } }, x.baslik))), el('h3', {}, `${no + 1}. ${d.baslik}`), el('p.anlat', {}, d.anlat), el('p', {}, d.neden), ok ? el('p.good', { role: 'status' }, 'Olmuş. Dinle, sonra sıradakine geç.') : '',
      el('div.row', {}, ok ? btn(no + 1 < l.length ? 'Sıradaki ders' : 'Bitir', () => { no++; sakla(); ogret(true); }, '.main') : btn('Bana göster', () => { iz(); d.yap(p); hepsi(); if (!caliyor) basla(); }, '.main'), btn('Sesli anlat', () => say(`${d.anlat} ${d.neden}`), '.sm'), btn('Beat’imi dinle, ne eksik?', dinle, '.sm'), btn('FL Studio’da göster', () => run(ctx.call('teach.start', {})), '.sm')));
  }
  function dinle() {
    const a = analiz(p); say(a.length ? `${a[0].baslik}. ${a[0].neden}` : 'Temeli sağlam. İstersen daha derin bakayım.');
    ders.replaceChildren(el('h3', {}, a.length ? 'Kulağıma takılanlar' : 'Temeli sağlam'), ...(a.length ? a.map((x) => el('div.item', {}, el('div', {}, x.baslik, el('small', {}, x.neden)))) : [el('p', {}, 'Ölçebildiğim bir eksik yok.')]), el('div.row', { style: 'margin-top:12px' }, btn('Daha kaliteli yap', () => run(sor()), '.main'), btn('‹ Derse dön', () => ogret(), '.sm')), el('p.kaynak', {}, '“Daha kaliteli yap” yalnızca vuruş tablosunu modele yollar.'));
  }
  async function sor() { ders.replaceChildren(el('p', {}, 'Beat’ini inceliyorum…')); let r; try { r = await ctx.call('beat.tips', { tarz: TARZ[tarz].ad, bpm: p.bpm, swing: p.swing, kalip: Object.fromEntries(Object.keys(KANAL).map((k) => [k, p.kanal[k].map((v, i) => (p.nota[k] && v ? [v, p.nota[k][i]] : v))])) }); } catch (e) { ogret(); throw e; } if (!alive) return; oneri = r.oneriler[0]; oneri.hep = r.oneriler; oneri.genel = r.genel; oneri.by = r.by; once = null; say(`${r.genel} ${oneri.neden}`); ogret(); }
  function oneriler() {
    const hep = oneri.hep, sec = (o) => { oneri = Object.assign(o, { hep, genel: oneri.genel, by: oneri.by }); once = null; ogret(); }, uygula = () => { iz(); once = kopya(p); for (const [i, g] of oneri.adimlar) p.kanal[oneri.kanal][i] = g; oneri.oldu = true; hepsi(); if (!caliyor) basla(); };
    ders.replaceChildren(el('h3', {}, 'Daha kaliteli yapmak için'), el('p', {}, oneri.genel), ...hep.map((o) => el(`button.oneri-kart${o === oneri ? '.secili' : ''}`, { type: 'button', onclick: () => sec(o) }, el('b', {}, `${o.oldu ? '✓ ' : ''}${o.baslik}`), el('small', {}, `${KANAL[o.kanal]}: ${o.neden}`))),
      el('div.row', { style: 'margin-top:12px' }, once ? btn('Öncesini dinle', () => { const y = p; p = once; once = y; hepsi(); }, '.main') : btn('Uygula ve dinle', uygula, '.main'), btn('‹ Derse dön', () => { oneri = once = null; ogret(); }, '.sm')), el('p.kaynak', {}, `${ctx.provider(oneri.by)} önerdi. Beğenmezsen “Geri al”.`));
  }
  const hepsi = () => { sakla(); bas(); ogret(); };
  async function indir() { if (!Object.values(p.kanal).flat().some(Boolean)) throw new Error('Önce bir beat yap.'); ctx.toast('Ses dosyası hazırlanıyor…'); const b = wav(await dok(p, 8)); const a = el('a', { href: URL.createObjectURL(b), download: `GAMM ${TARZ[tarz].ad} ${p.bpm} bpm.wav` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 30000); }
  root.append(el('div.sheet.beat', {}, el('div.in', {}, el('h2', {}, 'Beat stüdyosu'), ust, el('div.beat-kaydir', {}, izgara), ders))); bas(); ogret(); if (!kayit) say('Hoş geldiniz efendim. Bir tarz seçin, beat’i adım adım birlikte yapalım. Parlayan kutulara dokunun.');
  const tus = (e) => { if (e.code === 'Space' && !/INPUT|TEXTAREA|BUTTON/.test(document.activeElement?.tagName)) { e.preventDefault(); caliyor ? dur() : basla(); } }; addEventListener('keydown', tus);
  return () => { alive = false; caliyor = false; clearInterval(tm); removeEventListener('keydown', tus); c?.close(); };
}
