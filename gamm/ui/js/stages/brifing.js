// "Aydınlat beni": sahneler sesle birlikte ilerler; sayı, grafik, harita ve kaynak karşılaştırması ekranda canlanır.
import { btn, el } from '../dom.js';
const NS = 'http:' + '//www.w3.org/2000/svg', svg = (t, a, ...k) => { const e = document.createElementNS(NS, t); for (const [q, v] of Object.entries(a)) e.setAttribute(q, v); e.append(...k); return e; }, tr = (x, n = 2) => x.toLocaleString('tr-TR', { minimumFractionDigits: n, maximumFractionDigits: n });
let atlas = null;
const count = (n, to, d = 0) => { const t0 = performance.now(), f = (t) => { const k = Math.min(1, (t - t0) / 900); n.textContent = tr(to * (1 - (1 - k) ** 3), d); if (k < 1 && n.isConnected) requestAnimationFrame(f); }; requestAnimationFrame(f); return n; };
const link = (u, t) => (u ? el('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, t) : t);
const DRAW = {
  baslik: (d) => [el('h1', {}, d.title)],
  hava: (d) => [el('div.br-buyuk', {}, count(el('span'), d.temp), '°'), el('p', {}, `${d.city}, ${d.sky}. Hissedilen ${d.feels}°, rüzgâr ${d.wind} km/s.`), el('div.br-gun', {}, d.days.map((g) => el('div', {}, el('small', {}, new Date(`${g.date}T12:00`).toLocaleDateString('tr-TR', { weekday: 'long' })), el('b', {}, `${g.max}°`), el('small', {}, `${g.min}° · ${g.sky} · %${g.rain}`))))],
  grafik(d) {
    const h = d.series.filter((s) => s.USD), W = 640, H = 220, one = (k, name) => { const v = h.map((s) => s[k]).filter(Boolean); if (v.length < 2) return ''; const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo || 1) * .15, X = (i) => 8 + i / (v.length - 1) * (W - 90), Y = (x) => H - 26 - (x - lo + pad) / (hi - lo + 2 * pad) * (H - 50), tip = el('small', {}, ' '), path = svg('path', { d: v.map((x, i) => `${i ? 'L' : 'M'}${X(i)} ${Y(x)}`).join(''), fill: 'none', stroke: 'var(--accent)', 'stroke-width': 2, 'stroke-linejoin': 'round', pathLength: 1, class: 'br-ciz' });
      const hit = v.map((x, i) => { const c = svg('circle', { cx: X(i), cy: Y(x), r: 14, fill: 'transparent' }); c.addEventListener('pointerenter', () => { tip.textContent = `${new Date(`${h[i].date}T12:00`).toLocaleDateString('tr-TR')}: ${tr(x, 4)}`; }); return c; });
      return el('div', {}, el('div.br-kur', {}, el('span', {}, name), count(el('b'), v.at(-1), 2)), svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `${name} son ${v.length} iş günü` }, svg('line', { x1: 0, x2: W, y1: H - 22, y2: H - 22, stroke: '#2a2d35' }), path, svg('circle', { cx: X(v.length - 1), cy: Y(v.at(-1)), r: 5, fill: 'var(--accent)' }), svg('text', { x: X(v.length - 1) + 10, y: Y(v.at(-1)) + 5, fill: '#ece8e1', 'font-size': 14 }, tr(v.at(-1))), svg('text', { x: 0, y: H - 4, fill: '#9a978f', 'font-size': 12 }, new Date(`${h[0].date}T12:00`).toLocaleDateString('tr-TR')), svg('text', { x: X(v.length - 1), y: H - 4, fill: '#9a978f', 'font-size': 12, 'text-anchor': 'middle' }, 'bugün'), ...hit), tip); };
    return [el('div.br-iki', {}, one('USD', 'USD/TRY'), one('EUR', 'EUR/TRY')), el('p', {}, 'Dikey eksen değişimi göstermek için sıfırdan başlamaz.')];
  },
  haber: (d) => [el('h1', {}, d.title), d.text ? el('p', {}, d.text) : '', link(d.url, 'Habere git')],
  sayi: (d) => [el('div.br-sayi', {}, d.numbers.map((n) => el('b', {}, n))), el('h1', {}, d.title), d.text ? el('p', {}, d.text) : '', link(d.url, 'Habere git')],
  karsilastirma: (d) => [d.numbers.length ? el('div.br-sayi', {}, d.numbers.map((n) => el('b', {}, n))) : '', el('p', {}, 'Aynı haber, farklı başlıklar'), el('div.br-kaynak', {}, d.items.map((i) => el('div', {}, el('small', {}, i.source), link(i.url, i.title))))],
  harita(d) {
    const p = d.places, la = p.map((q) => q.lat), lo = p.map((q) => q.lon), my = (a) => Math.log(Math.tan(Math.PI / 4 + a * Math.PI / 360)) * 180 / Math.PI, tur = p.every((q) => q.lat > 35.5 && q.lat < 42.5 && q.lon > 25.5 && q.lon < 45.5), x0 = tur ? 25 : Math.min(...lo) - 14, x1 = tur ? 45.5 : Math.max(...lo) + 14, y0 = my(tur ? 35.2 : Math.max(-60, Math.min(...la) - 10)), y1 = my(tur ? 42.8 : Math.min(76, Math.max(...la) + 10)), W = 760, H = Math.max(260, Math.min(420, W * (y1 - y0) / (x1 - x0))), k = Math.min(W / (x1 - x0), H / (y1 - y0)), ox = (W - k * (x1 - x0)) / 2, oy = (H - k * (y1 - y0)) / 2, X = (a) => ox + (a - x0) * k, Y = (b) => H - oy - (my(b) - y0) * k;
    const land = atlas.lines.map((l) => { let s = ''; for (let i = 0; i < l.length; i += 2) s += `${i ? 'L' : 'M'}${X(l[i]).toFixed(1)} ${Y(Math.max(-82, Math.min(82, l[i + 1]))).toFixed(1)}`; return s + 'Z'; }).join('');
    return [svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'br-harita', role: 'img', 'aria-label': p.map((q) => q.name).join(', ') }, svg('path', { d: land, fill: '#1a1e27', stroke: '#4a5060', 'stroke-width': 1 }), ...p.map((q, i) => svg('g', { class: 'br-nokta', style: `animation-delay:${i * .25}s` }, svg('circle', { cx: X(q.lon), cy: Y(q.lat), r: 6, fill: 'var(--accent)' }), svg('text', { x: X(q.lon) + 10, y: Y(q.lat) + 5, fill: '#ece8e1', 'font-size': 15, style: 'paint-order:stroke;stroke:#0b0c0f;stroke-width:4px' }, q.name)))), el('ul', {}, p.map((q) => el('li', {}, `${q.name}: ${q.title}`)))];
  },
};
export default async function (root, ctx) {
  document.body.classList.add('wide'); const box = el('div.in.brifing'); root.append(el('div.sheet', {}, box)); let alive = true, s = [], i = 0, timer = null, paused = false, demo = false;
  atlas ??= await fetch('data/world.json').then((r) => r.json());
  async function load() {
    clearTimeout(timer); box.replaceChildren(el('p', {}, 'Kaynaklar toplanıyor…')); ctx.scan(4000);
    try { const r = await ctx.call('brief.build'); if (!alive) return; s = r.scenes; demo = r.demo; i = 0; paused = false; play(); } catch (e) { if (alive) box.replaceChildren(el('h2', {}, 'Brifing hazırlanamadı'), el('p', {}, e.message), el('div.row', {}, btn('Tekrar dene', load, '.main'), btn('Demo veriyle göster', () => ctx.call('live.set', { demo: true }).then(load, (x) => ctx.toast(x.message))))); }
  }
  function play() {
    clearTimeout(timer); ctx.tts.stop(); const c = s[i]; if (!c) return;
    const nav = el('div.row.br-nav', {}, btn('‹', () => go(i - 1), '.sm'), btn(paused ? 'Sürdür' : 'Duraklat', () => { paused = !paused; if (paused) { clearTimeout(timer); ctx.tts.stop(); play.nav(); } else play(); }, '.sm'), btn('›', () => go(i + 1), '.sm'), el('div.br-iz', {}, s.map((_, k) => el(`i${k <= i ? '.on' : ''}`))), demo ? el('span.tag.varsayim', {}, 'DEMO veri') : '', btn('Yenile', load, '.sm'));
    play.nav = () => { nav.children[1].textContent = paused ? 'Sürdür' : 'Duraklat'; };
    box.replaceChildren(nav, el(`div.br-sahne.${c.type}`, {}, ...DRAW[c.type](c.data)), c.sources.length ? el('p.br-alt', {}, `Kaynak: ${c.sources.join(', ')}`) : ''); if (paused) return;
    const next = () => { if (i < s.length - 1) go(i + 1); else timer = null; }, min = performance.now() + 2600;
    if (ctx.tts.able) { ctx.tts.say(c.say); const poll = () => { if (!alive || paused) return; if (ctx.tts.busy || performance.now() < min) timer = setTimeout(poll, 150); else timer = setTimeout(next, 500); }; timer = setTimeout(poll, 400); } else { ctx.subtitle(c.say, 1.2 + c.say.length * .065); timer = setTimeout(next, 1700 + c.say.length * 65); }
  }
  function go(n) { if (n < 0 || n >= s.length) return; i = n; play(); }
  const key = (e) => { if (e.target.closest?.('input,textarea')?.value) return; if (e.key === 'ArrowRight') go(i + 1); if (e.key === 'ArrowLeft') go(i - 1); }; addEventListener('keydown', key); load();
  const done = () => { alive = false; clearTimeout(timer); ctx.tts.stop(); ctx.subtitle(null); removeEventListener('keydown', key); }; done.api = { show: load, swipe: (d) => go(i + (d === 'sag' || d === 'yukari' ? 1 : -1)) }; return done;
}
