import { $, el, rich, toast } from './dom.js';
import * as net from './net.js';
import * as panels from './panels.js';
import { Camera } from './camera.js';
import { CoreVoice, Tts } from './tts.js';
import { Voice } from './voice.js';
import * as stage from './stage.js';
import { eldeki } from './eldeki.js';
import { Hands } from './hands.js';
import { Ek } from './ek.js';
import { Misafir } from './misafir.js';
import { WebAra } from './web-ara.js';
import { Arama } from './arama.js';
import { Kose } from './kose.js';
import { PcGoz } from './goz.js';
import { Altyazi } from './altyazi.js';

const B = document.body.dataset;
const ctx = { prefs: {}, choices: {}, persona: null };
let orb = null, live = null, session = null, core = 'idle', approvals = [], lastRoute = null, brain = null;

// ---------- durum: çekirdek + yerel ses + kamera tek yerde birleşir ----------
const altyazi = new Altyazi();
const tts = new Tts({ core: new CoreVoice(net.call), onLine: (l) => altyazi.show(l) }); tts.onFail = (why) => toast(`Sesim çıkmıyor: ${why}. “Sesini duyamıyorum” de ya da Sorun gider’den dene.`);
let demo = null, wake = { on: false, awake: true, game: false, phrase: '' };
let takildi = '';      // donma olursa nöbetçi nedenini buraya yazar
function paint() {
  document.body.classList.toggle('asking', approvals.length > 0);
  const s = demo || (core === 'alert' ? 'alert' : voice.vad.active && voice.on && wake.awake ? 'listening' : tts.speaking ? 'speaking' : core === 'idle' && live ? 'thinking' : core);
  B.state = s; orb?.setState(s);
  document.body.classList.toggle('busy', !!live);
  $('status').textContent = !net.online ? (takildi ? `Arka plan takıldı, yeniden başlatıyorum. (${takildi})` : 'Çekirdeğe bağlanılıyor…') : { listening: 'Dinliyorum', thinking: 'Düşünüyorum', speaking: '', scanning: 'Tarıyorum', alert: '', idle: !voice.on ? '' : voice.ext ? 'Telefondan dinliyorum, bu bilgisayarın mikrofonu kapalı' : wake.awake ? 'Konuşabilirsin' : `Uykuda. “${wake.phrase}” de` }[s];
}
ctx.demoState = (s, ms = 3500) => { demo = s; paint(); clearTimeout(ctx.demoT); ctx.demoT = setTimeout(() => { demo = null; paint(); }, ms); };

// ---------- küre: yüklenemezse/bozulursa CSS küre; asistan etkilenmez ----------
let kurNo = 0, kurTm = 0;
/** Ekran kartı düşüp dönmediyse küre yeni tuvalle baştan kurulur; art arda düşerse bırakılır. */
function yeniKure() { if (!orb?.lost || kurNo > 5) return; const c = $('orb-canvas'), y = c.cloneNode(); orb.kapat(); c.replaceWith(y); startOrb(); }
async function startOrb() {
  try {
    const { Orb } = await import('./orb.js');
    orb = new Orb($('orb-canvas'), {
      onLost: () => { B.orb = 'css'; report('orb', false, 'WebGL bağlamı kayboldu'); clearTimeout(kurTm); kurTm = setTimeout(yeniKure, 4000 * ++kurNo); },
      onBack: () => { B.orb = 'gl'; report('orb', true); },
    });
    orb.sound = () => (tts.speaking ? tts.sound() : voice.on && wake.awake && voice.vad.active ? [orb.level * .7, orb.level, orb.level * .6] : null);
    B.orb = 'gl'; orb.setLook({ core: 'kure', ring: 'halka', color: '#ff9d5c', ...ctx.prefs }); paint();
  } catch (e) { orb = null; B.orb = 'css'; console.warn('3B küre yok, sade küre kullanılıyor:', e.message); report('orb', false, e.message); }
}
const report = (part, ok, why = '') => net.call('visual.report', { part, ok, why }).catch(() => {});

