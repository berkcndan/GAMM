// Gizlilik paneli: kilit, rota, bulut izinleri, izin matrisi, çıkış defteri, sağlık.
import { el, seg, toast } from './dom.js';
import { call } from './net.js';
import { day } from './panels.js';

const act = (p) => p.catch((e) => toast(e.message));
let editing = null;
export async function privacy(ctx, show) {
    const d = await call('privacy.view'), g = d.privacy, again = (p) => act(p.then(() => show('gizlilik')));
    const lv = { allow: 'Sormadan', ask: 'Sor', deny: 'Yasak' }, names = { groq: 'Groq', gemini: 'Gemini', ollama: 'Ollama', discord: 'Discord', usgs: 'USGS deprem', eonet: 'NASA olaylar', whatsapp: 'WhatsApp', instagram: 'Instagram' };
    const key = (p) => { const i = el('input.field', { type: 'password', placeholder: p.has_key ? 'Anahtar kayıtlı' : 'API anahtarı', 'aria-label': `${p.label} API anahtarı` });
      if (p.has_key && !editing === p.id) return el('div.row', { style: 'margin:6px 0' }, el('small.good', {}, 'Anahtar kayıtlı, yeniden girmene gerek yok'), el('button.btn.sm', { onclick: () => { editing = p.id; show('gizlilik'); } }, 'Değiştir'));
      return el('form.row', { style: 'margin:6px 0', onsubmit: (e) => { e.preventDefault(); i.blur(); editing = null; again(call('key.set', { provider: p.id, value: i.value }).then((b) => ctx.applyBrain(b))); } }, i, el('button.btn.sm', {}, p.has_key ? 'Değiştir' : 'Kaydet')); };
    return [el('div.row', {}, el(`button.btn${g.lock ? '.main' : ''}`, { onclick: () => again(call('privacy.lock', { on: !g.lock })) }, g.lock ? 'Dışarıya kapalı. Yeniden aç' : 'Dışarıya kapat')),
      el('p', { style: 'margin-top:8px' }, g.lock ? 'Hiçbir şey bu bilgisayardan çıkmaz; yalnızca Ollama kullanılır.' : 'Kapatırsan verdiğin bulut izinleri de geçici olarak durur.'),
      el('h3', {}, 'Rota'), seg([['auto', 'Otomatik'], ['groq', 'Groq'], ['gemini', 'Gemini'], ['local', 'Yalnızca yerel']], d.brain.route, (route) => again(call('route.set', { route }).then((b) => ctx.applyBrain(b)))),
      el('p', { style: 'margin-top:8px' }, 'Otomatik sıra: Groq, sonra Gemini, en son Ollama.'),
      ...d.brain.providers.map((p) => { const no = g.refused.includes(p.id), gr = g.grants[p.id], all = gr ? [...new Set([...gr.always, ...gr.session])] : [];
        return el('div.item', {}, el('div', {}, p.label, el('small', { className: p.problem ? 'bad' : 'good' }, p.problem || `Hazır · ${p.model}${p.latency_ms ? ` · ${p.latency_ms} ms` : ''}`), gr ? key(p) : '',
          gr ? el('small', {}, all.length ? `Sormadan gidebilir: ${all.map((c) => g.classes[c]).join(', ')}` : no ? 'Bu oturumda reddedildi, sormuyor' : 'İzin yok: her seferinde sorar') : el('small', {}, 'Veri bu bilgisayardan çıkmaz')),
        all.length ? el('button.btn.sm', { onclick: () => again(call('privacy.revoke', { dest: p.id })) }, 'İzni geri al') : no ? el('button.btn.sm', { onclick: () => again(call('privacy.ask_again', { dest: p.id })) }, 'Yeniden sor') : ''); }),
      ...['discord', 'whatsapp', 'instagram', 'usgs', 'eonet'].filter((x) => [...g.grants[x].always, ...g.grants[x].session].length).map((x) => el('div.item', {}, el('div', {}, names[x], el('small', {}, 'Bağlanabilir')), el('button.btn.sm', { onclick: () => again(call('privacy.revoke', { dest: x })) }, 'İzni geri al'))),
      el('h3', {}, 'İzin matrisi'), el('p', {}, 'GAMM’ın kendi önerileri ve uzaktan gelen istekler bu ayardan daha gevşek olamaz.'),
      ...d.permissions.map((a) => el('div.item', {}, el('div', {}, a.label, el('small', {}, `GAMM önerirse: ${lv[a.assistant]} · uzaktan: ${lv[a.remote]}`)),
        el('select.field.narrow', { 'aria-label': a.label, onchange: (e) => again(call('permission.set', { action: a.id, level: e.target.value })) }, ['allow', 'ask', 'deny'].filter((l) => a.floor === 'allow' || l !== 'allow').map((l) => el('option', { value: l, selected: l === a.level }, lv[l]))))),
      el('h3', {}, 'Dışarı çıkış defteri'), el('p', {}, 'Yalnızca hedef, veri türü ve boyut yazılır; içerik yazılmaz.'),
      d.audit.length ? '' : el('p', {}, 'Henüz hiçbir çıkış denemesi olmadı.'),
      ...d.audit.slice(0, 20).map((a) => el('div.item', {}, el('div', {}, `${names[a.dest] || a.dest}: ${a.classes.map((c) => g.classes[c] || c).join(', ')}`, el('small', { className: a.ok ? '' : 'bad' }, `${day(a.ts)} · ${a.ok ? `${a.bytes} bayt gitti` : `durduruldu: ${a.reason}`}`)))),
      el('h3', {}, 'Sağlık'), ...d.health.filter((h) => !d.brain.providers.some((p) => p.id === h.id)).map((h) => el('div.item', {}, el('div', {}, h.label, el('small', { className: h.problem ? 'bad' : 'good' }, h.problem || 'Çalışıyor'))))];
}
