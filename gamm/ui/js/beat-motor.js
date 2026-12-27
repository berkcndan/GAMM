// Beat motoru: 16 adımlık kalıp, tarayıcıda üretilen sesler, çalma ve WAV. Kalıp işleri (ders, analiz, zamanlama) tarayıcısız test edilir.
export const KANAL = { kick: 'Kick', snare: 'Snare', clap: 'Clap', hat: 'Hi-hat', ohat: 'Açık hat', perc: 'Perküsyon', bas: '808 bas', melodi: 'Melodi' };
export const N = 16, GAM = [0, 3, 5, 7, 10, 12, 15], GAM_AD = ['1', '♭3', '4', '5', '♭7', '1↑', '♭3↑'];      // minör pentatonik: hangi nota gelse uyar
const bos = () => Array(N).fill(0), notali = (k) => k === 'bas' || k === 'melodi';
export const yeni = (bpm = 120) => ({ bpm, swing: 0, yan: false, kok: 41, kanal: Object.fromEntries(Object.keys(KANAL).map((k) => [k, bos()])), nota: { bas: bos(), melodi: bos() }, ses: Object.fromEntries(Object.keys(KANAL).map((k) => [k, k === 'hat' ? .6 : k === 'melodi' ? .55 : .8])) });
export const kopya = (p) => JSON.parse(JSON.stringify(p));
/** Adım -> saniye. Swing yalnızca aradaki (çift sıradaki) onaltılıkları geciktirir. */
export const zaman = (i, bpm, swing = 0) => { const s = 60 / bpm / 4; return i * s + (i % 2 ? s * swing / 100 * .66 : 0); };
const dizi = (...v) => { const a = bos(); for (const [i, g] of v) a[i - 1] = g; return a; }, her = (adim, g, bas = 1) => { const a = bos(); for (let i = bas - 1; i < N; i += adim) a[i] = g; return a; };

/** Tarzlar: her birinin hedef kalıbı. Ders bu hedeften adım adım kurulur. */
export const TARZ = {
  trap: { ad: 'Trap', bpm: 140, swing: 0, kick: dizi([1, 3], [7, 2], [11, 3]), snare: dizi([9, 3]), clap: dizi([9, 2]), hat: her(2, 2), susle: { hat: dizi([1, 3], [3, 1], [5, 2], [7, 1], [9, 3], [11, 1], [13, 2], [14, 1], [15, 2], [16, 1]) }, ohat: dizi([15, 1]), bas: dizi([1, 3], [7, 2], [11, 3]), nota: dizi([1, 0], [7, 0], [11, 3]), melodi: dizi([1, 2], [4, 1], [7, 2], [11, 1], [14, 1]), mnota: dizi([1, 3], [4, 2], [7, 1], [11, 2], [14, 0]), vurus: 'Trap’te snare üçüncü vuruşa (9. adım) düşer; beat ağır ve geniş hissettirir.' },
  boombap: { ad: 'Boom bap', bpm: 90, swing: 45, kick: dizi([1, 3], [4, 1], [11, 3]), snare: dizi([5, 3], [13, 3]), clap: bos(), hat: her(2, 2), susle: { hat: dizi([1, 3], [3, 1], [5, 2], [7, 1], [8, 1], [9, 3], [11, 1], [13, 2], [15, 1]) }, ohat: dizi([7, 1]), bas: dizi([1, 3], [4, 1], [11, 2]), nota: dizi([1, 0], [4, 0], [11, 1]), melodi: dizi([1, 2], [6, 1], [9, 2], [14, 1]), mnota: dizi([1, 4], [6, 3], [9, 2], [14, 1]), vurus: 'Snare ikinci ve dördüncü vuruşa (5 ve 13) düşer; kafa sallatan klasik his budur.' },
  drill: { ad: 'Drill', bpm: 142, swing: 0, kick: dizi([1, 3], [6, 2], [11, 3]), snare: dizi([9, 3], [15, 2]), clap: dizi([9, 1]), hat: dizi([1, 2], [4, 2], [7, 2], [9, 2], [12, 2], [15, 2]), susle: { hat: dizi([1, 3], [4, 2], [7, 2], [8, 1], [9, 3], [12, 2], [15, 2], [16, 1]) }, ohat: bos(), bas: dizi([1, 3], [6, 2], [11, 3], [14, 2]), nota: dizi([1, 0], [6, 3], [11, 1], [14, 5]), melodi: dizi([1, 2], [5, 1], [9, 2], [12, 1]), mnota: dizi([1, 5], [5, 4], [9, 3], [12, 2]), vurus: 'Drill’de snare 9’da ve bir de sona yakın 15’te gelir; o ikinci vuruş seni şaşırtır.' },
  house: { ad: 'House', bpm: 124, swing: 12, kick: her(4, 3), snare: bos(), clap: dizi([5, 3], [13, 3]), hat: her(2, 1), susle: { hat: dizi([1, 1], [3, 2], [4, 1], [5, 1], [7, 2], [9, 1], [11, 2], [12, 1], [13, 1], [15, 2]) }, ohat: dizi([3, 2], [7, 2], [11, 2], [15, 2]), bas: dizi([3, 2], [7, 2], [11, 2], [14, 2]), nota: dizi([3, 0], [7, 0], [11, 2], [14, 1]), melodi: dizi([1, 2], [4, 2], [7, 2], [11, 1]), mnota: dizi([1, 3], [4, 3], [7, 4], [11, 3]), vurus: 'House’ta clap her ikinci vuruşta kick’in üstüne biner; dans ettiren budur.' },
};
const dolu = (a) => a.map((v, i) => (v ? i : -1)).filter((i) => i >= 0), var_ = (p, k, h) => dolu(h).every((i) => p.kanal[k][i] > 0), koy = (p, k, h, n) => { p.kanal[k] = [...h]; if (n) p.nota[k] = [...n]; return p; };

