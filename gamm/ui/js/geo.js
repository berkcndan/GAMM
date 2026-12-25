// Küre matematiği. Tarayıcısız test edilir.
const R = Math.PI / 180;
export const toVec = (lat, lon, r = 1) => [r * Math.cos(lat * R) * Math.sin(lon * R), r * Math.sin(lat * R), r * Math.cos(lat * R) * Math.cos(lon * R)];
export const toLatLon = ([x, y, z]) => { const r = Math.hypot(x, y, z); return [Math.asin(y / r) / R, Math.atan2(x, z) / R]; };
export function km(a, b) { const p = a[0] * R, q = b[0] * R, h = Math.sin((q - p) / 2) ** 2 + Math.cos(p) * Math.cos(q) * Math.sin((b[1] - a[1]) * R / 2) ** 2; return 12742 * Math.asin(Math.min(1, Math.sqrt(h))); }
/** Boylam farkını kısa yoldan al: 170 -> -170 = +20 */
export const turn = (from, to) => ((to - from + 540) % 360) - 180;
/** Merkezi (lat, lon), yarıçapı km olan çember. */
export function circle(lat, lon, radius, n = 96) {
  const d = Math.min(Math.PI, radius / 6371), a = lat * R, out = [];
  for (let i = 0; i <= n; i++) { const b = i / n * 2 * Math.PI, y = Math.asin(Math.sin(a) * Math.cos(d) + Math.cos(a) * Math.sin(d) * Math.cos(b)); out.push([y / R, turn(0, lon + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(a), Math.cos(d) - Math.sin(a) * Math.sin(y)) / R)]); }
  return out;
}
