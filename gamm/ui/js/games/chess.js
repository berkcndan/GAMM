// Satranç motoru (0x88). Kurallar perft sayılarıyla doğrulanır: tests/js/games.test.mjs
export const P = 1, N = 2, B = 3, R = 4, Q = 5, K = 6;
const VAL = [0, 100, 320, 330, 500, 900, 0], KN = [-33, -31, -18, -14, 14, 18, 31, 33], DI = [-17, -15, 15, 17], ST = [-16, -1, 1, 16], ALL = [...DI, ...ST];
export const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
export const sq = (s) => 'abcdefgh'.indexOf(s[0]) + 16 * (8 - +s[1]);
export const name = (i) => 'abcdefgh'[i & 7] + (8 - (i >> 4));
export const uci = (m) => name(m.from) + name(m.to) + (m.promo ? '  nbrq'[m.promo + 0] ?? '' : '').trim();
const TR = ['', '', 'A', 'F', 'K', 'V', 'Ş'];
export const PIECE = ['', 'piyon', 'at', 'fil', 'kale', 'vezir', 'şah'];

export class Chess {
  constructor(fen = START) { this.load(fen); }
  load(fen) {
    const [b, s, c, e, h, f] = fen.split(' '); this.b = new Int8Array(128); this.k = [0, 0]; let r = 0, x = 0;
    for (const ch of b) { if (ch === '/') { r++; x = 0; } else if (ch > '0' && ch < '9') x += +ch; else { const p = ' pnbrqk'.indexOf(ch.toLowerCase()), w = ch < 'a'; this.b[r * 16 + x] = w ? p : -p; if (p === K) this.k[w ? 0 : 1] = r * 16 + x; x++; } }
    this.s = s === 'w' ? 1 : -1; this.c = [...'KQkq'].reduce((a, q, i) => a | (c.includes(q) ? 1 << i : 0), 0); this.ep = e === '-' ? -1 : sq(e); this.half = +h || 0; this.full = +f || 1; this.h = []; this.keys = [this.key()];
  }
  key() { return `${this.b.join('')}${this.s}${this.c}${this.ep}`; }
  fen() { let o = ''; for (let r = 0; r < 8; r++) { let n = 0; for (let x = 0; x < 8; x++) { const p = this.b[r * 16 + x]; if (!p) { n++; continue; } if (n) { o += n; n = 0; } const c = ' pnbrqk'[Math.abs(p)]; o += p > 0 ? c.toUpperCase() : c; } if (n) o += n; if (r < 7) o += '/'; } return `${o} ${this.s > 0 ? 'w' : 'b'} ${[...'KQkq'].filter((_, i) => this.c & 1 << i).join('') || '-'} ${this.ep < 0 ? '-' : name(this.ep)} ${this.half} ${this.full}`; }
  /** t karesine `by` tarafı vuruyor mu? */
  hit(t, by) {
    const b = this.b;
    for (const d of [15, 17]) { const f = t + d * by; if (!(f & 0x88) && b[f] === P * by) return true; }
    for (const d of KN) if (!((t + d) & 0x88) && b[t + d] === N * by) return true;
    for (const d of ALL) { let f = t + d, n = 1; const diag = DI.includes(d); while (!(f & 0x88)) { const p = b[f] * by; if (b[f]) { if (p === Q || p === (diag ? B : R) || (n === 1 && p === K)) return true; break; } f += d; n++; } }
    return false;
  }
  check(s = this.s) { return this.hit(this.k[s > 0 ? 0 : 1], -s); }
  pseudo(caps = false) {
    const m = [], b = this.b, s = this.s;
    const add = (from, to, x = {}) => m.push({ from, to, p: Math.abs(b[from]), cap: Math.abs(b[to]), ...x });
    for (let i = 0; i < 120; i++) {
      if (i & 0x88) { i += 7; continue; } const p = b[i] * s; if (p <= 0) continue;
      if (p === P) {
        const f = -16 * s, last = s > 0 ? 0 : 7, put = (to, x) => { if (to >> 4 === last) for (const promo of [Q, R, B, N]) add(i, to, { ...x, promo }); else add(i, to, x); };
        if (!b[i + f] && (!caps || (i + f) >> 4 === last)) { put(i + f); if (!caps && i >> 4 === (s > 0 ? 6 : 1) && !b[i + 2 * f]) add(i, i + 2 * f, { dbl: true }); }
        for (const d of [f - 1, f + 1]) { const t = i + d; if (t & 0x88) continue; if (b[t] * s < 0) put(t); else if (t === this.ep) add(i, t, { cap: P, ep: true }); }
      } else {
        const slide = p !== N && p !== K;
        for (const d of p === N ? KN : p === B ? DI : p === R ? ST : ALL) { let t = i + d; while (!(t & 0x88)) { if (b[t]) { if (b[t] * s < 0) add(i, t); break; } if (!caps) add(i, t); if (!slide) break; t += d; } }
        if (p === K && !caps && this.c & (s > 0 ? 3 : 12) && !this.hit(i, -s)) {
          const [k, q] = s > 0 ? [1, 2] : [4, 8];
          if (this.c & k && !b[i + 1] && !b[i + 2] && !this.hit(i + 1, -s)) add(i, i + 2, { castle: 1 });
          if (this.c & q && !b[i - 1] && !b[i - 2] && !b[i - 3] && !this.hit(i - 1, -s)) add(i, i - 2, { castle: -1 });
        }
      }
    }
    return m;
  }
  make(m) {
    const b = this.b, s = this.s, w = s > 0 ? 0 : 1; this.h.push([m, b[m.to], this.c, this.ep, this.half]);
    b[m.to] = m.promo ? m.promo * s : b[m.from]; b[m.from] = 0; if (m.ep) b[m.to + 16 * s] = 0;
    if (m.castle) { const r = m.castle > 0 ? m.to + 1 : m.to - 2; b[m.to - m.castle] = b[r]; b[r] = 0; }
    if (m.p === K) { this.k[w] = m.to; this.c &= w ? 3 : 12; }
    for (const [q, f] of [[119, 1], [112, 2], [7, 4], [0, 8]]) if (m.from === q || m.to === q) this.c &= ~f;
    this.ep = m.dbl ? (m.from + m.to) / 2 : -1; this.half = m.p === P || m.cap ? 0 : this.half + 1; if (s < 0) this.full++; this.s = -s;
  }
  undo() {
    const [m, cap, c, ep, half] = this.h.pop(), b = this.b; this.s = -this.s; const s = this.s;
    b[m.from] = m.promo ? P * s : b[m.to]; b[m.to] = cap; if (m.ep) b[m.to + 16 * s] = -P * s;
    if (m.castle) { const r = m.castle > 0 ? m.to + 1 : m.to - 2; b[r] = b[m.to - m.castle]; b[m.to - m.castle] = 0; }
    if (m.p === K) this.k[s > 0 ? 0 : 1] = m.from; this.c = c; this.ep = ep; this.half = half; if (s < 0) this.full--;
  }
  legal(caps) { return this.pseudo(caps).filter((m) => { this.make(m); const ok = !this.check(-this.s); this.undo(); return ok; }); }
  /** Oyuncu hamlesi (tekrar sayımı için anahtar tutar). */
  play(m) { this.make(m); this.keys.push(this.key()); }
  over() {
    if (!this.legal().length) return this.check() ? { win: -this.s, why: 'şah mat' } : { win: 0, why: 'pat' };
    if (this.half >= 100) return { win: 0, why: 'elli hamle kuralı' };
    const k = this.keys.at(-1); if (this.keys.filter((x) => x === k).length >= 3) return { win: 0, why: 'üç kez aynı konum' };
    const rest = [...this.b].map(Math.abs).filter((p) => p && p !== K); if (!rest.length || (rest.length === 1 && (rest[0] === N || rest[0] === B))) return { win: 0, why: 'yetersiz taş' };
    return null;
  }
  san(m) {
    if (m.castle) return m.castle > 0 ? 'O-O' : 'O-O-O';
    const twin = m.p === P ? [] : this.legal().filter((x) => x.p === m.p && x.to === m.to && x.from !== m.from), f = name(m.from);
    const dis = !twin.length ? '' : twin.every((x) => (x.from & 7) !== (m.from & 7)) ? f[0] : twin.every((x) => x.from >> 4 !== m.from >> 4) ? f[1] : f;
    this.make(m); const ck = this.check() ? (this.legal().length ? '+' : '#') : ''; this.undo();
    return `${TR[m.p]}${m.p === P && m.cap ? f[0] : dis}${m.cap ? 'x' : ''}${name(m.to)}${m.promo ? `=${TR[m.promo]}` : ''}${ck}`;
  }
  perft(d) { if (!d) return 1; let n = 0; for (const m of this.pseudo()) { this.make(m); if (!this.check(-this.s)) n += this.perft(d - 1); this.undo(); } return n; }
}

