// Oyun aileleri: dizme (XOX, dörtle, gomoku), taş alma (nim), mangala. Hepsi aynı arayüz, tek yapay oyuncu, tek öğretmen.
// Arayüz: init() · moves(s) · play(s, m) -> yeni durum · over(s) -> null | {win: 0|1|-1(berabere)} · score(s) -> 0. oyuncu açısından
const WIN = 1e6;
export function mnk({ rows, cols, k, gravity = false }) {
  const dirs = [[0, 1], [1, 0], [1, 1], [1, -1]], lines = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) for (const [a, b] of dirs) { const er = r + a * (k - 1), ec = c + b * (k - 1); if (er < rows && ec >= 0 && ec < cols) lines.push(Array.from({ length: k }, (_, i) => (r + a * i) * cols + c + b * i)); }
  const at = Array.from({ length: rows * cols }, () => []); lines.forEach((l) => l.forEach((i) => at[i].push(l)));
  const drop = (b, c) => { for (let r = rows - 1; r >= 0; r--) if (!b[r * cols + c]) return r * cols + c; return -1; };
  return { rows, cols, k, gravity, init: () => ({ b: new Int8Array(rows * cols), turn: 0, last: -1 }),
    moves(s) {
      if (gravity) return Array.from({ length: cols }, (_, c) => drop(s.b, c)).filter((i) => i >= 0).sort((x, y) => Math.abs(x % cols - (cols - 1) / 2) - Math.abs(y % cols - (cols - 1) / 2));
      const free = []; let any = false;
      for (let i = 0; i < s.b.length; i++) if (!s.b[i]) free.push(i); else any = true;
      if (rows * cols <= 16) return free; if (!any) return [Math.floor(rows / 2) * cols + Math.floor(cols / 2)];
      const near = (i) => { const r = Math.floor(i / cols), c = i % cols; for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { const x = r + a, y = c + b; if (x >= 0 && y >= 0 && x < rows && y < cols && s.b[x * cols + y]) return true; } return false; };
      return free.filter(near);
    },
    legal(s, i) { return i >= 0 && i < s.b.length && !s.b[i] && (!gravity || drop(s.b, i % cols) === i); },
    play(s, i) { const b = s.b.slice(); b[i] = s.turn + 1; return { b, turn: 1 - s.turn, last: i }; },
    over(s) { if (s.last < 0) return null; const p = s.b[s.last], l = at[s.last].find((x) => x.every((i) => s.b[i] === p)); return l ? { win: p - 1, line: l } : s.b.every(Boolean) ? { win: -1 } : null; },
    score(s) { let v = 0; for (const l of lines) { let a = 0, b = 0; for (const i of l) { if (s.b[i] === 1) a++; else if (s.b[i] === 2) b++; } if (a && !b) v += 4 ** a; else if (b && !a) v -= 4 ** b; } return v; },
    label: (i) => (gravity ? `${i % cols + 1}. sütun` : `${Math.floor(i / cols) + 1}. satır ${i % cols + 1}. sütun`) };
}
export function nim({ piles, max = 0, misere = false }) {
  const g = { piles, max, misere, init: () => ({ p: [...piles], turn: 0 }),
    moves(s) { const m = []; s.p.forEach((n, i) => { for (let t = 1; t <= (max ? Math.min(max, n) : n); t++) m.push([i, t]); }); return m; },
    legal: (s, [i, t]) => t >= 1 && t <= s.p[i] && (!max || t <= max),
    play(s, [i, t]) { const p = [...s.p]; p[i] -= t; return { p, turn: 1 - s.turn }; },
    over: (s) => (s.p.some(Boolean) ? null : { win: misere ? s.turn : 1 - s.turn }),
    /** Kuram: sıradaki oyuncu kazanıyor mu? */
    good(p) { const r = p.map((n) => (max ? n % (max + 1) : n)), x = r.reduce((a, b) => a ^ b, 0); return misere && r.every((n) => n < 2) ? x === 0 : x !== 0; },
    score(s) { return (g.good(s.p) ? 1 : -1) * (s.turn ? -1 : 1) * 100; }, label: ([i, t]) => `${i + 1}. yığından ${t} taş` };
  return g;
}
export function mangala() {                            // Türk mangalası: 2×6 kuyu, 4'er taş. 0-5 ben, 6 hazinem, 7-12 rakip, 13 hazinesi
  const own = (t) => (t ? 7 : 0), home = (t) => (t ? 13 : 6), mine = (i, t) => i >= own(t) && i < own(t) + 6;
  return { init: () => ({ b: [4, 4, 4, 4, 4, 4, 0, 4, 4, 4, 4, 4, 4, 0], turn: 0 }), moves: (s) => [0, 1, 2, 3, 4, 5].map((i) => i + own(s.turn)).filter((i) => s.b[i]), legal: (s, i) => mine(i, s.turn) && s.b[i] > 0,
    play(s, i) {
      const b = [...s.b], t = s.turn; let n = b[i], p = i, note = ''; if (n === 1) b[i] = 0; else { b[i] = 1; n--; }             // tek taş yan kuyuya; çoksa biri yerinde kalır
      while (n > 0) { p = (p + 1) % 14; if (p === home(1 - t)) continue; b[p]++; n--; }
      let turn = 1 - t;
      if (p === home(t)) { turn = t; note = 'Son taş hazinene geldi: bir hamle daha.'; }
      else if (mine(p, 1 - t) && b[p] % 2 === 0) { note = `Son taş rakip kuyusunu çift yaptı: ${b[p]} taş kazandı.`; b[home(t)] += b[p]; b[p] = 0; }
      else if (mine(p, t) && b[p] === 1 && b[12 - p]) { note = `Son taş boş kuyuya geldi: karşısıyla ${b[12 - p] + 1} taş kazandı.`; b[home(t)] += b[12 - p] + 1; b[p] = b[12 - p] = 0; }
      for (const q of [0, 1]) if (b.slice(own(q), own(q) + 6).every((x) => !x)) { for (let j = own(1 - q); j < own(1 - q) + 6; j++) { b[home(q)] += b[j]; b[j] = 0; } break; }     // bölgesi biten, kalan taşları alır
      return { b, turn, note, last: p };
    },
    over: (s) => (s.b[6] + s.b[13] === 48 ? { win: s.b[6] === s.b[13] ? -1 : s.b[6] > s.b[13] ? 0 : 1 } : null), score: (s) => (s.b[6] - s.b[13]) * 10, label: (i) => `${(i % 7) + 1}. kuyu` };
}
class Stop extends Error {}
/** Bütün hamleleri puanlar (oynayan açısından). Derinlik artarak, süre dolana dek. */
export function rate(g, s, { depth = 6, ms = 400 } = {}) {
  const t0 = performance.now(), me = s.turn; let n = 0, best = g.moves(s).map((m) => ({ m, v: 0 }));
  const val = (q, d, a, b) => {
    if ((++n & 255) === 0 && performance.now() - t0 > ms) throw new Stop(); const o = g.over(q); if (o) return o.win < 0 ? 0 : (o.win === me ? 1 : -1) * (WIN + d); if (!d) return g.score(q) * (me ? -1 : 1);
    const max = q.turn === me; let r = max ? -Infinity : Infinity;
    for (const m of g.moves(q)) { const v = val(g.play(q, m), d - 1, a, b); if (max) { r = Math.max(r, v); a = Math.max(a, v); } else { r = Math.min(r, v); b = Math.min(b, v); } if (a >= b) break; } return r;
  };
  for (let d = 0; d < depth; d++) { try { best = best.map(({ m }) => ({ m, v: val(g.play(s, m), d, -Infinity, Infinity) })).sort((x, y) => y.v - x.v); } catch (e) { if (!(e instanceof Stop)) throw e; break; } if (Math.abs(best[0].v) >= WIN) break; }
  return best;
}
export const TIER = { kolay: { depth: 1, miss: .45 }, orta: { depth: 3, miss: .12 }, zor: { depth: 10, miss: 0, ms: 700 } };
export function pick(g, s, level, rnd = Math.random) { const L = TIER[level], r = rate(g, s, L), ok = rnd() < L.miss ? r : r.filter((x) => x.v === r[0].v); return ok[Math.floor(rnd() * ok.length)].m; }
/** Hamleden sonra: neden iyi ya da hata? */
export function teach(g, s, m) {
  const r = rate(g, s, { depth: 8, ms: 350 }), key = JSON.stringify(m), mine = r.find((x) => JSON.stringify(x.m) === key), best = r[0]; if (!mine || mine.v >= best.v) return { grade: 'iyi', text: best.v >= WIN ? 'Kazanan yoldasın.' : 'En iyi hamlelerden biri.' };
  const tip = `Daha iyisi: ${g.label(best.m)}.`;
  if (g.over(g.play(s, best.m))?.win === s.turn) return { grade: 'hata', best: best.m, text: `Hemen kazanabilirdin. ${tip}` };
  const after = g.play(s, m), threat = after.turn !== s.turn && g.moves(after).find((x) => g.over(g.play(after, x))?.win === after.turn);
  if (threat !== false && threat !== undefined) return { grade: 'hata', best: best.m, text: `Rakip şimdi ${g.label(threat)} oynayıp kazanabilir. ${tip}` };
  if (mine.v <= -WIN) return { grade: 'hata', best: best.m, text: `Bu hamle iyi oyuna karşı kaybettirir. ${tip}` };
  if (g.piles) { const m1 = g.max ? `Yığınları ${g.max + 1}’e böl, kalanlara bak: ` : ''; return { grade: 'hata', best: best.m, text: `${m1}rakibe dengeli yığın bırakmalısın (ikili sayı toplamı sıfır). ${tip}` }; }
  return { grade: best.v - mine.v > 40 ? 'zayıf' : 'olur', best: best.m, text: tip };
}
