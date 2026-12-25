// "+" menüsüne bağlı kare bilgi kutusu: hava, döviz, gündem, notlar. Ayrı ekran değildir; menüyle açılır, gizlenebilir.
import { btn, el } from './dom.js';
const NOT = { note: 'Not', decision: 'Karar' }, num = (x) => x.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export function kare(ctx) {
  const box = el('aside.kare', { 'aria-label': 'Canlı bilgi' }); let cityEdit = false;
  const run = (p) => p.then((d) => d && draw(d), (e) => ctx.toast(e.message));
  const when = (c, d) => (d.demo ? '' : c.error ? el('small.bad', {}, `Güncellenemedi${c.ts ? `, ${new Date(c.ts * 1000).toLocaleString('tr-TR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} verisi` : ''}`) : '');
  function draw(d) {
    const h = d.hava.data, x = d.doviz.data, hist = x?.history, delta = (k) => { if (!hist || hist.length < 2 || !hist.at(-2)[k]) return ''; const p = 100 * (x.now[k] / hist.at(-2)[k] - 1); return Math.abs(p) < .005 ? '' : el(`small.${p > 0 ? 'up' : 'down'}`, {}, `${p > 0 ? '▲' : '▼'} %${num(Math.abs(p))}`); };
    const any = h || x || d.haber.data.length;
    box.replaceChildren(...[el('div.kare-top', {}, el('strong', {}, d.demo ? 'Demo veri' : 'Şu an'), d.on || d.demo ? btn('↻', () => run(ctx.call('live.set', { force: true })), '.sm') : '', btn('Gizle', () => ctx.setPref({ widget: false }), '.sm')),
      cityEdit ? el('form.row', { onsubmit: (e) => { e.preventDefault(); cityEdit = false; run(ctx.call('live.set', { city: e.target.elements[0].value })); } }, el('input.field', { value: d.city, 'aria-label': 'Şehir' }), el('button.btn.sm', {}, 'Tamam')) : el('button.kare-sehir', { type: 'button', title: 'Şehri değiştir', onclick: () => { cityEdit = true; draw(d); box.querySelector('input').focus(); } }, el('span', {}, d.city), h ? el('b', {}, `${h.temp}°`) : '', h ? el('span', {}, h.sky) : ''), when(d.hava, d),
      x ? el('div.kare-kur', {}, ['USD', 'EUR'].filter((k) => x.now[k]).map((k) => el('div', {}, el('small', {}, `${k}/TRY`), el('b', {}, num(x.now[k])), delta(k)))) : '', x ? when(d.doviz, d) : '',
      ...d.haber.data.slice(0, 2).map((g) => el('p.kare-haber', {}, g.title, el('small', {}, g.sources.join(', ')))), d.haber.data.length ? when(d.haber, d) : '',
      ...d.notes.slice(0, any ? 1 : 3).map((n) => el('p.kare-haber', {}, n.text, el('small', {}, NOT[n.kind]))),
      !d.on ? el('div.row', { style: 'margin-top:6px' }, btn('Canlı veriyi aç', () => run(ctx.call('live.set', { on: true })), '.sm.main'), btn(d.demo ? 'Demoyu kapat' : 'Demo göster', () => run(ctx.call('live.set', { demo: !d.demo })), '.sm')) : ''].flat().filter(Boolean));
  }
  box.refresh = () => run(ctx.call('live.view')); box.refresh(); return box;
}