/** Ders: her basamak {baslik, anlat, neden, hedef: {kanal: [adım]}, tamam(p), yap(p)} */
export function dersler(tarz) {
  const t = TARZ[tarz], vurus = dolu(t.snare).length ? 'snare' : 'clap', alkis = vurus === 'snare' && dolu(t.clap).length, liste = (a) => dolu(a).map((i) => i + 1).join(', ');
  return [
    { baslik: 'Tempo', anlat: `Tempoyu ${t.bpm} yap${t.swing ? ` ve swing’i ${t.swing} civarına getir` : ''}.`, neden: 'Tarzın hissi önce tempodan gelir; yanlış tempoda doğru vuruşlar bile yabancı durur.', hedef: {}, tamam: (p) => Math.abs(p.bpm - t.bpm) <= 4 && Math.abs(p.swing - t.swing) <= 15, yap: (p) => { p.bpm = t.bpm; p.swing = t.swing; } },
    { baslik: 'Kick', anlat: `Kick’i ${liste(t.kick)}. adımlara koy.`, neden: 'Kick beat’in iskeletidir. İlk adıma mutlaka koy; dinleyen “bir”in nerede olduğunu duymalı.', hedef: { kick: dolu(t.kick) }, tamam: (p) => var_(p, 'kick', t.kick), yap: (p) => koy(p, 'kick', t.kick) },
    { baslik: vurus === 'snare' ? 'Snare' : 'Clap', anlat: `${KANAL[vurus]}’${vurus === 'snare' ? 'i' : 'i'} ${liste(t[vurus])}. adıma koy${alkis ? `, üstüne ${liste(t.clap)}’a bir de clap ekle` : ''}.`, neden: t.vurus + (alkis ? ' İki sesi üst üste koymak vuruşu dolgunlaştırır.' : ''), hedef: { [vurus]: dolu(t[vurus]), ...(alkis ? { clap: dolu(t.clap) } : {}) }, tamam: (p) => var_(p, vurus, t[vurus]) && (!alkis || var_(p, 'clap', t.clap)), yap: (p) => { koy(p, vurus, t[vurus]); if (alkis) koy(p, 'clap', t.clap); } },
    { baslik: 'Hi-hat', anlat: `Hi-hat’i ${liste(t.hat)}. adımlara koy.`, neden: 'Hat, hareketi verir. Kick ile snare’in arasını doldurur ve tempoyu hissettirir.', hedef: { hat: dolu(t.hat) }, tamam: (p) => var_(p, 'hat', t.hat), yap: (p) => koy(p, 'hat', t.hat) },
    { baslik: 'Canlı hat', anlat: 'Hat vuruşlarının gücünü değiştir: aynı kutuya tekrar dokundukça orta, güçlü, hafif olur, sonra silinir. En az iki farklı güç kullan ve araya birkaç hafif vuruş ekle.', neden: 'Hepsi aynı güçte olursa makine gibi duyulur. Kaliteli beat’i ayıran en büyük farklardan biri budur.', hedef: { hat: dolu(t.susle.hat) }, tamam: (p) => new Set(p.kanal.hat.filter(Boolean)).size >= 2 && dolu(p.kanal.hat).length >= 5, yap: (p) => koy(p, 'hat', t.susle.hat) },
    { baslik: '808 bas', anlat: `808’i ${liste(t.bas)}. adımlara koy. Alttaki satırdan notasını değiştirebilirsin.`, neden: tarz === 'house' ? 'Burada bas kick’lerin arasına girer; ikisi çarpışmaz, beat zıplar.' : 'Bas kick’le aynı anda gelince tek ve daha büyük bir vuruş gibi duyulur.', hedef: { bas: dolu(t.bas) }, tamam: (p) => var_(p, 'bas', t.bas), yap: (p) => koy(p, 'bas', t.bas, t.nota) },
    { baslik: 'Yer aç', anlat: '“Kick gelince bası kıs” düğmesini aç. Sonra kapatıp açarak farkı dinle.', neden: 'Kick ile bas aynı alt sesleri paylaşır. Kick vururken bası bir an kısmak çamurlaşmayı önler; buna sidechain denir.', hedef: {}, tamam: (p) => p.yan, yap: (p) => { p.yan = true; } },
    { baslik: 'Melodi', anlat: `Melodiyi ${liste(t.melodi)}. adımlara koy, notalarını kulağına göre değiştir.`, neden: 'Notalar tek bir gamdan geliyor, o yüzden yanlış nota basamazsın. Az nota ve boşluk, dolu bir melodiden daha akılda kalır.', hedef: { melodi: dolu(t.melodi) }, tamam: (p) => dolu(p.kanal.melodi).length >= 3 && dolu(p.kanal.melodi).length <= 9, yap: (p) => koy(p, 'melodi', t.melodi, t.mnota) },
    { baslik: 'Denge', anlat: 'Ses düzeylerini ayarla: kick ve snare önde, hat onlardan belirgin kısık, melodi arkada kalsın.', neden: 'Her şey aynı seviyedeyse hiçbir şey öne çıkmaz. İyi mix önce doğru ses düzeyidir.', hedef: {}, tamam: (p) => p.ses.hat <= p.ses.kick - .15 && p.ses.melodi <= p.ses.kick - .1 && p.ses.kick <= .95, yap: (p) => Object.assign(p.ses, { kick: .85, snare: .8, clap: .6, hat: .45, ohat: .4, perc: .5, bas: .8, melodi: .5 }) },
  ];
}
/** Kalıba bakan ilk kulak: ölçülebilen eksikler, en önemlisi başta. Model gerekmez. */
export function analiz(p) {
  const n = (k) => dolu(p.kanal[k]).length, out = [], de = (baslik, neden, kanal) => out.push({ baslik, neden, kanal }), arka = [4, 12, 8].filter((i) => p.kanal.snare[i] || p.kanal.clap[i]).length, toplam = Object.keys(KANAL).reduce((a, k) => a + n(k), 0);
  if (!toplam) return [{ baslik: 'Boş', neden: 'Önce kick’i 1. adıma koyarak başla.', kanal: 'kick' }];
  if (!n('kick')) de('Kick yok', 'Beat’in iskeleti eksik; 1. adıma güçlü bir kick koy.', 'kick'); else if (!p.kanal.kick[0]) de('“Bir” kayıp', 'İlk adımda kick yok; dinleyen ölçünün başını bulamaz.', 'kick');
  if (n('kick') > 8) de('Kick çok kalabalık', `${n('kick')} kick var. Azaltınca kalanlar daha sert duyulur.`, 'kick');
  if (!arka) de('Karşı vuruş yok', 'Snare ya da clap’i 5 ve 13’e, trap yapıyorsan 9’a koy; kick’e cevap veren vuruş odur.', 'snare');
  if (n('hat') >= 6 && new Set(p.kanal.hat.filter(Boolean)).size === 1) de('Hat makine gibi', 'Bütün hat vuruşları aynı güçte. Birkaçını hafiflet, araya hafif vuruş koy.', 'hat');
  if (n('hat') >= 14) de('Hat nefes almıyor', 'Neredeyse her adım dolu. İki üç boşluk bırakmak ritmi zıplatır.', 'hat');
  if (n('bas') && n('kick') && dolu(p.kanal.bas).some((i) => p.kanal.kick[i]) && !p.yan) de('Kick ile bas çarpışıyor', 'Aynı anda geliyorlar. “Kick gelince bası kıs”ı aç, alt taraf netleşir.', 'bas');
  if (!n('bas') && n('kick') && arka) de('Altı boş', '808 eklersen beat bir anda büyür.', 'bas');
  if (n('melodi') > 10) de('Melodi çok dolu', `${n('melodi')} nota var. Yarıya indir; boşluk melodiyi akılda tutar.`, 'melodi');
  if (n('melodi') > 2 && new Set(dolu(p.kanal.melodi).map((i) => p.nota.melodi[i])).size === 1) de('Melodi tek nota', 'En az iki üç farklı nota kullan.', 'melodi');
  if (p.ses.hat >= p.ses.kick && n('hat')) de('Hat çok önde', 'Hat’in sesini kick’in altına indir; tiz sesler çabuk yorar.', 'hat');
  if (p.ses.melodi > p.ses.kick && n('melodi')) de('Melodi davulu bastırıyor', 'Melodiyi biraz kıs, vuruşlar öne çıksın.', 'melodi');
  return out.slice(0, 4);
}

