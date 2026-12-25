// Tartışma: kısa sesli turlar. Biri okunurken sıradaki çekirdekte hazırlanır.
import { btn, el } from '../dom.js';
export default async function (root, ctx, arg) {
  document.body.classList.add('wide'); const box = el('div.in'); root.append(el('div.sheet', {}, box)); let id = null, sides = [], alive = true, queue = [], busy = false, mute = false, list, stat, timer;
  const run = (p) => p.catch((e) => ctx.toast(e.message));
  function setup(topic = '') {
    const f = (ph, v = '') => el('input.field', { placeholder: ph, 'aria-label': ph, value: v, style: 'width:100%;margin-bottom:8px' }), t = f('Konu, örn: Uzaktan çalışma kalıcı olmalı', topic), a = f('Birinci görüş (boş bırakabilirsin)'), b = f('İkinci görüş (boş bırakabilirsin)');
    const r = el('select.field.narrow', { 'aria-label': 'Tur sayısı' }, [2, 3, 4].map((x) => el('option', { value: x, selected: x === 3 }, `${x} tur`)));
    box.replaceChildren(el('h2', {}, 'Tartışma'), el('p', {}, 'İki görüş kısa turlarla tartışır. İstediğin an araya girebilirsin.'), el('form', { onsubmit: (e) => { e.preventDefault(); run(begin(t.value, [a.value, b.value], +r.value)); } }, t, a, b, el('div.row', {}, r, el('button.btn.main', {}, 'Başlat'))));
  }
  async function begin(topic, s, rounds) {
    ctx.tts.stop(); queue = []; busy = false; id = null; const early = []; hold = early;
    const d = await ctx.call('debate.start', { topic, sides: s, rounds }); id = d.id; sides = d.sides; hold = null;
    list = el('div'); stat = el('p', { role: 'status' }, 'İlk söz hazırlanıyor…'); const say = el('input.field', { placeholder: 'Araya gir…', 'aria-label': 'Araya gir' });
    box.replaceChildren(el('div.row', {}, el('h2', { style: 'flex:1' }, topic), btn(mute ? 'Sesi aç' : 'Sessiz', (e) => { mute = !mute; e.target.textContent = mute ? 'Sesi aç' : 'Sessiz'; if (mute) ctx.tts.stop(); }, '.sm'), btn('Bitir', () => { run(ctx.call('debate.stop')); end(); setup(topic); }, '.sm')), list, stat,
      el('form.row', { onsubmit: (e) => { e.preventDefault(); const v = say.value.trim(); if (!v) return; say.value = ''; ctx.tts.stop(); clearTimeout(timer); queue = []; busy = false; list.append(el('div.turn.me', {}, el('small', {}, 'Sen'), v)); stat.textContent = 'Cevap hazırlanıyor…'; run(ctx.call('debate.say', { id, text: v })); } }, say, el('button.btn', {}, 'Söyle')));
    early.forEach((f) => f());
  }
  let hold = null;
  const end = () => { ctx.tts.stop(); clearTimeout(timer); id = null; };
  function next() {
    if (busy || !queue.length || !alive) return; const t = queue.shift(); busy = true; if (t.text) list.append(el(`div.turn${t.side ? '.b' : t.side === 0 ? '.a' : '.end'}`, {}, el('small', {}, t.side === undefined ? 'Özet' : sides[t.side]), t.text)); list.lastChild?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); stat.textContent = t.last ? '' : ' ';
    const voiced = !mute && ctx.tts.able, my = id, fin = () => { if (my !== id || !alive || !busy) return; busy = false; if (t.n) run(ctx.call('debate.heard', { id, n: t.n })); if (!queue.length && !t.last) stat.textContent = 'Sıradaki söz hazırlanıyor…'; next(); };
    if (voiced) { ctx.tts.pitch = t.side ? 1.09 : 1; ctx.tts.say(t.text); const poll = () => { if (!ctx.tts.busy) { ctx.tts.pitch = 1; fin(); } else timer = setTimeout(poll, 120); }; timer = setTimeout(poll, 300); } else timer = setTimeout(fin, 900 + t.text.split(/\s+/).length * 230);
  }
  const got = (f) => (hold ? hold.push(f) : f());
  const off = [ctx.on('debate.turn', (d) => got(() => { if (d.id === id) { queue.push(d); next(); } })), ctx.on('debate.done', (d) => got(() => { if (d.id !== id) return; if (d.error) { stat.textContent = d.error; return; } queue.push({ text: d.text, last: true }); next(); }))];
  const show = (a) => setup(a?.topic); setup(arg?.topic); if (arg?.topic) run(begin(arg.topic, [], 3));
  const done = () => { alive = false; off.forEach((f) => f()); end(); ctx.tts.pitch = 1; ctx.call('debate.stop').catch(() => {}); }; done.api = { show }; return done;
}
