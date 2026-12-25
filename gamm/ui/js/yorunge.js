// Uzay sahnesinin fiziği: yörünge, fırlatma, kenardan sekme, geri dönüş. Tarayıcısız test edilir.
export const ANA = [['Merkür', 1.9, .16, '#9c9288'], ['Venüs', 2.6, .27, '#d9b36c'], ['Dünya', 3.5, .3, '#4d8fd6'], ['Mars', 4.4, .22, '#c9603c'], ['Jüpiter', 5.9, .62, '#cfa27a'], ['Satürn', 7.5, .52, '#d8c08a', true], ['Uranüs', 8.9, .38, '#8fd0d6'], ['Neptün', 10.1, .37, '#4a68d8']].map(([name, orbit, r, color, ring]) => ({ name, orbit, r, color, ring }));
export function step(b, dt, W, H, held) {
  b.a += dt * .9 / b.orbit ** 1.5 * 2; if (held) return;
  const tx = b.orbit * Math.cos(b.a), ty = b.orbit * Math.sin(b.a) * .55;
  if (b.back) { const k = 1 - Math.exp(-dt / .35); b.x += (tx - b.x) * k; b.y += (ty - b.y) * k; b.vx = b.vy = 0; if (Math.hypot(tx - b.x, ty - b.y) < .05) { b.back = b.free = false; } return; }
  if (!b.free) { b.x = tx; b.y = ty; return; }
  b.x += b.vx * dt; b.y += b.vy * dt; const f = Math.exp(-dt * .35); b.vx *= f; b.vy *= f; const r = b.r * b.s;
  if (Math.abs(b.x) > W - r) { b.x = Math.sign(b.x) * (W - r); b.vx *= -.75; } if (Math.abs(b.y) > H - r) { b.y = Math.sign(b.y) * (H - r); b.vy *= -.75; }
}
