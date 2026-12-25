// Köşe kartları: "havayı sağ üst köşeye koy". Yerleri tercihlerde saklanır, içerik her dakika yenilenir.
import { el } from './dom.js';
const n2 = (x) => x.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }), day = (t) => new Date(t * 1000).toLocaleString('tr-TR', { weekday: 'short', hour: '2-digit', minute: '2-digit' });
export class Kose {
  constructor(ctx) { this.ctx = ctx; this.cards = {}; this.root = el('div', { id: 'koseler' }); document.body.append(this.root); setInterval(() => this.refresh(), 60000); setInterval(() => this.clock(), 1000); }
  set(cards) { this.cards = cards || {}; this.refresh(); }
  clock() { for (const n of this.root.querySelectorAll('[data-saat]')) n.textContent = new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' }); }
  async refresh() {
    const has = (t) => Object.values(this.cards).some((c) => c.tur === t), { call } = this.ctx, gen = this.gen = (this.gen || 0) + 1, safe = (p) => p.catch(() => null);
    const [live, sys, rem] = await Promise.all([has('hava') || has('doviz') || has('haber') || has('not') ? safe(call('live.view')) : null, has('sistem') ? safe(call('system.view')) : null, has('hatirlatma') ? safe(call('remind.view')) : null]);
    if (gen !== this.gen) return;
    this.root.replaceChildren(...Object.entries(this.cards).map(([at, c]) => el(`div.kose.${at}`, {}, el('button.kose-x', { 'aria-label': 'Köşeden kaldır', onclick: () => { const { [at]: _, ...rest } = this.cards; this.set(rest); call('corner.set', { corners: rest }).catch(() => {}); } }, '✕'), ...this.body(c, live, sys, rem)))); this.clock();
  }
  body(c, live, sys, rem) {
    const none = (t) => [el('small', {}, t)];
    if (c.tur === 'metin') return [el('p', {}, c.metin)];
    if (c.tur === 'saat') return [el('b', { 'data-saat': '' }), el('small', {}, new Date().toLocaleDateString('tr-TR', { weekday: 'long', day: 'numeric', month: 'long' }))];
    if (c.tur === 'sistem') return sys ? [el('small', {}, 'Bilgisayar'), ...sys.map(([k, v]) => el('div.kose-row', {}, el('span', {}, k), el('span', {}, v)))] : none('Ölçülemedi');
    if (c.tur === 'hatirlatma') return [el('small', {}, 'Hatırlatıcılar'), ...(rem?.items.length ? rem.items.slice(0, 4).map((i) => el('div.kose-row', {}, el('span', {}, i.text), el('small', {}, day(i.at)))) : none('Yok'))];
    if (!live) return none('Yükleniyor…');
    if (c.tur === 'not') return [el('small', {}, 'Notlar'), ...(live.notes.length ? live.notes.slice(0, 3).map((n) => el('p', {}, n.text)) : none('Not yok'))];
    if (!live.on && !live.demo) return none('Canlı veri izni bekleniyor');
    const h = live.hava.data, x = live.doviz.data;
    if (c.tur === 'hava') return h ? [el('small', {}, live.city), el('b', {}, `${Math.round(h.temp)}°`), el('small', {}, h.sky), ...(h.days?.[0] ? [el('small', {}, `${h.days[0].min}° / ${h.days[0].max}°, yağış %${h.days[0].rain}`)] : [])] : none('Hava alınamadı');
    if (c.tur === 'doviz') return x ? [el('small', {}, 'TCMB satış'), ...['USD', 'EUR', 'GBP'].filter((k) => x.now[k]).map((k) => el('div.kose-row', {}, el('span', {}, k), el('span', {}, n2(x.now[k]))))] : none('Kur alınamadı');
    return [el('small', {}, 'Gündem'), ...(live.haber.data.length ? live.haber.data.slice(0, 3).map((g) => el('p', {}, g.title)) : none('Haber alınamadı'))];
  }
}
