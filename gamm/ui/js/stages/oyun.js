// Oyunlar: tek tahta alanı + öğretmen. Kural ve kazanan motordan gelir, modelden değil.
import { btn, el, seg } from '../dom.js';
import { Chess, PIECE, START, name } from '../games/chess.js';
import { mangala, mnk, nim, pick, teach } from '../games/family.js';

const LV = [['kolay', 'Başlangıç'], ['orta', 'Orta'], ['zor', 'Zor']], GLYPH = ' ♟♞♝♜♛♚', GRADE = { iyi: 'veri', olur: 'kullanici', zayıf: 'varsayim', hata: 'cikarim' };
const BUILT = { satranc: ['Satranç', 'Şahı mat et.'], mangala: ['Mangala', 'Hazinende rakipten çok taş topla. Çoksa bir taş yerinde kalır, kalanlar sağa dağıtılır; son taş hazinene gelirse bir daha oynarsın.'], xox: ['XOX', 'Üç işaretini yan yana, üst üste ya da çapraz diz.', () => mnk({ rows: 3, cols: 3, k: 3 })],
  dortle: ['Dörtle', 'Taş sütunun dibine düşer. Dört taşını ilk dizen kazanır.', () => mnk({ rows: 6, cols: 7, k: 4, gravity: true })], gomoku: ['Gomoku', 'Beş taşını ilk dizen kazanır.', () => mnk({ rows: 11, cols: 11, k: 5 })], nim: ['Nim', 'Sırayla tek yığından istediğin kadar taş al. Son taşı alan kazanır.', () => nim({ piles: [3, 4, 5] })] };
const mem = { level: 'orta', teacher: true, fen: null };

