// Merak penceresi: tek kare al -> bölge seç -> yerelde oku -> "şunu da merak edebilirsin".
import { btn, el } from '../dom.js';
import { installed, ocr, prepare } from '../ocr.js';

const TAG = { veri: 'Sende kayıtlı', cikarim: 'Tahmin' };
export default async function (root, ctx) {
  const box = el('div.in'), sheet = el('div.sheet', {}, box); root.append(sheet); document.body.classList.add('wide');
  const run = (p) => p.catch((e) => ctx.toast(e.message)); let alive = true, frame = null;
  function intro() {
    box.replaceChildren(el('h2', {}, 'Merak penceresi'), el('p', {}, 'Bir pencere seç, merak ettiğin bölgeyi çerçevele. Görüntü bu bilgisayarda okunur.'),
      el('div.row', {}, btn('Pencere seç', () => run(capture()), '.main'), btn('Panodaki görüntüyü kullan', () => run(paste()))));
  }
  const setFrame = (src, w, h) => { frame = el('canvas', { width: w, height: h, style: 'width:100%;display:block;border-radius:10px;cursor:crosshair;touch-action:none' }); frame.getContext('2d').drawImage(src, 0, 0); };
  async function capture() {
    if (!navigator.mediaDevices?.getDisplayMedia) throw new Error('Bu pencere ekran seçmeyi desteklemiyor.');
    const pick = navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });      // tarayıcının kendi penceresi: ne paylaşılacağını sen seçersin
    let s; try { s = await pick; } catch { return; }
    try {
      if (!await ctx.call('curiosity.begin')) throw new Error('Ekran okuma izni kapalı. Gizlilik panelinden açabilirsin.');
      const v = el('video', { muted: true, srcObject: s }); await v.play();
      for (let i = 0; i < 100 && !(v.readyState >= 2 && v.videoWidth); i++) await new Promise((r) => setTimeout(r, 50));      // hareketsiz ekran tek kare yollar; ikincisi beklenmez
      if (!v.videoWidth) throw new Error('Bu pencereden görüntü alınamadı. Simge durumunda olabilir.'); await new Promise((r) => setTimeout(r, 120)); setFrame(v, v.videoWidth, v.videoHeight);
    } finally { s.getTracks().forEach((t) => t.stop()); }                                  // tek kare; paylaşım hemen biter
    if (alive) select();
  }
  async function paste() {
    for (const i of await navigator.clipboard.read()) { const t = i.types.find((x) => x.startsWith('image/')); if (t) { const b = await createImageBitmap(await i.getType(t)); setFrame(b, b.width, b.height); return select(); } }
    throw new Error('Panoda görüntü yok.');
  }
  function select() {
    const mark = el('div', { style: 'position:absolute;border:2px solid var(--accent);background:#ff9d5c22;pointer-events:none;display:none;border-radius:4px' }), wrap = el('div', { style: 'position:relative' }, frame, mark); let a = null, r = null;
    const at = (e) => { const b = frame.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - b.left) / b.width)), Math.max(0, Math.min(1, (e.clientY - b.top) / b.height))]; };
    frame.onpointerdown = (e) => { a = at(e); frame.setPointerCapture(e.pointerId); };
    frame.onpointermove = (e) => { if (!a) return; const b = at(e); r = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])]; Object.assign(mark.style, { display: 'block', left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${r[2] * 100}%`, height: `${r[3] * 100}%` }); };
    frame.onpointerup = () => { a = null; if (r && r[2] * frame.width > 12 && r[3] * frame.height > 8) run(read({ x: r[0] * frame.width, y: r[1] * frame.height, w: r[2] * frame.width, h: r[3] * frame.height })); };
    box.replaceChildren(el('div.row', { style: 'margin-bottom:10px' }, el('p', { style: 'margin:0;flex:1' }, 'Merak ettiğin bölgeyi sürükleyerek seç.'), btn('Tamamı', () => run(read({ x: 0, y: 0, w: frame.width, h: frame.height })), '.sm'), btn('Başka pencere', intro, '.sm')), wrap);
  }
  async function read(reg) {
    const crop = el('canvas', { width: reg.w, height: reg.h, style: 'max-width:100%;max-height:230px;border-radius:10px;border:1px solid var(--line)' }); crop.getContext('2d').drawImage(frame, reg.x, reg.y, reg.w, reg.h, 0, 0, reg.w, reg.h);
    const text = el('textarea.field', { rows: 5, 'aria-label': 'Okunan metin' }), head = el('div'), cards = el('div'), st = el('p', {}, 'Okunuyor…'), deep = el('div.row', { style: 'margin:10px 0' });
    box.replaceChildren(el('div.row', { style: 'margin-bottom:10px' }, btn('Başka bölge', select, '.sm'), btn('Başka pencere', intro, '.sm')), crop, head, st, text, deep, el('h3', {}, 'Şunu da merak edebilirsin'), cards);
    ctx.scan(6000);
    const card = (c) => el('div.item', {}, el('button.pick', { onclick: () => go(c) }, c.q, el('small', {}, c.why)), el(`span.tag.${c.tag}`, {}, TAG[c.tag]));
    const go = (c) => { if (c.go === 'dunya') return ctx.stage.open('dunya', c.arg); if (c.go) return ctx.openPanel(c.go); if (c.note) return ctx.call('chat.send', { text: `not al: ${c.note}: ${text.value.slice(0, 200).replace(/\s+/g, ' ')}` }).then(() => ctx.toast('Not alındı.')); document.body.classList.remove('wide'); run(ctx.call('chat.send', { text: c.q, attach: { label: 'Ekrandan okunan metin', text: text.value } })); };
    if (await installed()) { try { const r = await ocr(prepare(frame, reg), (p) => { st.textContent = `Okunuyor… %${Math.round(p * 100)}`; }); if (!alive) return; text.value = r.text; st.textContent = r.text ? (r.confidence < 60 ? 'Yazı zor okundu; yanlışları düzeltebilirsin.' : 'Okundu. Gerekirse düzelt.') : 'Bu bölgede yazı bulamadım.'; } catch (e) { st.textContent = `Okunamadı: ${e.message || e}`; } }
    else st.textContent = 'Yazı okuma kurulu değil; Panel > GAMM bölümünden kurabilirsin. Metni elle yazabilir ya da görüntüyü modele sorabilirsin.';
    const quick = async () => { const r = await ctx.call('curiosity.quick', { text: text.value }); cards.replaceChildren(...(r.cards.length ? r.cards.map(card) : [el('p', {}, 'Yerel kart çıkmadı. Modele sorabilirsin.')])); };
    text.onchange = () => run(quick()); await quick();
    const ask = (image) => run((async () => {
      head.replaceChildren(el('p', {}, 'Model bakıyor…')); let img = '';
      if (image) { const k = Math.min(1, 1280 / Math.max(reg.w, reg.h)), c = el('canvas', { width: Math.max(1, reg.w * k), height: Math.max(1, reg.h * k) }); c.getContext('2d').drawImage(crop, 0, 0, c.width, c.height); img = c.toDataURL('image/jpeg', .85).split(',')[1]; }
      try { const r = await ctx.call('curiosity.look', { text: text.value, image: img }); head.replaceChildren(el('h2', {}, r.topic || 'Konu bulunamadı'), el('p', {}, r.summary), el('span.tag.cikarim', {}, `${ctx.provider(r.provider)} yorumu, doğrulanmadı`)); cards.prepend(...r.cards.map(card)); } catch (e) { head.replaceChildren(); throw e; }
    })());
    deep.append(btn('Modele sor', () => ask(false), '.main'), btn('Görüntüyle birlikte sor', () => ask(true)));
  }
  intro(); return () => { alive = false; };
}
