// Yama atölyesi: istek -> ayrı kopya -> değişikliği oku -> test -> uygula -> geri al.
import { btn, el } from '../dom.js';
const ST = { hazir: ['Hazır, test edilmedi', 'varsayim'], test: ['Test ediliyor…', 'varsayim'], gecti: ['Testler geçti', 'veri'], kaldi: ['Testler geçmedi', 'cikarim'], uygulandi: ['Uygulandı, yeniden başlatınca etkin', 'veri'], gerialindi: ['Geri alındı', 'kullanici'] };
export default async function (root, ctx, arg) {
  document.body.classList.add('wide'); const box = el('div.in'), list = el('div'); root.append(el('div.sheet', {}, box)); let alive = true, open = null;
  const run = (p) => p.catch((e) => alive && ctx.toast(e.message)), wish = el('textarea.field', { rows: 2, placeholder: 'Ne değişsin? Örn: Saat sorulunca günü de söyle', 'aria-label': 'İstek' }), patch = el('textarea.field', { rows: 6, style: 'font-family:Consolas,monospace;font-size:13px', placeholder: 'DOSYA: gamm/brain/basics.py\n<<<<<<< ESKI\n…\n=======\n…\n>>>>>>> YENI', 'aria-label': 'Yama metni' });
  const go = el('button.btn.main', {}, 'Yama hazırla');
  async function submit(p) { go.disabled = true; go.textContent = 'Hazırlanıyor…'; try { const r = await ctx.call('self.propose', { wish: wish.value, patch: p }); if (r) { open = r.id; await fill(); } } finally { go.disabled = false; go.textContent = 'Yama hazırla'; } }
  const colour = (d) => el('pre.diff', {}, d.split('\n').map((l) => el(`span${/^\+(?!\+\+)/.test(l) ? '.add' : /^-(?!--)/.test(l) ? '.del' : ''}`, {}, `${l}\n`)));
  async function fill() {
    const items = await ctx.call('self.view'); if (!alive) return;
    list.replaceChildren(...items.map((i) => { const [t, c] = ST[i.status] || [i.status, 'varsayim'], act = (k) => () => run(ctx.call(`self.${k}`, { id: i.id })), d = el('details', { open: i.id === open }, el('summary', {}, i.wish, ' ', el(`span.tag.${c}`, {}, t)), el('p', { style: 'margin-top:8px' }, i.files.join(', ')), colour(i.diff), i.log ? el('pre', {}, i.log) : '',
      el('div.row', {}, ['hazir', 'kaldi', 'gecti'].includes(i.status) ? btn('Testleri çalıştır', act('test'), i.status === 'hazir' ? '.main' : '') : '', i.status === 'gecti' ? btn('Uygula', act('apply'), '.main') : '', i.status === 'uygulandi' ? btn('Geri al', act('undo')) : '')); d.ontoggle = () => { if (d.open) open = i.id; }; return el('div.item', {}, d); }), items.length ? '' : el('p', {}, 'Henüz yama yok.'));
  }
  box.replaceChildren(el('h2', {}, 'Yama atölyesi'), el('p', {}, 'Canlı kod, testler geçmeden ve sen onaylamadan değişmez. Gizlilik ve izin dosyaları yamayla değiştirilemez.'), el('form', { onsubmit: (e) => { e.preventDefault(); run(submit('')); } }, wish, el('div.row', { style: 'margin-top:8px' }, go)),
    el('details', { style: 'margin:12px 0' }, el('summary', {}, 'Hazır yama yapıştır (model gerekmez)'), patch, btn('Ayrı kopyada dene', () => run(submit(patch.value)))), el('h3', {}, 'Yamalar'), list);
  const off = ctx.on('self.changed', () => run(fill())), show = (a) => { if (a?.wish) wish.value = a.wish; }; show(arg); run(fill());
  const done = () => { alive = false; off(); }; done.api = { show }; return done;
}