// ---------- sesler ----------
const hz = (m) => 440 * 2 ** ((m - 69) / 12), zarf = (g, t, v, s) => { g.gain.setValueAtTime(Math.max(.0001, v), t); g.gain.exponentialRampToValueAtTime(.0001, t + s); };
const gurultu = (c) => (c._g ??= (() => { const b = c.createBuffer(1, c.sampleRate, c.sampleRate), d = b.getChannelData(0); let s = 7; for (let i = 0; i < d.length; i++) { s = (s * 16807) % 2147483647; d[i] = s / 1073741823.5 - 1; } return b; })());
/** Çıkış: davul ve bas ayrı yollardan birleşir, hafif sıkıştırılır; tepe taşmaz. */
export function masa(c) { const ana = c.createGain(), sik = c.createDynamicsCompressor(), son = c.createWaveShaper(), e = new Float32Array(1025); for (let i = 0; i < 1025; i++) { const x = i / 512 - 1; e[i] = Math.tanh(x * 1.25) / Math.tanh(1.25) * .97; } son.curve = e; Object.assign(sik.threshold, { value: -14 }); sik.ratio.value = 3; sik.attack.value = .008; sik.release.value = .12; ana.gain.value = .8; ana.connect(sik).connect(son).connect(c.destination); const bas = c.createGain(); bas.connect(ana); return { ana, bas }; }
export function cal(c, m, k, t, guc, { nota = 0, kok = 41, ses = .8, uzun = .5 } = {}) {
  const v = [0, .38, .68, 1][guc] * ses, cik = c.createGain(); cik.gain.value = 1; cik.connect(k === 'bas' ? m.bas : m.ana);
  const osc = (tip, f, f2, d, vol, s) => { const o = c.createOscillator(), g = c.createGain(); o.type = tip; o.frequency.setValueAtTime(f, t); if (f2) o.frequency.exponentialRampToValueAtTime(f2, t + d); zarf(g, t, vol, s); o.connect(g).connect(cik); o.start(t); o.stop(t + s + .05); return o; };
  const g = (tur, f, vol, s, gec = 0, q = .7) => { const b = c.createBufferSource(), z = c.createGain(), fl = c.createBiquadFilter(); b.buffer = gurultu(c); fl.type = tur; fl.frequency.value = f; fl.Q.value = q; zarf(z, t + gec, vol, s); b.connect(fl).connect(z).connect(cik); b.start(t + gec, (guc * .13 + f % 7 * .05) % .5); b.stop(t + gec + s + .05); };
  if (k === 'kick') { osc('sine', 165, 46, .085, v, .38); g('highpass', 2500, v * .22, .012); }
  if (k === 'snare') { osc('triangle', 215, 165, .06, v * .55, .13); g('highpass', 1700, v * .6, .19); }
  if (k === 'clap') for (const d of [0, .011, .023]) g('bandpass', 1500, v * .7, d === .023 ? .2 : .018, d, 1.1);
  if (k === 'hat') g('highpass', 8200, v * .42, .045);
  if (k === 'ohat') g('highpass', 7300, v * .36, .3);
  if (k === 'perc') osc('sine', 620, 390, .05, v * .5, .11);
  if (k === 'bas') { const f = hz(kok - 5 + GAM[nota]), o = osc('sine', f * 1.9, f, .035, v * .95, Math.max(.3, uzun)), h = c.createGain(); h.gain.value = 0; o.connect(h); osc('triangle', f * 2, 0, 0, v * .13, Math.max(.2, uzun * .6)); }
  if (k === 'melodi') { const f = hz(kok + 31 + GAM[nota]); osc('triangle', f, 0, 0, v * .34, .55); osc('sine', f * 2.003, 0, 0, v * .13, .38); osc('sine', f * .5, 0, 0, v * .1, .6); }
}
/** Bir ölçüyü t0'dan başlayarak sıraya koyar. from/to: hangi adımlar (canlı çalmada tek adım). */
export function olcu(c, m, p, t0, from = 0, to = N) {
  for (let i = from; i < to; i++) {
    const t = t0 + zaman(i, p.bpm, p.swing); if (p.yan && p.kanal.kick[i]) { const g = m.bas.gain; g.setValueAtTime(.18, t); g.linearRampToValueAtTime(1, t + .16); }
    for (const k of Object.keys(KANAL)) { const v = p.kanal[k][i]; if (!v || p.sus?.[k]) continue; let uzun = .5; if (k === 'bas') { let j = i + 1; while (j < N + i && !p.kanal.bas[j % N]) j++; uzun = Math.min(1.1, (j - i) * 60 / p.bpm / 4 * .95); } cal(c, m, k, t, v, { nota: notali(k) ? p.nota[k][i] : 0, kok: p.kok, ses: p.ses[k], uzun }); }
  }
}
/** Kalıbı ses dosyasına döker: tur kadar tekrar, sonda kuyruk. */
export async function dok(p, tur = 8, hizi = 44100) { const s = zaman(N, p.bpm), c = new OfflineAudioContext(2, Math.ceil((s * tur + 1.2) * hizi), hizi), m = masa(c); for (let i = 0; i < tur; i++) olcu(c, m, p, .02 + i * s); return c.startRendering(); }
export function wav(b) {
  const n = b.length, k = b.numberOfChannels, d = new DataView(new ArrayBuffer(44 + n * k * 2)), yaz = (o, s) => [...s].forEach((h, i) => d.setUint8(o + i, h.charCodeAt(0))); yaz(0, 'RIFF'); d.setUint32(4, 36 + n * k * 2, true); yaz(8, 'WAVEfmt '); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, k, true); d.setUint32(24, b.sampleRate, true); d.setUint32(28, b.sampleRate * k * 2, true); d.setUint16(32, k * 2, true); d.setUint16(34, 16, true); yaz(36, 'data'); d.setUint32(40, n * k * 2, true);
  const ch = Array.from({ length: k }, (_, i) => b.getChannelData(i)); for (let i = 0, o = 44; i < n; i++) for (let j = 0; j < k; j++, o += 2) d.setInt16(o, Math.max(-1, Math.min(1, ch[j][i])) * 32767, true); return new Blob([d], { type: 'audio/wav' });
}