export default async function (root, ctx, arg) {
  document.body.classList.add('wide');
  const box = el('div.in'); root.append(el('div.sheet', {}, box)); let alive = true, stop = () => {};
  const worker = new Worker('js/games/chess-worker.js', { type: 'module' }), wait = new Map(); let n = 0;
  worker.onmessage = ({ data }) => { const w = wait.get(data.id); wait.delete(data.id); data.error ? w?.[1](new Error(data.error)) : w?.[0](data.ok); };
  const think = (m) => new Promise((ok, no) => { wait.set(++n, [ok, no]); worker.postMessage({ ...m, id: n }); });
  const run = (p) => p.catch((e) => alive && ctx.toast(e.message));

  function home() {
    stop(); const q = el('input.field', { placeholder: 'Başka bir oyun: tavla, dama, go…', 'aria-label': 'Öğrenmek istediğin oyun' });
    box.replaceChildren(el('h2', {}, 'Oyunlar'), el('p', {}, 'Oyna, takıldığında öğretmen hatanı açıklasın.'), ...Object.entries(BUILT).map(([k, [t, d]]) => el('div.item', {}, el('button.pick', { onclick: () => start(k) }, t, el('small', {}, d)))),
      el('h3', {}, 'Oyun öğretmeni'), el('form.row', { onsubmit: (e) => { e.preventDefault(); if (q.value.trim()) run(learn(q.value)); } }, q, el('button.btn', {}, 'Öğret')));
  }
  async function learn(t) {
    box.replaceChildren(el('h2', {}, t), el('p', {}, 'Kurallar hazırlanıyor…'));
    try { const g = await ctx.call('games.teach', { name: t }); if (!alive) return; if (g.builtin) return start(g.builtin);
      const about = [g.amac, el('span.tag.cikarim', {}, `Kurallar: ${ctx.provider(g.provider)} bilgisi, doğrulanmadı`)];
      if (g.tur === 'dizme') board(g.ad, about, mnk(g), g.kurallar); else if (g.tur === 'alma') board(g.ad, about, nim(g), g.kurallar); else lesson(g, about); } catch (e) { home(); throw e; }
  }
  const start = (k) => (k === 'satranc' ? chess() : board(BUILT[k][0], [BUILT[k][1]], k === 'mangala' ? mangala() : BUILT[k][2](), []));
  const top = (t, again) => el('div.row', { style: 'margin-bottom:8px' }, el('h2', { style: 'flex:1;margin:0' }, t), seg(LV, mem.level, (l) => { mem.level = l; again(); }), btn('Baştan', () => again(true), '.sm'), btn('Oyunlar', home, '.sm'));
  const note = (r) => (r ? el('p', { style: 'color:var(--text)', role: 'status' }, el(`span.tag.${GRADE[r.grade]}`, {}, { iyi: 'İyi', olur: 'Olur', zayıf: 'Zayıf', hata: 'Hata' }[r.grade]), ' ', r.text) : '');
  const rules = (l) => (l.length ? el('details', {}, el('summary', {}, 'Kurallar'), el('ul', {}, l.map((x) => el('li', {}, x)))) : '');
  const tick = (again) => el('div.check', {}, el('input', { type: 'checkbox', id: 'tch', checked: mem.teacher, onchange: (e) => { mem.teacher = e.target.checked; again(); } }), el('label', { htmlFor: 'tch' }, 'Öğretmen hamlelerimi değerlendirsin'));

  // ---------- satranç ----------
  function chess(fresh) {
    if (fresh) mem.fen = null; const g = new Chess(mem.fen || START), past = []; let sel = null, last = null, msg = null, busy = false, on = true, hint = null; stop = () => { on = false; };
    const grid = el('div.chess', { role: 'grid', 'aria-label': 'Satranç tahtası' }), info = el('div'), line = el('p');
    async function move(m) {
      const fen = g.fen(), s = g.san(m); past.push({ fen, keys: [...g.keys] }); g.play(m); last = m; sel = hint = null; busy = true; msg = null; line.textContent = `Sen: ${s}`; draw();
      if (mem.teacher) { msg = await think({ op: 'review', fen, move: { from: m.from, to: m.to, promo: m.promo } }); if (!on) return; draw(); }
      if (!g.over()) { const r = await think({ op: 'move', fen: g.fen(), level: mem.level }); if (!on) return; const x = g.legal().find((y) => y.from === r.from && y.to === r.to && y.promo === r.promo); line.textContent = `Sen: ${s} · GAMM: ${g.san(x)}`; g.play(x); last = x; }
      busy = false; mem.fen = g.over() ? null : g.fen(); draw();
    }
    function promote(ms) { info.replaceChildren(el('p', {}, 'Piyon ne olsun?'), el('div.row', {}, ms.map((m) => btn(PIECE[m.promo], () => run(move(m)))))); }
    function click(i) {
      if (busy || g.over() || g.s < 0) return; if (sel !== null) { const ms = g.legal().filter((m) => m.from === sel && m.to === i); if (ms.length > 1) return promote(ms); if (ms.length) return run(move(ms[0])); }
      sel = g.b[i] > 0 && sel !== i ? i : null; draw();
    }
    function draw() {
      const to = sel === null ? [] : g.legal().filter((m) => m.from === sel).map((m) => m.to), foc = document.activeElement?.dataset?.i;
      grid.replaceChildren(...Array.from({ length: 64 }, (_, q) => { const i = (q >> 3) * 16 + (q & 7), p = g.b[i]; return el(`button.sq${((q >> 3) + (q & 7)) % 2 ? '.dark' : ''}${i === sel ? '.sel' : ''}${to.includes(i) ? '.to' : ''}${last && (i === last.from || i === last.to) ? '.last' : ''}${hint && (i === hint.from || i === hint.to) ? '.hint' : ''}`, { type: 'button', 'data-i': i, 'aria-label': `${name(i)} ${p ? `${p > 0 ? 'beyaz' : 'siyah'} ${PIECE[Math.abs(p)]}` : 'boş'}`, onclick: () => click(i) }, p ? el(`span.${p > 0 ? 'w' : 'b'}`, {}, `${GLYPH[Math.abs(p)]}\uFE0E`) : ''); }));
      if (foc) grid.querySelector(`[data-i="${foc}"]`)?.focus();
      const o = g.over(); info.replaceChildren(...[o ? el('h3', {}, o.win > 0 ? `Kazandın: ${o.why}` : o.win < 0 ? `GAMM kazandı: ${o.why}` : `Berabere: ${o.why}`) : el('p', {}, busy ? 'Düşünüyor…' : g.check() ? 'Şah! Sıra sende.' : 'Sıra sende, beyazsın.'), note(msg),
        el('div.row', {}, btn('Geri al', () => { if (busy || !past.length) return; const q = past.pop(); g.load(q.fen); g.keys = q.keys; mem.fen = q.fen; last = sel = msg = hint = null; line.textContent = ''; draw(); }, '.sm'),
          btn('İpucu', () => run((async () => { if (busy || g.over()) return; busy = true; const r = await think({ op: 'move', fen: g.fen(), level: 'zor' }); if (!on) return; busy = false; hint = g.legal().find((y) => y.from === r.from && y.to === r.to); msg = { grade: 'olur', text: `${g.san(hint)} hamlesine bak: ${hint.cap ? 'taş kazandırıyor ya da takas ediyor' : hint.castle ? 'şahı güvene alıyor' : hint.p > 1 && hint.p < 4 ? 'taşını geliştiriyor' : 'konumu güçlendiriyor'}.` }; draw(); })()), '.sm'))].filter(Boolean));
    }
    box.replaceChildren(top('Satranç', chess), el('div.play', {}, grid, el('div', {}, info, line, tick(() => {})))); draw();
  }
  // ---------- dizme, alma, mangala ----------
  function board(title, about, g, list) {
    const again = () => board(title, about, g, list); let s = g.init(), msg = null, busy = false, on = true, sel = null; stop = () => { on = false; }; const area = el('div'), info = el('div');
    const who = (o) => (o.win < 0 ? 'Berabere' : o.win ? 'GAMM kazandı' : 'Kazandın');
    async function move(m) { if (busy || s.turn || g.over(s) || !g.legal(s, m)) return; msg = mem.teacher ? teach(g, s, m) : null; s = g.play(s, m); sel = null; busy = true; draw(); while (s.turn && !g.over(s)) { await new Promise((r) => setTimeout(r, 450)); if (!on) return; s = g.play(s, pick(g, s, mem.level)); draw(); } busy = false; draw(); }
    function draw() {
      const o = g.over(s);
      if (g.rows) area.replaceChildren(el('div.mnk', { style: `grid-template-columns:repeat(${g.cols},1fr);max-width:${Math.min(520, g.cols * 76)}px` }, Array.from(s.b, (v, i) => el(`button.cell${v === 1 ? '.me' : v ? '.it' : ''}${i === s.last ? '.last' : ''}${o?.line?.includes(i) ? '.win' : ''}`, { type: 'button', 'aria-label': `${g.label(i)}: ${v === 1 ? 'sen' : v ? 'GAMM' : 'boş'}`, onclick: () => run(move(g.gravity ? g.moves(s).find((x) => x % g.cols === i % g.cols) ?? -1 : i)) }))));
      else if (g.piles) area.replaceChildren(...s.p.map((c, i) => el('div.row', { style: 'min-height:46px' }, el('span', { style: 'width:74px' }, `${i + 1}. yığın`), ...Array.from({ length: c }, (_, j) => el(`button.stone${sel && sel[0] === i && j >= c - sel[1] ? '.sel' : ''}`, { type: 'button', 'aria-label': `${i + 1}. yığından ${c - j} taş seç`, onclick: () => { sel = [i, g.max ? Math.min(g.max, c - j) : c - j]; draw(); } })))), sel ? btn(`${sel[1]} taş al`, () => run(move(sel)), '.main') : el('p', {}, g.max ? `Bir seferde en çok ${g.max} taş.` : 'Alacağın taşa tıkla; sağındakiler de seçilir.'));
      else { const pit = (i) => el(`button.pit${i === s.last ? '.last' : ''}`, { type: 'button', disabled: i > 6, 'aria-label': `${i > 6 ? 'GAMM' : 'Sen'} ${g.label(i)}: ${s.b[i]} taş`, onclick: () => run(move(i)) }, String(s.b[i])); area.replaceChildren(el('div.mangala', {}, el('div.home', {}, el('small', {}, 'GAMM'), String(s.b[13])), el('div', {}, el('div.pits', {}, [12, 11, 10, 9, 8, 7].map(pit)), el('div.pits', {}, [0, 1, 2, 3, 4, 5].map(pit))), el('div.home', {}, el('small', {}, 'Sen'), String(s.b[6])))); }
      info.replaceChildren(...[o ? el('h3', {}, who(o)) : el('p', {}, busy ? 'GAMM oynuyor…' : 'Sıra sende.'), s.note ? el('p', {}, s.note) : '', note(msg)].filter(Boolean));
    }
    box.replaceChildren(top(title, again), el('p', {}, ...about.flatMap((a) => [a, ' '])), area, info, tick(() => {}), rules(list)); draw();
  }
  // ---------- ders + alıştırma ----------
  function lesson(g, about) {
    let k = 0; const quiz = el('div');
    const ask = () => { const q = g.alistirma[k]; if (!q) return quiz.replaceChildren(el('p', {}, g.alistirma.length ? 'Alıştırmalar bitti.' : 'Bu oyun için alıştırma gelmedi.')); const out = el('div');
      quiz.replaceChildren(el('p', { style: 'color:var(--text)' }, q.durum), el('div.row', {}, q.secenekler.map((s, i) => btn(s, () => { out.replaceChildren(note(i === q.dogru ? { grade: 'iyi', text: q.neden } : { grade: 'hata', text: `${q.hatalar[i > q.dogru && q.hatalar.length < q.secenekler.length ? i - 1 : i] || ''} Doğrusu: ${q.secenekler[q.dogru]}. ${q.neden}` }), btn('Sonraki', () => { k++; ask(); }, '.sm')); }))), out); };
    box.replaceChildren(el('div.row', {}, el('h2', { style: 'flex:1' }, g.ad), btn('Oyunlar', home, '.sm')), el('p', {}, ...about.flatMap((a) => [a, ' '])), el('ul', {}, g.kurallar.map((x) => el('li', {}, x))), g.ipuclari.length ? el('h3', {}, 'İpuçları') : '', el('ul', {}, g.ipuclari.map((x) => el('li', {}, x))), el('h3', {}, 'Alıştırma'), quiz); ask();
  }
  const show = (a) => (a?.name ? run(learn(a.name)) : home()); show(arg);
  const done = () => { alive = false; stop(); worker.terminate(); }; done.api = { show }; return done;
}
