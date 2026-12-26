// Alışveriş: listeyi yaz, mağazaları karşılaştır, sepete ekle, sonra tek tuşla sepete dön. Ödeme adımı burada yok.
import { btn, el } from '../dom.js';
const tl = (n) => `${n.toLocaleString('tr-TR', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 })} TL`, gun = (t) => new Date(t * 1000).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' });
export default async function (root, ctx, arg) {
  let d = await ctx.call('shop.view'), alive = true, open = arg?.id || null, pick = null; const box = el('div.in.sepet'), all = new Set(); root.append(el('div.sheet', {}, box));
  const act = (p) => p.catch((e) => ctx.toast(e.message)), L = (id) => d.shops.find((s) => s.id === id)?.label || id, refresh = async () => { d = await ctx.call('shop.view'); if (alive) draw(); };
  const ta = el('textarea.field', { rows: 2, placeholder: 'Örneğin: arduino uno, hc-sr04, 2 tane servo motor', 'aria-label': 'Ne lazım?' }), state = el('p', { role: 'status' });
  const choose = () => { const kume = {}; for (const s of d.shops) (kume[s.group] ||= []).push(s); return el('details', { open: !!pick }, el('summary', {}, pick ? `${pick.size} mağaza seçili` : 'Mağazaları ben seçeyim'), ...Object.entries(kume).map(([g, l]) => el('div.magaza-kume', {}, el('small', {}, g), el('div.row', {}, l.map((s) => btn(s.label, () => { pick ||= new Set(); if (!pick.delete(s.id)) pick.add(s.id); if (!pick.size) pick = null; draw(); }, `.sm${pick?.has(s.id) ? '.main' : ''}`)))))); };
  async function add(l, i, x, price_ok) {
    try { const r = await ctx.call('shop.add', { id: l.id, item: i.id, url: x.url, price_ok }); if (r.ok) { ctx.toast(r.why); return true; } if (r.price && confirm(`${r.why}. Yine de eklensin mi?`)) return add(l, i, x, true); ctx.toast(r.why); } catch (e) { ctx.toast(e.message); } return false;
  }
  function offer(l, i, x) {
    const best = x.url === i.best, s = d.shops.find((q) => q.id === x.shop), ekli = i.added.some((a) => a.url === x.url);
    return el(`div.teklif${best ? '.iyi' : ''}${x.stock ? '' : '.faded'}`, {}, el('div', {}, el('button.ad', { type: 'button', title: 'Mağazada aç', onclick: () => act(ctx.call('shop.page', { url: x.url })) }, x.name), el('small', {}, `${L(x.shop)}${best ? ' · en ucuz uygun ürün' : x.side ? ' · aksesuar ya da farklı ürün olabilir' : ''}${x.stock ? '' : ' · tükenmiş'}`)), el('b', {}, tl(x.price)), !x.stock ? '' : !s?.cart ? btn('Sitede gör', () => act(ctx.call('shop.page', { url: x.url })), '.sm') : ekli ? el('span.tag.veri', {}, 'Sepette') : btn('Sepete ekle', (e) => { e.target.disabled = true; add(l, i, x).then(refresh); }, `.sm${best ? '.main' : ''}`));
  }
  function item(l, i) {
    const full = all.has(i.id), show = full ? i.found : i.found.filter((x) => x.stock).slice(0, 3); const b = i.found.find((x) => x.url === i.best); if (b && !show.includes(b)) show.unshift(b);
    return el('section.kalem', {}, el('div.kalem-ust', {}, el('h3', {}, i.q, i.n > 1 ? ` × ${i.n}` : ''), btn('Yeniden ara', () => act(ctx.call('shop.again', { id: l.id, item: i.id })), '.sm'), btn('Çıkar', () => act(ctx.call('shop.remove', { id: l.id, item: i.id }).then(refresh)), '.sm')),
      ...i.added.slice(-1).map((a) => el('p.good', {}, `${L(a.shop)} sepetinde: ${a.name}, ${tl(a.price)}${a.sure ? '' : ' (göremedim, pencereden denetle)'}`)), ...show.map((x) => offer(l, i, x)), i.at && !i.found.length ? el('p', {}, 'Uygun ürün bulamadım. Adını biraz değiştirip yeniden dene.') : '', i.found.length > show.length || full ? btn(full ? 'Daha az göster' : `Hepsini göster (${i.found.length})`, () => { full ? all.delete(i.id) : all.add(i.id); draw(); }, '.sm') : '');
  }
  function list(l) {
    const best = l.items.map((i) => [i, i.found.find((x) => x.url === i.best)]).filter(([, x]) => x), wait = best.filter(([i]) => !i.added.length), sum = best.reduce((t, [i, x]) => t + x.price * i.n, 0), carts = [...new Set(l.items.flatMap((i) => i.added.map((a) => a.shop)))];
    const totals = d.shops.filter((s) => s.cart && l.items.length > 1).map((s) => [s, l.items.map((i) => i.found.find((x) => x.shop === s.id && x.stock && !x.side))]).filter(([, x]) => x.every(Boolean)).map(([s, x]) => [s, x.reduce((t, y, k) => t + y.price * l.items[k].n, 0)]).sort((a, b) => a[1] - b[1]);
    return [el('div.kalem-ust', {}, el('h2', {}, l.name), btn('Listeyi sil', () => { if (confirm('Liste silinsin mi? Mağazadaki sepetine dokunulmaz.')) act(ctx.call('shop.remove', { id: l.id }).then(() => { open = null; return refresh(); })); }, '.sm')),
      carts.length ? el('div.row', {}, carts.map((k) => btn(`${L(k)} sepetini aç`, () => act(ctx.call('shop.cart', { shop: k })), '.main'))) : '',
      best.length > 1 ? el('p', {}, `Her birinin en ucuzu toplam ${tl(sum)}${new Set(best.map(([, x]) => x.shop)).size > 1 ? `, ${new Set(best.map(([, x]) => x.shop)).size} ayrı mağazadan` : ''}. Kargo dahil değil.`, totals[0] ? ` Hepsi tek yerden: ${totals[0][0].label}, ${tl(totals[0][1])}.` : '') : '',
      wait.length > 1 && !d.busy ? btn(`En ucuzları sepetlere ekle (${wait.length})`, async (e) => { e.target.disabled = true; for (const [i, x] of wait) { if (!alive) return; await add(l, i, x); await refresh(); } }, '.main') : '', ...l.items.map((i) => item(l, i))];
  }
  function draw() {
    const s = d.status || {}, l = d.lists.find((x) => x.id === open); state.textContent = s.text ? `${s.text}${s.total ? ` (${s.done + 1}/${s.total})` : ''}` : ''; state.className = s.error ? 'bad' : ''; const why = d.shops.filter((x) => x.why && l?.shops.includes(x.id)), keep = document.activeElement === ta;
    const start = () => { if (!ta.value.trim()) return; act(ctx.call('shop.new', { text: ta.value, shops: pick ? [...pick] : undefined }).then((id) => { open = id; ta.value = ''; return refresh(); })); };
    box.replaceChildren(el('h2', {}, 'Alışveriş'), l ? btn('‹ Bütün listeler', () => { open = null; draw(); }, '.sm') : el('div', {}, el('p', {}, 'Lazım olanları virgülle yaz. Mağazalara bakıp fiyatları karşılaştırırım; seçtiğini sepete koyarım, ödemeyi sen yaparsın.'), ta, choose(), el('div.row', { style: 'margin-top:8px' }, btn('En ucuzunu bul', start, '.main'))),
      el('div.row', {}, state, d.busy ? btn('Durdur', () => act(ctx.call('shop.halt').then(refresh)), '.sm') : ''), why.length ? el('p', {}, `Bakamadıklarım: ${why.map((x) => `${x.label} (${x.why})`).join(', ')}.`) : '',
      ...(l ? list(l) : d.lists.length ? [el('h3', {}, 'Kayıtlı listeler'), ...d.lists.map((x) => { const c = [...new Set(x.items.flatMap((i) => i.added.map((a) => a.shop)))]; return el('div.item', {}, el('button.pick', { type: 'button', onclick: () => { open = x.id; draw(); } }, x.name, el('small', {}, `${gun(x.at)} · ${x.items.length} parça${c.length ? ` · ${x.items.filter((i) => i.added.length).length} tanesi sepette` : ''}`)), ...c.map((k) => btn(`${L(k)} sepeti`, () => act(ctx.call('shop.cart', { shop: k })), '.sm'))); })] : [])); if (keep) ta.focus();
  }
  const off = ctx.on('shop.changed', () => refresh().catch(() => {})); draw();
  const done = () => { alive = false; off?.(); }; done.api = { show: (a) => { if (a?.id) { open = a.id; refresh(); } } }; return done;
}
