import test from 'node:test';
import assert from 'node:assert/strict';
import { Chess, Search, choose, mateIn, review, sq, uci } from '../../gamm/ui/js/games/chess.js';
import { mangala, mnk, nim, pick, rate, teach } from '../../gamm/ui/js/games/family.js';

const PERFT = [['rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', [20, 400, 8902, 197281]], ['r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1', [48, 2039, 97862]],
  ['8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1', [14, 191, 2812, 43238]], ['r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1', [6, 264, 9467]], ['rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8', [44, 1486, 62379]]];
for (const [fen, want] of PERFT) test(`Satranç kuralları (perft): ${fen.slice(0, 30)}`, () => { const g = new Chess(fen); want.forEach((n, i) => assert.equal(g.perft(i + 1), n)); assert.equal(g.fen(), fen); });

const mv = (g, s) => g.legal().find((m) => uci(m).startsWith(s));
test('Satranç: mat, pat, tekrar, notasyon', () => {
  const g = new Chess(); for (const m of ['f2f3', 'e7e5', 'g2g4']) g.play(mv(g, m)); const q = mv(g, 'd8h4'); assert.equal(g.san(q), 'Vh4#'); g.play(q); assert.deepEqual(g.over(), { win: -1, why: 'şah mat' });
  assert.equal(new Chess('7k/5Q2/6K1/8/8/8/8/8 b - - 0 1').over().why, 'pat');
  const r = new Chess(); for (let i = 0; i < 2; i++) for (const m of ['g1f3', 'g8f6', 'f3g1', 'f6g8']) r.play(mv(r, m)); assert.equal(r.over().why, 'üç kez aynı konum');
  assert.equal(new Chess('8/8/8/8/8/k7/8/K1B5 w - - 0 1').over().why, 'yetersiz taş');
});
test('Satranç: motor iki hamlede matı ve bedava veziri bulur, tahtayı bozmaz', () => {
  const g = new Chess('6k1/5ppp/8/8/8/8/1r3PPP/3R2K1 w - - 0 1'), f = g.fen(); const r = new Search(g).run({ depth: 3, ms: 3000 }); assert.equal(uci(r.roots[0].m), 'd1d8'); assert.equal(mateIn(r.roots[0].v), 1); assert.equal(g.fen(), f);
  assert.equal(uci(choose(new Chess('4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1'), 'zor')), 'e4d5');
});
test('Satranç öğretmeni taş kaybını nedeniyle açıklar', () => {
  const g = new Chess('rnbqkbnr/ppp1pppp/8/3p4/8/2N5/PPPPPPPP/R1BQKBNR w KQkq - 0 1'), r = review(g, mv(g, 'c3e4'), 800); assert.equal(r.grade, 'hata'); assert.match(r.text, /dxe4.*at taşını alabilir/);
  assert.equal(review(new Chess('4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1'), mv(new Chess('4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1'), 'e4d5')).grade, 'iyi');
});
const duel = (g, a, b, rnd) => { let s = g.init(); for (let i = 0; i < 400; i++) { const o = g.over(s); if (o) return o.win; s = g.play(s, pick(g, s, s.turn ? b : a, rnd)); } throw new Error('oyun bitmedi'); };
let seed = 7; const rnd = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
test('XOX: zor kademe asla kaybetmez', () => { const g = mnk({ rows: 3, cols: 3, k: 3 }); assert.equal(duel(g, 'zor', 'zor', rnd), -1); for (let i = 0; i < 6; i++) assert.notEqual(duel(g, 'kolay', 'zor', rnd), 0); });
test('Dörtle: kazanma ve engelleme; öğretmen nedenini söyler', () => {
  const g = mnk({ rows: 6, cols: 7, k: 4, gravity: true }); let s = g.init(); for (const c of [0, 6, 0, 6, 0]) s = g.play(s, g.moves(s).find((i) => i % 7 === c));
  assert.equal(pick(g, s, 'zor', rnd) % 7, 0); const t = teach(g, s, g.moves(s).find((i) => i % 7 === 3)); assert.equal(t.grade, 'hata'); assert.match(t.text, /1\. sütun oynayıp kazanabilir/);
});
test('Nim kuramı kaba kuvvetle aynı', () => {
  for (const [max, misere] of [[0, false], [0, true], [3, false], [3, true], [2, true]]) { const memo = new Map(), g = nim({ piles: [1], max, misere });
    const win = (p) => { const k = [...p].sort().join(); if (memo.has(k)) return memo.get(k); let r; if (!p.some(Boolean)) r = misere; else r = g.moves({ p }).some((m) => !win(g.play({ p, turn: 0 }, m).p)); memo.set(k, r); return r; };
    for (let a = 0; a < 7; a++) for (let b = 0; b < 7; b++) for (let c = 0; c < 6; c++) if (a + b + c) assert.equal(g.good([a, b, c]), win([a, b, c]), `${[a, b, c]} max=${max} misere=${misere}`); }
});
test('Mangala: taş sayısı korunur, ek hamle, çift yapma, boş kuyu', () => {
  const g = mangala(); let s = g.play(g.init(), 2); assert.deepEqual(s.b, [4, 4, 1, 5, 5, 5, 0, 4, 4, 4, 4, 4, 4, 0]); 
  s = g.play({ b: [0, 0, 4, 1, 1, 1, 0, 4, 4, 4, 4, 4, 4, 17], turn: 0 }, 5); assert.equal(s.turn, 0); assert.equal(s.b[6], 1);
  s = g.play({ b: [0, 0, 0, 0, 1, 3, 0, 5, 3, 4, 4, 4, 4, 20], turn: 0 }, 5); assert.equal(s.b[6], 1 + 6 - 0); assert.equal(s.b[7], 0);
  s = g.play({ b: [1, 0, 0, 0, 1, 0, 10, 4, 4, 4, 4, 6, 4, 6], turn: 0 }, 0); assert.equal(s.b[6], 10 + 6 + 1);
  for (let i = 0; i < 12; i++) { let q = g.init(); while (!g.over(q)) { assert.equal(q.b.reduce((x, y) => x + y), 48); const m = g.moves(q); q = g.play(q, m[Math.floor(rnd() * m.length)]); } }
  let w = 0; for (let i = 0; i < 4; i++) w += duel(g, 'kolay', 'orta', rnd) === 1; assert.ok(w >= 3);
});
test('Büyük tahtada düşünme süresi sınırlı', () => { const g = mnk({ rows: 15, cols: 15, k: 5 }); let s = g.init(); for (let i = 0; i < 6; i++) s = g.play(s, g.moves(s)[0]); const t = performance.now(); rate(g, s, { depth: 10, ms: 300 }); assert.ok(performance.now() - t < 900); });