// ---------- kamera ----------
const dock = () => { if (orb) orb.docked = camera.state !== 'off' || !!stage.name(); };
const camera = new Camera($('cam'), { onState(state, error) {
  B.cam = state; dock(); if (state !== 'live') { hands.stop(); goz?.kapat(false); }
  $('cam-live').hidden = state !== 'live'; $('cam-btn').setAttribute('aria-pressed', String(state !== 'off'));
  if (error) toast(error);
  report('camera', !error, error);
} });
async function openCamera() {
  if (camera.state !== 'off') return camera.state === 'live';
  try { if (!await net.call('camera.request')) { toast('Kamera izni kapalı. Gizlilik panelinden açabilirsin.'); return false; } } catch (e) { toast(e.message); return false; }
  await camera.open(); return camera.state === 'live';
}
// Kamera modu: ekranda yalnızca görüntü, köşede küre ve köşe kartları kalır. Esc ya da "kamera modundan çık".
async function cameraMode(on) {
  if (on) { stage.close(); panels.show(null, false); await camera.open(); if (camera.state !== 'live') return; }
  if (!on) goz?.kapat(false); B.mode = on ? 'kamera' : ''; net.call('shell.full', { on }).catch(() => {}); if (!on) camera.close();
}
let goz = null;
$('mode-exit').onclick = () => cameraMode(false);
$('cam-btn').onclick = () => (camera.state === 'off' ? openCamera() : camera.close());
const hands = new Hands({ video: $('cam'), openCamera, onError: toast, onMissing: () => panels.show('gamm'), target: () => stage.api(), call: net.call, onChange: () => ctx.redrawMenu?.(), onAction(k) {
  toast(k.ad); if (k.eylem.soyle) net.call('chat.send', { text: k.eylem.soyle }).catch((e) => toast(e.message));
  if (k.eylem.yap === 'sustur') stop(); if (k.eylem.yap === 'mikrofon') $('mic').click();
} });

// ---------- ses ----------
const voice = new Voice(tts, {
  onState(on, error) { $('mic').setAttribute('aria-pressed', String(on && !voice.ext)); $('mic').disabled = on && voice.ext; if (error) toast(error); paint(); },
  onLevel(l) { if (orb) orb.level = l; },
});
$('mic').onclick = () => (voice.on ? voice.stop() : voice.start());
setInterval(paint, 120);
let nabiz = performance.now(); setInterval(() => { const n = performance.now(), ms = n - nabiz - 500; nabiz = n; if (ms > 1500 && ms < 600000 && !document.hidden) net.call('doctor.lag', { ms, during: `${B.state}${voice.on ? ', mikrofon açık' : ''}${B.stage ? `, ${B.stage}` : ''}` }).catch(() => {}); }, 500);      // pencere takıldıysa Sorun gider'de görünsün

// ---------- sohbet ----------
const stream = $('stream');
const atEnd = () => stream.scrollHeight - stream.scrollTop - stream.clientHeight < 80;
const WHY = { uzun: 'Çok uzun', kisa: 'Çok kısa', resmi: 'Fazla resmî', yanlis: 'Yanlış bilgi', arac: 'Yanlış iş yaptı' };
function votes(mid) {
  const send = (good, reason) => net.call('trace.vote', { mid, good, reason }).then(() => box.replaceChildren(el('small', {}, good ? 'Teşekkürler.' : 'Not ettim.')), (e) => toast(e.message)), b = (t, l, f) => el('button', { type: 'button', title: l, 'aria-label': l, onclick: f }, t), box = el('span.oy', {}, b('👍', 'İyi cevap', () => send(true)), b('👎', 'Kötü cevap', () => box.replaceChildren(...Object.entries(WHY).map(([k, l]) => b(l, l, () => send(false, k)))))); return box;
}
function add(role, text, { status = 'ok', provider, mid } = {}) {
  const stick = atEnd(), n = el(`div.msg.${role}${status === 'ok' ? '' : `.${status}`}`, {}, role === 'user' ? text : rich(text));
  if (provider) n.append(via(provider)); if (mid && role === 'assistant' && NAMES[provider]) n.append(votes(mid));
  stream.append(n); if (stick || role === 'user') stream.scrollTop = stream.scrollHeight;
  return n;
}
const NAMES = { groq: 'Groq', gemini: 'Gemini', ollama: 'Ollama, yerel' };
const via = (p) => (NAMES[p] ? el('span.via', {}, NAMES[p]) : '');
ctx.loadChat = (id, msgs) => { session = id; live = null; tts.stop(); stream.replaceChildren(); msgs.forEach((m) => add(m.role, m.text, { ...m, mid: m.id })); stream.scrollTop = stream.scrollHeight; };

