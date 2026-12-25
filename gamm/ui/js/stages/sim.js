// Simülasyon: varsayımlar solda, sonuç sağda. Her sayının kaynağı etiketli.
import { btn, el } from '../dom.js';
const TAG = { veri: 'Veri', kullanici: 'Sen verdin', varsayim: 'Varsayım' }, W = 520, H = 170;
const fmt = (x) => { const a = Math.abs(x); return x.toLocaleString('tr-TR', { maximumFractionDigits: a >= 100 ? 0 : a >= 10 ? 1 : 2 }); };
export default async function (root, ctx, arg) {
  document.body.classList.add('wide'); const box = el('div.in'); root.append(el('div.sheet', {}, box)); let m = null, alive = true, seed = 1, t, gen = 0; const out = el('div', { 'aria-live': 'polite' });
  const run = (p) => p.catch((e) => alive && ctx.toast(e.message));
  async function home() {
    const d = await ctx.call('sim.templates'); if (!alive) return; const q = el('textarea.field', { rows: 2, placeholder: 'Örn: 30 kişilik kampa 12 kişi kayıtlı, haftada 3 kişi eklenirse 5 haftada dolar mı?', 'aria-label': 'Sorun' });
    box.replaceChildren(el('h2', {}, 'Simülasyon'), el('p', {}, 'Sonuç, girdiğin aralıklardan 4.000 deneme yapılarak hesaplanır. Varsayımları sen düzeltirsin.'), el('form', { onsubmit: (e) => { e.preventDefault(); if (q.value.trim()) run(draft(q.value)); } }, q, el('div.row', { style: 'margin-top:8px' }, el('button.btn.main', {}, 'Modeli kur'))),
      el('h3', {}, 'Hazır modeller'), el('div.row', {}, Object.entries(d.templates).map(([id, l]) => btn(l, () => run(ctx.call('sim.load', { id }).then(edit))))),
      d.people.length ? [el('h3', {}, 'Kişi verisiyle'), el('div.row', {}, d.people.slice(0, 12).map((p) => btn(`${p.name} ne zaman döner?`, () => run(ctx.call('sim.load', { person: p.key }).then(edit)))))] : '');
    box.replaceChildren(...[...box.childNodes].flat());
  }
  async function draft(text) { box.replaceChildren(el('h2', {}, 'Model kuruluyor…'), el('p', {}, text)); try { edit(await ctx.call('sim.draft', { text })); } catch (e) { await home(); throw e; } }
  function edit(x) {
    m = x; const num = (o, k, l) => el('input.field.num', { type: 'number', step: 'any', value: o[k], 'aria-label': l, oninput: (e) => { o[k] = e.target.value === '' ? '' : +e.target.value; if (o.tag) { o.tag = 'kullanici'; tags.get(o).className = 'tag kullanici'; tags.get(o).textContent = TAG.kullanici; } go(); } }), tags = new Map();
    const rows = m.vars.map((v) => { const g = el(`span.tag.${v.tag}`, {}, TAG[v.tag]); tags.set(v, g); return el('tr', {}, el('td', {}, v.label, v.unit ? ` (${v.unit})` : '', ' ', g, v.why ? el('small', { style: 'display:block;color:var(--muted)' }, v.why) : ''), ...[['low', 'En az'], ['mode', 'Beklenen'], ['high', 'En çok']].map(([k, l]) => el('td', {}, num(v, k, `${v.label}: ${l}`)))); });
    m.goal ??= { op: '>=', value: '' }; const op = el('select.field.narrow', { 'aria-label': 'Hedef yönü', onchange: (e) => { m.goal.op = e.target.value; go(); } }, [['<=', 'en çok'], ['>=', 'en az']].map(([v, l]) => el('option', { value: v, selected: v === m.goal.op }, l)));
    box.replaceChildren(el('div.row', {}, el('h2', { style: 'flex:1' }, m.title), btn('Başka soru', () => run(home()), '.sm')), out, el('h3', {}, 'Girdiler'), el('table', {}, el('thead', {}, el('tr', {}, ['', 'En az', 'Beklenen', 'En çok'].map((h) => el('th', {}, h)))), el('tbody', {}, rows)),
      el('div.row', { style: 'margin-top:10px' }, `Hedef: ${m.steps.at(-1).label}`, op, num(m.goal, 'value', 'Hedef değer'), m.steps.at(-1).unit), el('details', { style: 'margin-top:12px' }, el('summary', {}, 'Formüller'), el('ul', {}, m.steps.map((s) => el('li', {}, `${s.label} = `, el('code', {}, s.expr))))));
    go(0);
  }
  function go(ms = 250) { clearTimeout(t); t = setTimeout(async () => { const g = ++gen; try { const r = await ctx.call('sim.run', { model: m, seed }); if (alive && g === gen) draw(r); } catch (e) { if (alive && g === gen) out.replaceChildren(el('p.bad', {}, e.message)); } }, ms); }
  function draw(r) {
    const u = r.result.unit, max = Math.max(...r.hist.bins, 1), n = r.hist.bins.length, bw = W / n, step = (r.hist.hi - r.hist.lo) / n, X = (v) => (v - r.hist.lo) / (r.hist.hi - r.hist.lo || 1) * W, svg = (t, a, ...k) => { const e = document.createElementNS('http:' + '//www.w3.org/2000/svg', t); for (const [q, v] of Object.entries(a)) e.setAttribute(q, v); e.append(...k); return e; };
    const tip = el('p', { style: 'min-height:22px;margin:4px 0 0' }, `Çubuğun üstüne gel. ${fmt(r.n)} deneme.`), bars = r.hist.bins.map((b, i) => { const h = b / max * (H - 26), y = H - h, lo = r.hist.lo + i * step, g = svg('g', {}, svg('rect', { x: i * bw, y: 0, width: bw, height: H, fill: 'transparent' }), svg('path', { d: `M${i * bw + 1} ${H}V${y + Math.min(4, h)}q0-${Math.min(4, h)} 4-${Math.min(4, h)}h${bw - 10}q4 0 4 ${Math.min(4, h)}V${H}z`, fill: 'var(--accent)' })); g.addEventListener('pointerenter', () => { tip.textContent = `${fmt(lo)}–${fmt(lo + step)} ${u}: denemelerin %${(b / r.n * 100).toFixed(1).replace('.', ',')}’i`; }); return g; });
    const lines = [[r.result.p50, 'ortanca', '#ece8e1']]; if (r.model.goal && X(r.model.goal.value) >= 0 && X(r.model.goal.value) <= W) lines.push([r.model.goal.value, 'hedef', '#7cc7d9']);
    const marks = lines.map(([v, l, c], i) => { const x = X(v), end = x > W - 70; return svg('g', { 'pointer-events': 'none' }, svg('line', { x1: x, x2: x, y1: 4 + i * 13, y2: H, stroke: c, 'stroke-width': 2 }), svg('text', { x: end ? x - 6 : x + 6, y: 14 + i * 13, fill: '#ece8e1', 'font-size': 12, 'text-anchor': end ? 'end' : 'start', style: 'paint-order:stroke;stroke:#0b0c0f;stroke-width:4px' }, l)); });
    const plot = r.hist.hi > r.hist.lo ? svg('svg', { viewBox: `0 0 ${W} ${H + 18}`, style: 'width:100%;max-width:640px;display:block', role: 'img', 'aria-label': `Sonuç dağılımı, ortanca ${fmt(r.result.p50)} ${u}` }, ...bars, svg('line', { x1: 0, x2: W, y1: H, y2: H, stroke: '#2a2d35' }), ...marks, svg('text', { x: 0, y: H + 14, fill: '#9a978f', 'font-size': 12 }, fmt(r.hist.lo)), svg('text', { x: W, y: H + 14, fill: '#9a978f', 'font-size': 12, 'text-anchor': 'end' }, `${fmt(r.hist.hi)} ${u}`)) : '';
    out.replaceChildren(...[el('p', { style: 'font-size:22px;color:var(--text);margin:8px 0 2px' }, `${r.result.label}: ${fmt(r.result.p10)}–${fmt(r.result.p90)} ${u}`), el('p', {}, `Ortanca ${fmt(r.result.p50)} ${u}. On denemenin sekizi bu aralığa düştü.${r.chance === null ? '' : ` Hedefin tutma payı %${Math.round(r.chance * 100)}.`}`), plot, plot ? tip : '',
      r.drivers.length ? [el('h3', {}, 'Sonucu en çok ne değiştiriyor?'), ...r.drivers.slice(0, 4).map((d) => el('div.row', { style: 'margin:4px 0' }, el('span', { style: 'width:210px' }, d.label), el('div.meter', { style: 'flex:1;margin:0' }, el('i', { style: `width:${Math.abs(d.effect) * 100}%` })), el('span', { style: 'width:110px;color:var(--muted)' }, Math.abs(d.effect) < .05 ? 'etkisiz' : d.effect > 0 ? 'artırıyor' : 'azaltıyor')))] : '',
      r.guesses.length ? el('p', { style: 'margin-top:12px' }, el('span.tag.varsayim', {}, 'Dikkat'), ` Sonuç şu tahminlere dayanıyor: ${r.guesses.join(', ')}. Bildiklerini düzelt.`) : '',
      plot ? el('details', {}, el('summary', {}, 'Tablo olarak gör'), el('table', {}, el('tbody', {}, r.hist.bins.map((b, i) => el('tr', {}, el('td', {}, `${fmt(r.hist.lo + i * step)}–${fmt(r.hist.lo + (i + 1) * step)}`), el('td', {}, `%${(b / r.n * 100).toFixed(1).replace('.', ',')}`)))))) : ''].flat().filter(Boolean));
  }
  const show = (a) => run(a?.text ? draft(a.text) : home()); show(arg);
  const done = () => { alive = false; clearTimeout(t); }; done.api = { show }; return done;
}
