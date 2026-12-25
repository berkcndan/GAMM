// 360° tarama: sabit kameranın önünde bir tam tur dönen nesnenin siluetlerinden 3B gövde (görsel kabuk) çıkarır. Tarayıcısız test edilir.
// Yöntem gereği dışarıdan görünmeyen çukurlar (bardağın içi gibi) dolu çıkar; ölçü gerçek boyut değildir.
export const W = 320;

/** Arka plandan farklı pikseller -> en büyük parça. Küçük delikler gürültüdür, kapanır; büyük delik (kupa kulpu) kalır. Işık değişimi kenar piksellerinden bulunup düzeltilir. */
export function silhouette(rgb, bg, w, h, sens = 1) {
  const n = w * h, m = new Uint8Array(n), r = []; for (let i = 0; i < n; i++) { const x = i % w, y = i / w | 0; if (x < 6 || x >= w - 6 || y < 5) { const b = bg[i * 4] + bg[i * 4 + 1] + bg[i * 4 + 2]; if (b > 60) r.push((rgb[i * 4] + rgb[i * 4 + 1] + rgb[i * 4 + 2]) / b); } }
  r.sort((a, b) => a - b); const gain = r.length > 40 ? Math.max(.7, Math.min(1.4, r[r.length >> 1])) : 1;
  for (let i = 0; i < n; i++) {
    const k = i * 4, a = [0, 1, 2].map((c) => bg[k + c] * gain), d = [0, 1, 2].map((c) => rgb[k + c] - a[c]), la = a[0] + a[1] + a[2] + 30, lb = rgb[k] + rgb[k + 1] + rgb[k + 2] + 30, q = lb / la;
    const renk = [0, 1, 2].reduce((s, c) => s + Math.abs(rgb[k + c] / lb - a[c] / la), 0), fark = Math.abs(d[0]) + Math.abs(d[1]) + Math.abs(d[2]), golge = q > .55 && q < 1 && renk < .05;      // gölge: aynı renk, biraz koyu
    m[i] = fark * sens > 54 && !golge ? 1 : 0;
  }
  const er = (s, v) => { const o = new Uint8Array(n); for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x, t = s[i] + s[i - 1] + s[i + 1] + s[i - w] + s[i + w]; o[i] = v ? (t > 0 ? 1 : 0) : t === 5 ? 1 : 0; } return o; };
  const a = er(er(er(er(m, 1), 1), 0), 0), b = er(er(a, 0), 1), lab = new Int32Array(n), st = new Int32Array(n); let best = 0, size = 0, id = 0;      // kapat, sonra aç
  for (let s = 0; s < n; s++) { if (!b[s] || lab[s]) continue; id++; let top = 0, c = 0; st[top++] = s; lab[s] = id; while (top) { const i = st[--top], x = i % w; c++; for (const j of [x ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) if (j >= 0 && j < n && b[j] && !lab[j]) { lab[j] = id; st[top++] = j; } } if (c > size) { size = c; best = id; } }
  const out = new Uint8Array(n); if (size < 60) return { mask: out, size: 0, box: null };
  const dis = new Uint8Array(n); let top = 0; for (let i = 0; i < n; i++) { const x = i % w; if ((x === 0 || x === w - 1 || i < w || i >= n - w) && lab[i] !== best) { dis[i] = 1; st[top++] = i; } }
  while (top) { const i = st[--top], x = i % w; for (const j of [x ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) if (j >= 0 && j < n && !dis[j] && lab[j] !== best) { dis[j] = 1; st[top++] = j; } }
  const hole = Math.max(40, size * .012); for (let s = 0; s < n; s++) { if (dis[s] || lab[s] === best) continue; const q = [s]; dis[s] = 2; for (let k = 0; k < q.length; k++) { const i = q[k], x = i % w; for (const j of [x ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) if (j >= 0 && j < n && !dis[j] && lab[j] !== best) { dis[j] = 2; q.push(j); } } if (q.length < hole) for (const i of q) { dis[i] = 0; lab[i] = best; } }
  let x0 = w, x1 = 0, y0 = h, y1 = 0, c = 0; for (let i = 0; i < n; i++) if (!dis[i]) { out[i] = 1; c++; const x = i % w, y = i / w | 0; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  return { mask: out, size: c, box: [x0, y0, x1, y1] };
}
const gray = (f, i) => f.rgb[i * 4] + f.rgb[i * 4 + 1] + f.rgb[i * 4 + 2];
/** Tur kaç karede tamamlandı? İlk kareye en çok benzeyen geç kare; nesne her yönden aynıysa hepsi. */
export function period(fr, w) {
  const step = 3, d = (a, b) => { let s = 0, c = 0; for (let i = 0; i < a.mask.length; i += step) if (a.mask[i] || b.mask[i]) { c++; s += a.mask[i] && b.mask[i] ? Math.min(200, Math.abs(gray(a, i) - gray(b, i))) : 200; } return c ? s / c : 0; };
  const e = fr.map((f, i) => (i ? d(fr[0], f) : 0)), from = Math.floor(fr.length * .62), tail = e.slice(from), lo = Math.min(...tail), hi = Math.max(...e);
  return hi - lo > 14 && lo < hi * .6 ? from + tail.indexOf(lo) : fr.length;
}
/** Ön yüz görüntüde ne yöne akıyor? +1 sağa, -1 sola. Desensiz nesnede 0. */
export function direction(fr, w) {
  let vote = 0, all = 0; const D = 7;
  for (let k = 0; k + 1 < fr.length; k++) {
    const a = fr[k], b = fr[k + 1], [x0, y0, x1, y1] = a.box, cx = (x0 + x1) >> 1, rx = Math.max(4, (x1 - x0) * .22 | 0), e = [];
    for (let s = -D; s <= D; s++) { let q = 0; for (let y = y0 + 2; y < y1 - 1; y += 2) for (let x = cx - rx; x <= cx + rx; x += 2) { const j = y * w + Math.max(0, Math.min(w - 1, x + s)); q += Math.abs(gray(a, y * w + x) - gray(b, j)); } e.push(q); }
    const lo = Math.min(...e), i = e.indexOf(lo) - D, gap = 1 - lo / (e[D] || 1); if (i && gap > .06) { vote += Math.sign(i) * gap; all += gap; }
  }
  return all && Math.abs(vote) / all > .25 ? Math.sign(vote) : 0;
}
/** Kareler (bir tam tur, eşit aralık) -> {pos, col, idx}. Boy 2 birime ölçeklenir, taban y=0. */
export function rebuild(frames, w, h, { n = 84, dir = 0 } = {}) {
  let fr = frames.filter((f) => f.box); if (fr.length < 12) throw new Error('Nesne karelerin çoğunda seçilemedi.');
  const P = period(fr, w); fr = fr.slice(0, P); const N = fr.length, yon = dir || direction(fr, w) || 1, half = N / 2;
  let ax = 0; for (let i = 0; i < N; i++) ax += (fr[i].box[0] + fr[Math.round(i + half) % N].box[2]) / 2; ax /= N;      // dönme ekseni: karşılıklı kenarların ortası
  const med = (a) => a.sort((p, q) => p - q)[a.length >> 1], y0 = med(fr.map((f) => f.box[1])) - 1, y1 = med(fr.map((f) => f.box[3])) + 1, rad = Math.max(...fr.map((f) => Math.max(ax - f.box[0], f.box[2] - ax)).sort((a, b) => a - b).slice(0, Math.ceil(N * .9))) + 2;
  const C = fr.map((_, i) => Math.cos(i / N * 2 * Math.PI)), S = fr.map((_, i) => Math.sin(i / N * 2 * Math.PI) * yon), vm = (y0 + y1) / 2, miss = Math.floor(N * .03);
  // Kamera: odak F (piksel) ve aşağı bakış açısı bilinmez; siluetleri en iyi örten değerler denenerek bulunur.
  const cam = (F, eg, ax) => { const ce = Math.cos(eg), se = Math.sin(eg); return (X, Y, Z, q, o) => { const d = Z * C[q] - X * S[q], k = F / (F - d * ce - Y * se); o[0] = Math.round(w / 2 + (X * C[q] + Z * S[q] + ax - w / 2) * k); o[1] = Math.round(h / 2 - (Y * ce - d * se + h / 2 - vm) * k); }; };
  function carve(P, n, eg) {
    const hh = (y1 - y0) / Math.cos(eg) * 1.04 + (eg ? rad * .5 : 0), s = Math.max(hh, 2 * rad) / (n - 4), nx = Math.ceil(2 * rad / s) + 4, ny = Math.ceil(hh / s) + 4, g = new Float32Array(nx * ny * nx), o = [0, 0];
    for (let z = 2; z < nx - 2; z++) for (let y = 2; y < ny - 2; y++) for (let x = 2; x < nx - 2; x++) { const X = (x - nx / 2 + .5) * s, Y = (y - ny / 2 + .5) * s, Z = (z - nx / 2 + .5) * s; let bad = 0; for (let i = 0; i < N && bad <= miss; i++) { P(X, Y, Z, i, o); if (o[0] < 0 || o[0] >= w || o[1] < 0 || o[1] >= h || !fr[i].mask[o[1] * w + o[0]]) bad++; } if (bad <= miss) g[(z * ny + y) * nx + x] = 1; }
    return { g, s, nx, ny };
  }
  function cover(P, eg) {      // gövde geri izdüşürülünce siluetlerin ne kadarını dolduruyor?
    const { g, s, nx, ny } = carve(P, 40, eg), b = Math.max(2, Math.ceil(s * 1.25)), bw = Math.ceil(w / b), o = [0, 0]; let hit = 0, all = 0;
    for (let q = 0; q < N; q += 3) { const m = new Uint8Array(bw * Math.ceil(h / b)); for (let i = 0; i < g.length; i++) if (g[i]) { P((i % nx - nx / 2 + .5) * s, ((i / nx | 0) % ny - ny / 2 + .5) * s, ((i / nx / ny | 0) - nx / 2 + .5) * s, q, o); if (o[0] >= 0 && o[0] < w && o[1] >= 0 && o[1] < h) m[(o[1] / b | 0) * bw + (o[0] / b | 0)] = 1; } for (let v = 0; v < h; v += 2) for (let u = 0; u < w; u += 2) if (fr[q].mask[v * w + u]) { all++; hit += m[(v / b | 0) * bw + (u / b | 0)]; } }
    return hit / all;
  }
  let best = { q: -1 }; const dene = (F, eg, a) => { const q = cover(cam(F, eg, a), eg) - (F < 1e6 ? .002 : 0) - (eg ? .002 : 0); if (q > best.q) best = { q, F, eg, a }; };
  for (const F of [1e7, 1.5 * w, 1.05 * w, .8 * w, .65 * w]) for (const eg of [0, .12, .24, .4]) dene(F, eg, ax);
  const b0 = best; for (const F of b0.F > 1e6 ? [b0.F] : [b0.F * .85, b0.F, b0.F * 1.18]) for (const eg of [Math.max(0, b0.eg - .06), b0.eg, b0.eg + .06]) for (const a of [-1.5, 0, 1.5]) dene(F, eg, ax + a);
  const P3 = cam(best.F, best.eg, best.a), { g, s, nx, ny } = carve(P3, n, best.eg), o = [0, 0];
  const f = blur(blur(g, nx, ny), nx, ny), m = nets(f, nx, ny, .5); if (m.idx.length < 60) throw new Error('Siluetler birbirini tutmadı: arka planı ve kamerayı oynatmadan yeniden dene.');
  // renk: noktayı en dik gören karelerin ortalaması
  const V = m.pos.length / 3, col = new Uint8Array(V * 3), nor = normals(m), pos = new Float32Array(V * 3); let lo = 1e9, hi = -1e9; for (let i = 1; i < m.pos.length; i += 3) { lo = Math.min(lo, m.pos[i]); hi = Math.max(hi, m.pos[i]); }
  const k2 = 2 / ((hi - lo) * s), ce = Math.cos(best.eg), se = Math.sin(best.eg);
  for (let i = 0; i < V; i++) {
    const X = (m.pos[i * 3] - nx / 2 + .5) * s, Y = (m.pos[i * 3 + 1] - ny / 2 + .5) * s, Z = (m.pos[i * 3 + 2] - nx / 2 + .5) * s, top = [];
    for (let q = 0; q < N; q++) { const face = (nor[i * 3 + 2] * C[q] - nor[i * 3] * S[q]) * ce + nor[i * 3 + 1] * se; P3(X, Y, Z, q, o); const j = o[1] * w + o[0]; if (o[0] >= 0 && o[0] < w && o[1] >= 0 && o[1] < h && fr[q].mask[j]) top.push([face, j, q]); }
    top.sort((a, b) => b[0] - a[0]); const t = top.slice(0, 3); for (let c = 0; c < 3; c++) col[i * 3 + c] = t.length ? t.reduce((a, [, j, q]) => a + fr[q].rgb[j * 4 + c], 0) / t.length : 150;
    pos[i * 3] = X * k2; pos[i * 3 + 1] = (m.pos[i * 3 + 1] - lo) * s * k2; pos[i * 3 + 2] = Z * k2;
  }
  return { pos, col, idx: m.idx, views: N, turned: yon, cover: best.q, focal: best.F / w, tilt: best.eg };
}
function blur(g, nx, ny) { let a = g; for (const d of [1, nx, nx * ny]) { const o = new Float32Array(a.length); for (let i = d; i < a.length - d; i++) o[i] = a[i - d] * .25 + a[i] * .5 + a[i + d] * .25; a = o; } return a; }
/** Yüzey ağı (surface nets): alanın iso seviyesinden düzgün üçgenler, dışa bakan sırayla. */
function nets(f, nx, ny, iso) {
  const at = (x, y, z) => (z * ny + y) * nx + x, id = new Int32Array(f.length).fill(-1), pos = [], idx = [], E = [[0, 1], [0, 2], [0, 4], [1, 3], [1, 5], [2, 3], [2, 6], [3, 7], [4, 5], [4, 6], [5, 7], [6, 7]];
  for (let z = 0; z < nx - 1; z++) for (let y = 0; y < ny - 1; y++) for (let x = 0; x < nx - 1; x++) {
    const c = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => f[at(x + (k & 1), y + (k >> 1 & 1), z + (k >> 2))]); let mask = 0; c.forEach((v, k) => { if (v > iso) mask |= 1 << k; }); if (!mask || mask === 255) continue;
    let p = [0, 0, 0], q = 0; for (const [a, b] of E) { if ((mask >> a & 1) === (mask >> b & 1)) continue; const t = (iso - c[a]) / (c[b] - c[a]); q++; p = p.map((v, k) => v + (a >> k & 1) + t * ((b >> k & 1) - (a >> k & 1))); } id[at(x, y, z)] = pos.length / 3; pos.push(x + p[0] / q, y + p[1] / q, z + p[2] / q);
  }
  for (let z = 1; z < nx - 1; z++) for (let y = 1; y < ny - 1; y++) for (let x = 1; x < nx - 1; x++) for (let k = 0; k < 3; k++) {
    const e = [0, 0, 0]; e[k] = 1; const a = f[at(x, y, z)] > iso, b = f[at(x + e[0], y + e[1], z + e[2])] > iso; if (a === b) continue; const u = [0, 0, 0], v = [0, 0, 0]; u[(k + 1) % 3] = 1; v[(k + 2) % 3] = 1;
    const q = [[0, 0], [1, 0], [1, 1], [0, 1]].map(([i, j]) => id[at(x - i * u[0] - j * v[0], y - i * u[1] - j * v[1], z - i * u[2] - j * v[2])]); if (q.some((n) => n < 0)) continue; if (a) idx.push(q[0], q[1], q[2], q[0], q[2], q[3]); else idx.push(q[0], q[2], q[1], q[0], q[3], q[2]);
  }
  return { pos, idx };
}
function normals({ pos, idx }) {
  const n = new Float32Array(pos.length); for (let i = 0; i < idx.length; i += 3) { const [a, b, c] = [idx[i] * 3, idx[i + 1] * 3, idx[i + 2] * 3], u = [0, 1, 2].map((k) => pos[b + k] - pos[a + k]), v = [0, 1, 2].map((k) => pos[c + k] - pos[a + k]), x = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; for (const p of [a, b, c]) for (let k = 0; k < 3; k++) n[p + k] += x[k]; }
  for (let i = 0; i < n.length; i += 3) { const l = Math.hypot(n[i], n[i + 1], n[i + 2]) || 1; n[i] /= l; n[i + 1] /= l; n[i + 2] /= l; } return n;
}
export function volume({ pos, idx }) { let v = 0; for (let i = 0; i < idx.length; i += 3) { const [a, b, c] = [idx[i] * 3, idx[i + 1] * 3, idx[i + 2] * 3]; v += pos[a] * (pos[b + 1] * pos[c + 2] - pos[b + 2] * pos[c + 1]) - pos[a + 1] * (pos[b] * pos[c + 2] - pos[b + 2] * pos[c]) + pos[a + 2] * (pos[b] * pos[c + 1] - pos[b + 1] * pos[c]); } return v / 6; }