function send() {
  const text = $('input').value.trim(), images = ek.al();
  if (!text && !images.length) return;
  tts.stop();
  net.call('chat.send', { text, images }).then(() => { $('input').value = ''; ek.yolda(); grow(); }, (e) => { ek.geri(); toast(e.message); });
}
const ek = new Ek({ kutu: $('bar'), dugme: $('ek'), toast, serbest: () => !stage.name() });
$('bar').onsubmit = (e) => { e.preventDefault(); if (live && !$('input').value.trim() && !ek.liste.length) stop(); else send(); };
const stop = () => { tts.stop(); net.call('chat.stop').catch(() => {}); };
const grow = () => { const i = $('input'); i.style.height = 'auto'; i.style.height = `${i.scrollHeight}px`; };
$('input').oninput = grow;
$('input').onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } };
addEventListener('keydown', (e) => { if (e.key === 'Escape') { if (B.mode === 'kamera') { cameraMode(false); return; } if (live || tts.busy) stop(); else if (document.body.classList.contains('drawer')) panels.show(null, false); else stage.close(); } });
$('new').onclick = () => net.call('chat.new').then(() => ctx.loadChat(null, []), (e) => toast(e.message));

net.on('chat.user', (d) => { tts.stop(); if (session !== null && d.session !== session) stream.replaceChildren(); session = d.session; ek.goster(add('user', d.text)); });
net.on('chat.start', (d, ev) => { live = { id: ev.corr, text: '', node: null, due: false }; paint(); });
net.on('chat.token', (d, ev) => {
  if (live?.id !== ev.corr) return;
  live.text += d.text; tts.feed(d.text);
  if (live.due) return;                                      // kare başına en çok bir çizim
  live.due = true; const l = live;
  requestAnimationFrame(() => { l.due = false; if (l.done) return; const stick = atEnd(); l.node ??= add('assistant', ''); l.node.replaceChildren(...rich(l.text)); if (stick) stream.scrollTop = stream.scrollHeight; });
});
net.on('chat.done', (d, ev) => {
  if (live?.id !== ev.corr) return;
  const l = live; l.done = true; live = null; l.node?.remove();
  if (d.text) add('assistant', d.text, { status: d.status, mid: d.mid, provider: lastRoute?.corr === ev.corr ? lastRoute.provider : null });
  if (d.status === 'ok') tts.flush(); else tts.stop();
  paint();
});
net.on('route.decided', (d, ev) => { if (d.classes?.includes('misafir')) return; lastRoute = { ...d, corr: ev.corr }; chip(); });
net.on('state.changed', (d) => { core = d.state; paint(); if (d.state === 'alert') setTimeout(() => { if (core === 'alert') { core = 'idle'; paint(); } }, 4000); });
const setWake = (w) => { wake = w; voice.asleep = !w.awake; if (orb) orb.game = w.game; document.body.classList.toggle('oyunda', w.game); paint(); };
net.on('wake.changed', setWake);
net.on('voice.error', (d) => toast(d.message));
net.on('learn.changed', (d) => { if (d.state === 'ariyor') ctx.demoState('scanning', 50000); else { clearTimeout(ctx.demoT); demo = null; paint(); } });
net.on('agent.report', (d) => { if (!document.hasFocus() && globalThis.Notification?.permission === 'granted') new Notification(d.title, { body: d.text, silent: true }); });
net.on('settings.changed', (d) => { if (d.what === 'mode') panels.refreshGamm(); });
let ders = false; net.on('study.changed', () => { net.call('study.view').then((v) => { ders = v.timer.mod === 'calis'; }, () => {}); });
net.on('bridge.message', (d) => { if (ders) return;      // çalışırken bölünmez; kimin yazdığı molada söylenir
  const t = `${d.who} sana yazdı (${d.where})`; toast(t); if (!document.hasFocus() && globalThis.Notification?.permission === 'granted') new Notification('GAMM', { body: t, silent: true }); });
