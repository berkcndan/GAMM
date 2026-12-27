// Arkadaş hattının ortak parçası: uzun iletileri böler ve birleştirir. docs/ders'teki kopyası birebir aynıdır (test denetler).
const BOY = 15000, EN = 7e6;
/** Uzun metni veri kanalının taşıyabileceği parçalara böler. */
export function bol(s) { if (s.length <= BOY) return ['0' + s]; const id = Math.random().toString(36).slice(2, 10), out = [], n = Math.ceil(s.length / BOY); for (let i = 0; i < n; i++) out.push(`1${id}|${i}|${n}|${s.slice(i * BOY, (i + 1) * BOY)}`); return out; }
/** Parçaları toplar; ileti tamamlanınca metni, yoksa null döndürür. */
export class Topla {
  acik = new Map();
  al(p) {
    p = String(p); if (p[0] === '0') return p.length > EN ? null : p.slice(1); const m = /^1([a-z0-9]{1,10})\|(\d{1,4})\|(\d{1,4})\|/.exec(p); if (!m) return null; const [bas, id, i, n] = m; if (+n * BOY > EN + BOY || +i >= +n) return null;
    let k = this.acik.get(id); if (!k) { if (this.acik.size > 5) this.acik.delete(this.acik.keys().next().value); this.acik.set(id, k = { n: +n, a: [], kac: 0 }); } if (k.n !== +n || k.a[+i] !== undefined) return null; k.a[+i] = p.slice(bas.length); if (++k.kac < k.n) return null; this.acik.delete(id); return k.a.join('');
  }
}
/** Kanal dolmadan, sırayla yollar. */
export async function yolla(dc, d) { for (const p of bol(JSON.stringify(d))) { while (dc.readyState === 'open' && dc.bufferedAmount > 5e5) await new Promise((r) => setTimeout(r, 20)); if (dc.readyState !== 'open') return false; dc.send(p); } return true; }