// ---------- değerlendirme ve arama ----------
const mid = (i) => 3.5 - Math.max(Math.abs((i & 7) - 3.5), Math.abs((i >> 4) - 3.5));
export function evaluate(g) {
  let v = 0, heavy = 0; const files = [new Int8Array(8), new Int8Array(8)], bis = [0, 0];
  for (let i = 0; i < 120; i++) { if (i & 0x88) { i += 7; continue; } const a = Math.abs(g.b[i]); if (a > P && a < K) heavy += VAL[a]; if (a === P) files[g.b[i] > 0 ? 0 : 1][i & 7]++; if (a === B) bis[g.b[i] > 0 ? 0 : 1]++; }
  const end = heavy < 2600;
  for (let i = 0; i < 120; i++) {
    if (i & 0x88) { i += 7; continue; } const p = g.b[i]; if (!p) continue;
    const s = p > 0 ? 1 : -1, a = p * s, rank = s > 0 ? 7 - (i >> 4) : i >> 4, c = mid(i); let x = VAL[a];
    if (a === P) { x += rank * (end ? 12 : 5) + (c > 2 ? 14 : 0); const f = files[s > 0 ? 0 : 1]; if (f[i & 7] > 1) x -= 10; if (!(f[(i & 7) - 1] || f[(i & 7) + 1])) x -= 9; }
    else if (a === N) x += c * 11 - (rank === 0 ? 14 : 0); else if (a === B) x += c * 6 - (rank === 0 ? 11 : 0);
    else if (a === R) x += (rank === 6 ? 18 : 0) + (files[s > 0 ? 0 : 1][i & 7] ? 0 : 14); else if (a === Q) x += c * 2; else x += end ? c * 14 : rank === 0 && ((i & 7) > 5 || (i & 7) < 3) ? 28 : -rank * 16;
    v += s * x;
  }
  return (v + (bis[0] > 1 ? 30 : 0) - (bis[1] > 1 ? 30 : 0)) * g.s;
}
const MATE = 30000;
class Stop extends Error {}
export class Search {
  constructor(g) { this.g = g; }
  order(ms, first) { for (const m of ms) m.o = (first && m.from === first.from && m.to === first.to && m.promo === first.promo ? 1e6 : 0) + (m.cap ? 10 * VAL[m.cap] - VAL[m.p] / 10 + 1000 : 0) + (m.promo ? VAL[m.promo] : 0) + mid(m.to); return ms.sort((a, b) => b.o - a.o); }
  tick() { if ((++this.n & 1023) === 0 && performance.now() > this.end) throw new Stop(); }
  quiet(a, b, d = 0) {
    this.tick(); const g = this.g, e = evaluate(g); if (e >= b) return e; if (e > a) a = e; if (d > 8) return a;
    for (const m of this.order(g.pseudo(true))) { if (e + VAL[m.cap] + (m.promo ? 800 : 0) + 150 < a) continue; g.make(m); if (g.check(-g.s)) { g.undo(); continue; } let v; try { v = -this.quiet(-b, -a, d + 1); } finally { g.undo(); } if (v >= b) return v; if (v > a) a = v; }
    return a;
  }
  go(d, a, b, ply) {
    const g = this.g; this.pv[ply] = []; if (g.half >= 100) return 0;
    const ck = g.check(); if (ck) d++; if (d <= 0) return this.quiet(a, b); this.tick();
    let any = false, best = -MATE * 2;
    for (const m of this.order(g.pseudo(), this.last?.[ply])) {
      g.make(m); if (g.check(-g.s)) { g.undo(); continue; }
      let v; try { v = any && d > 1 ? -this.go(d - 1, -a - 1, -a, ply + 1) : -this.go(d - 1, -b, -a, ply + 1); if (any && d > 1 && v > a && v < b) v = -this.go(d - 1, -b, -a, ply + 1); } finally { g.undo(); }
      any = true; if (v > best) { best = v; if (v > a) { a = v; this.pv[ply] = [m, ...(this.pv[ply + 1] || [])]; } } if (a >= b) break;
    }
    return any ? best : ck ? ply - MATE : 0;
  }
  /** Kök hamlelerin hepsine puan verir. ms ya da depth biterse durur; son tam derinlik geçerlidir. */
  run({ ms = 500, depth = 20 } = {}) {
    const g = this.g; this.n = 0; let roots = g.legal().map((m) => ({ m, v: 0, pv: [m] })), done = 0; const t0 = performance.now();
    if (!roots.length) return { depth: 0, roots }; this.last = null;
    for (let d = 1; d <= depth; d++) {
      this.end = d === 1 ? Infinity : t0 + ms; const next = [];
      try { for (const r of roots) { this.pv = []; this.last = [null, ...r.pv.slice(1)]; g.make(r.m); let v; try { v = -this.go(d - 1, -MATE * 2, MATE * 2, 1); } finally { g.undo(); } next.push({ m: r.m, v, pv: [r.m, ...(this.pv[1] || [])] }); } } catch (e) { if (!(e instanceof Stop)) throw e; break; }
      roots = next.sort((x, y) => y.v - x.v); done = d; if (Math.abs(roots[0].v) > MATE - 100 || performance.now() - t0 > ms * .6) break;
    }
    return { depth: done, roots };
  }
}
export const mateIn = (v) => (Math.abs(v) > MATE - 200 ? Math.ceil((MATE - Math.abs(v)) / 2) * Math.sign(v) : 0);
export const LEVELS = { kolay: { depth: 1, ms: 150, slack: 140, miss: .3 }, orta: { depth: 3, ms: 500, slack: 35, miss: .04 }, zor: { depth: 12, ms: 1600, slack: 0, miss: 0 } };
/** Kademe: kolay sığ düşünür ve bazen görmez; zor her zaman bulduğu en iyiyi oynar. */
export function choose(g, level, rnd = Math.random) {
  const L = LEVELS[level], { roots } = new Search(g).run(L); if (!roots.length) return null;
  if (rnd() < L.miss) return roots[Math.floor(rnd() * roots.length)].m;
  const ok = roots.filter((r) => r.v >= roots[0].v - L.slack); return ok[Math.floor(rnd() * ok.length)].m;
}
/** Öğretmen: hamleyi en iyisiyle karşılaştırır ve farkın nedenini tahtadan söyler. */
export function review(g, m, ms = 450) {
  const same = (x) => x.from === m.from && x.to === m.to && x.promo === m.promo, { roots } = new Search(g).run({ ms, depth: 5 }), best = roots[0], mine = roots.find((r) => same(r.m)), loss = Math.max(0, Math.min(2000, best.v - mine.v));
  const grade = loss < 25 ? 'iyi' : loss < 80 ? 'olur' : loss < 220 ? 'zayıf' : 'hata', out = [], bm = mateIn(best.v), mm = mateIn(mine.v), bestName = g.san(best.m);
  const reply = mine.pv[1];
  if (mm > 0 && grade === 'iyi') out.push(`${mm} hamlede mat yolundasın.`);
  else if (bm > 0 && mm <= 0) out.push(`${bestName} ile ${bm} hamlede mat vardı.`);
  else if (mm < 0 && bm >= 0) out.push(`Bu hamleden sonra rakip ${-mm} hamlede mat edebilir.`);
  if (grade !== 'iyi') {
    if (reply?.cap && loss >= 80) { g.make(m); out.push(`Rakip ${g.san(reply)} oynayıp ${name(reply.to)} karesindeki ${PIECE[reply.cap === K ? 0 : reply.cap]} taşını alabilir${g.hit(reply.to, -g.s) ? '; geri alsan da takas senin zararına' : ', karşılığında bir şey alamıyorsun'}.`); g.undo(); }
    if (best.m.cap && !(m.cap && m.to === best.m.to)) out.push(`${bestName} ile ${PIECE[best.m.cap]} alabilirdin.`);
    if (g.hit(best.m.from, -g.s) && best.m.from !== m.from && best.m.p > P) out.push(`${name(best.m.from)} karesindeki ${PIECE[best.m.p]} tehdit altındaydı.`);
    if (!out.length) { const c = mid(best.m.to) - mid(m.to); out.push(m.p === K && !m.castle && g.full < 15 ? 'Şahı erken oynatmak onu açıkta bırakır; rok yapmayı düşün.' : m.p === Q && g.full < 8 ? 'Veziri erken çıkarınca rakip ona saldırarak zaman kazanır.' : c > 0 && best.m.p < R ? 'Taşı merkeze yakın oynamak daha çok kareyi denetler.' : 'Konumun biraz gevşedi; fark küçük.'); }
    if (!out.some((x) => x.includes(bestName))) out.push(`Daha iyisi: ${bestName}.`);
  }
  return { grade, loss, best: best.m, bestName, text: out.join(' ') };
}