net.on('ui.command', (d) => {
  if (d.name === 'chat.reload' && session === d.session) net.call('archive.open', { id: d.session }).then((m) => ctx.loadChat(d.session, m), () => {});
  if (d.name === 'held.look') held.look(); if (d.name === 'voice.reset') tts.reset();
  if (d.name === 'hands.set') { if (!d.on) hands.stop(); else hands.start(d.desk); }
  if (document.hidden) return;
  if (d.name === 'camera.open') camera.open(); if (d.name === 'stage.open') stage.open(d.stage, d.arg); if (d.name === 'camera.close') camera.close(); if (d.name === 'camera.mode') cameraMode(d.on); if (d.name === 'pc.scan') { if (d.on) goz?.ac(); else goz?.kapat(); } if (d.name === 'pc.look') goz?.look(d.q); if (d.name === 'corner.set') kose.set(d.corners); if (d.name === 'panel.open') panels.show(d.panel);
});

// ---------- onay ----------
function drawApproval() {
  const a = approvals[0], box = $('approval');
  box.hidden = !a; if (!a) return;
  if (box.dataset.id === a.id) return;
  box.dataset.id = a.id;
  const picks = (a.extras || []).map((x) => { const c = el('input', { type: 'checkbox', value: x.id }); return [c, el('label', { style: 'display:block' }, c, ` Şunu da ekle: ${x.label}`), el('details', {}, el('summary', {}, 'Ne eklenecek?'), el('pre', {}, x.preview))]; });
  const reply = (choice) => { net.call('approval.answer', { id: a.id, choice, extra: picks.filter(([c]) => c.checked).map(([c]) => c.value) }).catch((e) => toast(e.message)); };
  box.replaceChildren(el('h2', {}, a.title), el('p', {}, a.detail),
    a.image ? el('img', { src: `data:image/${a.image.startsWith('iVBOR') ? 'png' : 'jpeg'};base64,${a.image}`, alt: 'Gidecek görüntü', style: 'max-width:100%;max-height:260px;border-radius:8px' }) : '',
    a.preview ? el('details', { open: a.kind === 'send' || a.kind === 'diff' }, el('summary', {}, { send: 'Gönderilecek mesaj', diff: 'Değişiklik' }[a.kind] || 'Gidecek metni gör'), el('pre', {}, a.preview)) : '',
    ...picks.flatMap(([, l, d]) => [l, d]),
    el('div.row', { style: 'margin-top:12px' }, a.options.map((o, i) => el(`button.btn${i || a.kind === 'privacy' ? '' : '.main'}`, { type: 'button', onclick: () => reply(o.id) }, o.label))));
}
net.on('approval.request', (d, ev) => { approvals.push({ ...d, id: ev.id }); drawApproval(); if (ctx.inCall?.()) tts.say(`${d.speech} ${d.spoken ? 'Evet onaylıyorum ya da hayır istemiyorum deyin.' : ctx.webara.live ? 'Bunun için telefondaki onay düğmesine basın.' : 'Bunun için ekrandaki düğmeye basın.'}`); else if (voice.on && tts.able && !tts.busy) tts.say('Ekrandan onayınızı bekliyorum.'); });
net.on('approval.unclear', (d) => { if (ctx.inCall?.()) tts.say(d.text); });
ctx.waiting = () => approvals;
net.on('approval.closed', (d) => { approvals = approvals.filter((a) => a.id !== d.id); drawApproval(); });

