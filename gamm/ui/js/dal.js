// Anı ağacının yerleşimi. Saf hesap: çizimden bağımsız test edilir.
export const HUE = (b) => (b.baski.length ? '#e2705f' : b.close >= 65 ? '#ffb36b' : b.close >= 45 ? '#e8c987' : '#8fa3b8');
/** Yakın kişi gövdeye yakın durur; dallar iki yana dağılır, adlar üst üste binmez. */
export function layout(people, W, H) {
  const n = people.length, base = { x: W / 2, y: H - 30 }, rows = Math.ceil(n / 2), gap = Math.max(74, Math.min(130, (H - 170) / Math.max(1, rows)));
  const tall = Math.max(H, rows * gap + 170); base.y = tall - 30;
  return { h: tall, base, nodes: people.map((p, i) => {
    const side = i % 2 ? 1 : -1, row = Math.floor(i / 2), far = 1 - p.close / 100, y = base.y - 95 - row * gap - (side > 0 ? gap * .45 : 0), x = base.x + side * (W * .13 + far * W * .24 + (row % 2) * 14), from = { x: base.x + side * 3, y: Math.min(base.y - 20, y + 62 + far * 26) };
    const leaves = [...p.mine.map((t) => ({ text: t, own: true })), ...p.memories].slice(0, 9).map((m, k, a) => { const t = -Math.PI / 2 + side * (.25 + 1.9 * (k + .5) / a.length), r = 40 + (k % 2) * 13; return { ...m, x: x + Math.cos(t) * r, y: y + Math.sin(t) * r }; });
    return { p, side, x, y, from, w: 3 + p.close / 11, r: 15 + p.close / 9, leaves, path: `M${from.x} ${from.y} C${from.x + side * W * .05} ${from.y - 34} ${x - side * W * .08} ${y + 24} ${x} ${y}` };
  }) };
}
