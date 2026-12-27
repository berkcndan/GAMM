// Tek çekmece, altı sekme. İçerik yalnızca açıkken istenir.
import { seal, unseal } from './tasima.js';
import { $, btn, el, seg, toast } from './dom.js';
import { call, on } from './net.js';
import { arkadas } from './panel-arkadas.js';
import { uyan } from './panel-uyan.js';
import { privacy } from './panel-privacy.js';
import { bridges, people } from './panel-people.js';

let tab = 'arsiv', open = false, ctx = null;
export const day = (t) => new Date(t * 1000).toLocaleString('tr-TR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const act = (p) => p.catch((e) => toast(e.message));

export function init(c) {
  ctx = c;
  $('open-panel').onclick = () => show(tab, !open);
  $('close-panel').onclick = () => show(tab, false);
  document.querySelectorAll('[data-tab]').forEach((b) => { b.onclick = () => show(b.dataset.tab); });
  on('memory.changed', (d) => { if ((d.what === 'archive') === (tab === 'arsiv')) refresh(['arsiv', 'hafiza']); });
  on('privacy.changed', () => refresh(['gizlilik'])); on('health.changed', () => refresh(['gizlilik']));
  on('setup.progress', (p) => {
    const same = progress?.part === p.part && progress.state === p.state; progress = p; const t = document.getElementById(`kur-${p.part}`), m = document.getElementById(`kurm-${p.part}`);
    if (same && t && m) { t.textContent = p.text; m.style.width = `${p.percent || 0}%`; } else refresh(['gamm']);
    if (p.state !== 'run') { toast(p.text); act(call('setup.view').then((d) => { ctx.tts.core.ready = d.tts; })); }
  });
  on('remind.changed', () => refresh(['gamm']));
  on('update.changed', setUpdate); $('update').onclick = () => show('gamm');
  on('pool.changed', () => refresh(['kisiler']));
  on('people.changed', () => refresh(['kisiler'])); on('bridge.status', () => refresh(['kopruler']));
}
export const refreshGamm = () => refresh(['gamm']);
function refresh(tabs) { if (open && tabs.includes(tab) && !$('tab').contains(document.activeElement?.closest('input,textarea'))) show(tab); }

export async function show(name, on = true) {
  name = TABS[name] ? name : tab;
  const switched = name !== tab; tab = name; open = on;
  $('drawer').classList.toggle('open', on); $('drawer').inert = !on; document.body.classList.toggle('drawer', on);
  $('open-panel').setAttribute('aria-expanded', String(on));
  if (!on) return;
  document.querySelectorAll('[data-tab]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
  try {
    const nodes = await TABS[name](), y = $('tab').scrollTop;
    if (tab !== name) return;
    $('tab').replaceChildren(...nodes.flat().filter(Boolean)); $('tab').scrollTop = switched ? 0 : y;
  } catch (e) { $('tab').replaceChildren(el('p.bad', {}, e.message)); }
}

let progress = null;
/** Yerel özellikler: tek düğmeyle kurulum. */
async function setup() {
  const d = await call('setup.view'), row = (p) => {
    const run = progress?.part === p.id && progress.state === 'run' ? progress : d.busy === p.id ? { text: 'Sürüyor…', percent: 0 } : null, err = progress?.part === p.id && progress.state === 'error' ? progress.text : '';
    return el('div.item', {}, el('div', {}, p.label, el('small', { className: p.ready ? 'good' : err ? 'bad' : '', id: `kur-${p.id}` }, run ? run.text : err || (p.ready ? 'Kurulu' : p.about)), run ? el('div.meter', {}, el('i', { id: `kurm-${p.id}`, style: `width:${run.percent || 0}%` })) : ''),
      run ? el('button.btn.sm', { onclick: () => act(call('setup.cancel')) }, 'Durdur') : p.ready ? '' : el('button.btn.sm', { disabled: !!d.busy, onclick: () => act(call('setup.install', { part: p.id }).then(() => show('gamm'))) }, 'Kur'));
  };
  const V = { derin: 'Derin', tok: 'Tok', sakin: 'Sakin', net: 'Net', canli: 'Canlı', eski: 'Eski ses' }, dinle = (v) => { ctx.tts.stop(); ctx.tts.core.load('İyi akşamlar efendim. Bütün sistemler hazır, sizi dinliyorum.', ctx.tts.rate, v).then((b) => ctx.tts.core.play(b, 0, () => {}), (e) => toast(e.message)); };
  const ses = d.natural ? [el('h3', {}, 'GAMM’ın sesi'), seg(Object.entries(V), ctx.prefs.voice, (voice) => act(call('prefs.set', { voice }).then((n) => { ctx.applyPrefs(n); dinle(voice === 'eski' ? '' : voice); show('gamm'); }))), el('p', { style: 'margin-top:6px' }, 'Dokununca seçilir ve bir cümle söyler.')] : [];
  return [...ses, el('h3', {}, 'Yerel özellikler'), el('p', {}, 'Bir kez iner, sonra internetsiz çalışır. İnerken hiçbir verin gitmez.'), ...d.parts.map(row)];
}

let upd = null; const UPD = { iniyor: 'İniyor…', deneniyor: 'Yeni sürüm sınanıyor…', yeniden: 'Yeniden başlıyor…' };
export function setUpdate(u) { const fresh = u.new && u.new !== upd?.new; upd = u; document.getElementById('update').hidden = !u.new; refresh(['gamm']); if (fresh) toast(`GAMM ${u.new} hazır.`); }
function updateBox() {
  const u = upd; if (!u) return []; const busy = UPD[u.state];
  return [el('h3', {}, 'Güncelleme'), el('div.item', {}, el('div', {}, u.new ? `GAMM ${u.new} hazır` : `Sürüm ${u.now}`, el('small', { className: u.state === 'hata' ? 'bad' : '' }, busy || u.why || (u.new ? `Şu an ${u.now}. ${(u.size / 1048576).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} MB` : u.allowed ? 'Açılışta kendiliğinden denetlenir' : 'Otomatik denetim kapalı')), u.notes.length ? el('ul', {}, u.notes.map((n) => el('li', {}, n))) : '', u.new && u.edited ? el('small.bad', {}, 'Yama atölyesiyle yaptığın değişiklikler silinir.') : ''),
    busy ? '' : u.new && u.full ? btn('Tam kurulumu indir', () => window.open(u.full, '_blank', 'noopener'), '.sm.main') : u.new ? btn('Güncelle', () => act(call('update.apply')), '.sm.main') : btn('Denetle', () => act(call('update.check').then((x) => { setUpdate(x); if (!x.new) toast('Güncelsin.'); })), '.sm'))];
}

const TABS = {
  async arsiv() {
    const list = el('div'), box = el('input.field', { type: 'search', placeholder: 'Sohbet, not ve kararlarda ara' });
    const openChat = (id) => act(call('archive.open', { id }).then((m) => ctx.loadChat(id, m)));
    const fill = async () => {
      const r = await call('archive.list', { q: box.value });
      const names = { note: 'Not', decision: 'Karar', faded: 'Eski bilgi', user: 'Sen', assistant: 'GAMM' };
      const rows = r.hits
        ? r.hits.map((h) => el('div.item', {}, el('button.pick', { onclick: () => h.session && openChat(h.session) }, h.text.slice(0, 200), el('small', {}, `${names[h.kind]} · ${day(h.ts)}`))))
        : r.sessions.map((s) => el('div.item', {}, el('button.pick', { onclick: () => openChat(s.id) }, s.title || 'Adsız', el('small', {}, s.summary || `${s.count} mesaj · ${day(s.last)}`)),
          el('button.btn.sm', { onclick: () => act(call('archive.delete', { id: s.id })) }, 'Sil')));
      list.replaceChildren(...(rows.length ? rows : [el('p', {}, box.value ? 'Eşleşen kayıt yok.' : 'Henüz sohbet yok. Yazdığın ilk mesaj burada saklanacak.')]));
    };
    let t; box.oninput = () => { clearTimeout(t); t = setTimeout(() => act(fill()), 180); };
    await fill(); const pw = el('input.field', { type: 'password', placeholder: 'Parola belirle', 'aria-label': 'Parola' }), file = el('input', { type: 'file', accept: '.gamm', style: 'display:none', onchange: () => act((async () => { const r = await call('session.import', { data: await unseal(await file.files[0].arrayBuffer(), pw.value) }); ctx.loadChat(r.id, r.messages); toast('Sohbet açıldı, kaldığın yerden sürdürebilirsin.'); show('arsiv'); })().finally(() => { file.value = ''; })) });
    return [box, el('details', { style: 'margin:12px 0' }, el('summary', {}, 'Başka cihazda sürdür'), el('p', { style: 'margin-top:8px' }, 'Açık sohbet parolanla şifrelenmiş tek bir dosya olur. Diğer bilgisayardaki GAMM’da aynı parolayla aç.'), pw, el('div.row', { style: 'margin-top:8px' }, btn('Dosyayı oluştur', () => act((async () => { const b = await seal(await call('session.export'), pw.value), a = el('a', { href: URL.createObjectURL(b), download: `sohbet-${new Date().toISOString().slice(0, 10)}.gamm` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); })()), '.sm.main'), btn('Dosya aç', () => file.click(), '.sm'), file)), list];
  },
  async hafiza() {
    const [m, g] = await Promise.all([call('memory.view'), call('learned.view')]), text = el('input.field', { placeholder: 'Yeni bilgi' });
    const kind = el('select.field.narrow', { 'aria-label': 'Tür' }, [['fact', 'Bilgi'], ['preference', 'Tercih'], ['dislike', 'Sevmediğim'], ['style', 'İletişim tarzı'], ['project', 'Proje'], ['note', 'Not'], ['decision', 'Karar']].map(([v, l]) => el('option', { value: v }, l)));
    const add = el('form.row', { onsubmit: (e) => { e.preventDefault(); text.blur(); act(call('memory.add', { kind: kind.value, text: text.value }).then(() => show('hafiza'))); } }, kind, text, el('button.btn', {}, 'Ekle'));
    return [add, el('h3', {}, m.name ? `${m.name} hakkında` : 'Senin hakkında'),
      m.cards.length ? '' : el('p', {}, 'Konuştukça dolacak. “hatırla: …” yazarak da ekleyebilirsin.'),
      ...m.cards.map((c) => el(`div.item${c.status === 'active' ? '' : '.faded'}`, {}, el('div', {}, c.text, el('small', {}, `${c.label}${c.source === 'inferred' ? ' · sohbetten çıkarıldı' : ''}${c.pinned ? ' · sabit' : c.status === 'faded' ? ' · solgun' : ''}`), el('div.meter', { title: `Güç %${Math.round(c.power * 100)}` }, el('i', { style: `width:${c.power * 100}%` }))),
        el('button.btn.sm', { onclick: () => act(call('memory.pin', { id: c.id, on: !c.pinned })) }, c.pinned ? 'Çöz' : 'Sabitle'),
        el('button.btn.sm', { onclick: () => act(call('memory.delete', { id: c.id, label: c.text })) }, 'Sil'))),
      el('h3', {}, 'Öğrendiklerim'), el('div.check', {}, el('input', { type: 'checkbox', id: 'ogren', checked: g.on, onchange: (e) => act(call('learned.set', { on: e.target.checked }).then(() => show('hafiza'))) }), el('label', { htmlFor: 'ogren' }, 'Öğrenme modu: araştırdığını aklında tutsun')),
      g.items.length ? '' : el('p', {}, 'Bilmediği bir şey sorulunca araştırır ve burada biriktirir. “Şunu araştır: …” ya da “Şunu bil: …” diyebilirsin.'),
      ...g.items.map((x) => el(`div.item${x.fresh ? '' : '.faded'}`, {}, el('details', { style: 'flex:1;min-width:0' }, el('summary', {}, x.q), el('p', { style: 'margin:6px 0' }, x.text), el('small', {}, `${x.by === 'sen' ? 'Sen öğrettin' : x.sources.map((s) => s.site).join(', ') || 'İnternetten'} · ${day(x.ts)}${x.fresh ? '' : ' · eskidi, sorarsan yeniden araştırır'}`)), el('button.btn.sm', { onclick: () => act(call('learned.drop', { id: x.id }).then(() => show('hafiza'))) }, 'Sil'))),
      el('h3', {}, 'Notlar ve kararlar'), m.notes.length ? '' : el('p', {}, '“not al: …” ya da “karar: …” yaz.'),
      ...m.notes.map((n) => el('div.item', {}, el('div', {}, n.text, el('small', {}, `${{ note: 'Not', decision: 'Karar', faded: 'Profilden süzüldü' }[n.kind]} · ${day(n.ts)}`)),
        el('button.btn.sm', { onclick: () => act(call('memory.delete', { what: 'note', id: n.id, label: n.text })) }, 'Sil')))];
  },
  async gamm() {
    const p = ctx.persona, v = p.value, set = (d) => act(call('persona.set', d).then((n) => { p.value = n; ctx.applyPersona(); show('gamm'); }));
    const area = el('textarea.field', { rows: 4, value: v.boundaries.join('\n'), placeholder: 'Her satıra bir sınır. Örn: Ailem hakkında yorum yapma', 'aria-label': 'Sınırlar' });
    area.onchange = () => set({ boundaries: area.value.split('\n') });
    const s = ctx.prefs, pref = (d) => act(call('prefs.set', d).then((n) => { ctx.applyPrefs(n); show('gamm'); }));
    const N = { kure: 'Küre', kristal: 'Kristal', dugum: 'Düğüm', kafes: 'Kafes', bulut: 'Bulut', yok: 'Yok', halka: 'Halka', dalga: 'Dalga', yorunge: 'Yörünge', sakin: 'Sakin', canli: 'Canlı' };
    const row = (t, k) => [el('h3', {}, t), seg(ctx.choices[k].map((x) => [x, N[x]]), s[k], (x) => pref({ [k]: x }))];
    const mode = ctx.mode;
    return [...updateBox(), el('h3', {}, 'Çalışma profili'), seg(Object.entries(mode.all).map(([k, m]) => [k, m.label]), mode.name, (name) => act(call('mode.set', { name }).then(() => { mode.name = name; show('gamm'); }))), el('p', { style: 'margin-top:6px' }, `${mode.all[mode.name].about}. Model rotasını değiştirmez.`), el('h3', {}, 'Kişilik'), seg(Object.entries(p.presets), v.preset, (preset) => set({ preset })),
      ...Object.entries(p.sliders).map(([k, label]) => el('label.slide', {}, label, el('input', { type: 'range', min: 0, max: 100, step: 5, value: v[k], onchange: (e) => set({ [k]: +e.target.value }) }))),
      el('h3', {}, 'Sınırlar'), area,
      el('h3', {}, 'Ses'), seg([[true, 'Cevapları oku'], [false, 'Sessiz']], s.speak, (speak) => pref({ speak })), el('div', { style: 'height:8px' }), seg([[true, 'Altyazı açık'], [false, 'Altyazı kapalı']], s.subtitle, (subtitle) => pref({ subtitle })),
      ...(await setup(ctx)), ...(await uyan(ctx, show)), ...(await arkadas(show)),
      ...row('Küre çekirdeği', 'core'), ...row('Halka', 'ring'), ...row('Hareket', 'motion'),
      el('h3', {}, 'Renk'), el('input', { type: 'color', value: s.color, 'aria-label': 'Renk', onchange: (e) => pref({ color: e.target.value }) }),
      el('h3', {}, 'Durum tepkisini dene'), seg([['idle', 'Bekleme'], ['listening', 'Dinleme'], ['thinking', 'Düşünme'], ['speaking', 'Konuşma'], ['scanning', 'Tarama'], ['alert', 'Uyarı']], null, ctx.demoState)];
  },
  kisiler: () => people(ctx, show), kopruler: () => bridges(ctx, show), gizlilik: () => privacy(ctx, show),
};