// ---------- eşitleme ----------
let locked = false;
function chip() {
  const ready = brain?.providers.some((p) => !p.problem), c = $('route');
  const p = lastRoute?.provider;
  c.dataset.kind = !net.online || !ready ? 'bad' : locked || brain.route === 'local' || p === 'ollama' ? 'local' : 'cloud';
  $('route-text').textContent = !net.online ? 'Bağlantı yok' : !ready ? 'Model kurulu değil' : locked ? 'Kilitli, yalnızca yerel' : p ? NAMES[p] : { auto: 'Otomatik', local: 'Yalnızca yerel', groq: 'Groq', gemini: 'Gemini' }[brain.route];
}
ctx.applyBrain = (b) => { brain = b; lastRoute = null; chip(); };
const held = ctx.held = eldeki(ctx);
Object.assign(ctx, { provider: (p) => ({ groq: 'Groq', gemini: 'Gemini', ollama: 'Ollama' }[p] || 'Model'), call: net.call, on: net.on, toast, camera, openCamera, hands, tts, stage, prefer: () => ctx.prefs, setPref: (d) => net.call('prefs.set', d).then((p) => { ctx.applyPrefs(p); ctx.redrawMenu(); }, (e) => toast(e.message)),
  subtitle: (text, dur) => altyazi.show(text ? { text, dur, at: 0 } : null),
  scan: (ms = 2500) => ctx.demoState('scanning', ms), onStage: () => { dock(); }, openPanel: (t) => panels.show(t) });
ctx.applyPrefs = (p) => { ctx.prefs = p; document.documentElement.style.setProperty('--accent', p.color); tts.enabled = p.speak; altyazi.on = p.subtitle; if (!p.subtitle) altyazi.show(null); if (!p.speak) tts.stop(); orb?.setLook(p); };
ctx.applyPersona = () => { tts.rate = .95 + ctx.persona.value.pace / 400; };
ctx.hasVoice = () => !!tts.core.ready || !!tts.voice;
net.on('hello', (d) => {
  if (d.wake) setWake(d.wake);
  if (d.update) panels.setUpdate(d.update);
  if (takildi) { toast(`Takıldım ama toparladım. (${takildi})`); takildi = ''; } ctx.mode = d.mode; ctx.choices = d.choices; tts.core.ready = !!d.tts; if (d.tts) tts.core.hazirla(); ctx.persona = d.persona; locked = d.privacy.lock; approvals = d.approvals;
  $('approval').dataset.id = ''; ctx.applyPrefs(d.prefs); kose.set(d.prefs.corners); ctx.applyPersona(); ctx.applyBrain(d.brain); ctx.loadChat(d.session, d.messages); drawApproval(); paint(); stage.kaldigi();
});
addEventListener('gamm-takildi', (e) => { takildi = String(e.detail || '').slice(0, 260); paint(); });
net.on('offline', () => { approvals = []; drawApproval(); live = null; chip(); paint(); });
net.on('privacy.changed', (d) => { locked = d.lock; chip(); });
net.on('health.changed', (d) => { for (const h of d.items) { const p = brain?.providers.find((x) => x.id === h.id); if (p) p.problem = h.problem; } chip(); });
$('route').onclick = () => panels.show('gizlilik');

panels.init(ctx); stage.init(ctx); ctx.tts = tts; ctx.voice = voice; new Arama(ctx); ctx.webara = new WebAra(ctx); new Misafir(ctx); ctx.inCall = () => (ctx.webara.live && ctx.webara.id !== 'es') || document.body.classList.contains('gorusmede'); const kose = new Kose(ctx); goz = new PcGoz(ctx, cameraMode); ctx.shellFront = () => net.call('shell.front').catch(() => {});
new ResizeObserver(() => { stream.scrollTop = stream.scrollHeight; }).observe(stream);
net.connect();
startOrb();
$('input').focus();
