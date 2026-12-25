// Telefonda açılan arama sayfası. Hesap yok, kayıt yok: anahtar karekodla gelir, bu telefonda kalır, sunucuya hiç gitmez.
import { ICE, Kilit, sdp, stretch, un64 } from './hat.js';
const $ = (i) => document.getElementById(i), NTFY = 'https://ntfy.sh/', KEY = 'gamm-hat', wait = (ms) => new Promise((r) => setTimeout(r, ms)), force = new URLSearchParams(location.search).has('telsiz');
let kilit, konu, call = '', pc, ac, mic, es, live = null, rec, talking = false, playing = 0, next = 0, nodes = new Set(), seen = new Set(), offerIn;
const show = (durum, baslik, yazi, ...b) => { document.body.dataset.durum = durum; $('baslik').textContent = baslik; $('yazi').textContent = yazi; $('dugmeler').replaceChildren(...b); }, button = (t, fn, c = '') => { const b = document.createElement('button'); b.textContent = t; b.className = c; b.onclick = fn; return b; };
const post = async (body, headers) => { const r = await fetch(NTFY + konu, { method: 'POST', body, headers }); if (!r.ok) throw new Error(r.status === 429 ? 'bildirim sunucusunun günlük sınırı doldu' : `sunucu hatası ${r.status}`); };
const send = async (o, c = call) => post(JSON.stringify({ c, f: 't', d: await kilit.pack(o, c, 't') }));
const parse = (hash) => Object.fromEntries(new URLSearchParams(hash.replace(/^#/, '')));

async function boot() {
  const h = parse(location.hash); let saved = null; try { saved = JSON.parse(localStorage.getItem(KEY)); } catch { /* bozuk kayıt */ }
  if (h.k && h.t) { saved = { k: h.k, t: h.t }; localStorage.setItem(KEY, JSON.stringify(saved)); history.replaceState(null, '', location.pathname + location.search); }      // anahtar adres çubuğunda ve geçmişte kalmasın
  if (!saved || !/^[\w-]{43}$/.test(saved.k) || !/^[\w-]{10,64}$/.test(saved.t)) return show('bos', 'Eşleşmemiş', 'Bilgisayarındaki GAMM’da Panel > GAMM > Beni ara bölümünü aç ve karekodu telefonunun kamerasıyla okut.');
  kilit = await Kilit.from(saved.k); konu = saved.t;
  if (h.k) { await send({ k: 'merhaba' }, 'es').catch(() => {}); return show('bos', 'Eşleşti', 'Mikrofona şimdi izin verirsen ilk aramada beklemezsin.', button('Mikrofona izin ver', async () => { try { (await navigator.mediaDevices.getUserMedia({ audio: true })).getTracks().forEach((t) => t.stop()); show('bos', 'Hazır', 'GAMM aradığında gelen bildirime bas, bu sayfa açılır.'); } catch { show('bos', 'İzin verilmedi', 'Tarayıcı ayarlarından bu sayfaya mikrofon izni ver.'); } }, 'ac')); }
  if (!/^[0-9a-f]{16}$/.test(h.c || '')) return show('bos', 'GAMM', 'Eşleşme tamam. GAMM aradığında gelen bildirime bas.');
  call = h.c; listen(); show('caliyor', 'GAMM arıyor', 'Efendim, sizinle konuşmak istiyor.', button('Reddet', async () => { await send({ k: 'hayir' }).catch(() => {}); stop('Reddedildi', ''); }), button('Aç', () => open().catch((e) => stop('Bağlanamadı', e.message)), 'ac'));
}
function listen() {
  const ready = new Promise((r) => { offerIn = r; }); listen.offer = ready; es = new EventSource(`${NTFY}${konu}/sse?since=10m`);
  let chain = Promise.resolve(); es.onmessage = (e) => { chain = chain.then(() => got(JSON.parse(e.data))).catch(() => {}); };
}
async function got(m) {
  if (m.event !== 'message' || seen.has(m.id)) return; seen.add(m.id);
  if (m.attachment) { const [c, f] = (m.attachment.name || '').split('-'); if (c !== call || f !== 'p' || live !== 'telsiz' || !m.attachment.url.startsWith(NTFY)) return; return play(await kilit.open(new Uint8Array(await (await fetch(m.attachment.url)).arrayBuffer()), call, 'p')); }
  const o = JSON.parse(m.message); if (o.c !== call || o.f !== 'p') return; const d = await kilit.unpack(o.d, call, 'p');
  if (d.k === 'teklif') offerIn(d.sdp); if (d.k === 'sus') quiet(); if (d.k === 'kapat') stop('Görüşme bitti', 'İyi günler efendim.', false);
}
async function open() {
  ac = new AudioContext(); await ac.resume(); show('baglaniyor', 'Bağlanıyor', 'Mikrofon izni istenirse izin ver.');
  try { mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); } catch { throw new Error('Mikrofon izni verilmedi. Tarayıcı ayarlarından izin verip bildirime yeniden bas.'); }
  navigator.wakeLock?.request('screen').catch(() => {}); const sdpIn = await Promise.race([listen.offer, wait(12000)]); if (!sdpIn) throw new Error('Bu arama artık geçerli değil. GAMM’dan yeniden aramasını iste.');
  if (!force && await direct(sdpIn)) { live = 'canli'; talk('Konuşabilirsin.'); return; }
  pc?.close(); pc = null; live = 'telsiz'; await send({ k: 'telsiz' }); talk('Telsiz düzeni: konuş, sus, cevabı bekle.'); radio();
}
async function direct(offer) {
  try {
    pc = new RTCPeerConnection({ iceServers: ICE }); const out = new Audio(); out.autoplay = true; out.playsInline = true; pc.ontrack = (e) => { out.srcObject = e.streams[0] || new MediaStream([e.track]); out.play().catch(() => {}); level(out.srcObject); direct.out = out; };
    await pc.setRemoteDescription({ type: 'offer', sdp: offer }); mic.getAudioTracks().forEach((t) => pc.addTrack(t, mic)); await pc.setLocalDescription(await pc.createAnswer()); await send({ k: 'cevap', sdp: await sdp(pc) });
    const ok = await Promise.race([new Promise((r) => { const f = () => { if (pc?.connectionState === 'connected') r(true); if (pc?.connectionState === 'failed') r(false); }; pc.addEventListener('connectionstatechange', f); f(); }), wait(9000).then(() => false)]);
    if (ok) pc.onconnectionstatechange = () => { if (['failed', 'closed'].includes(pc?.connectionState)) stop('Bağlantı koptu', 'GAMM’dan yeniden aramasını isteyebilirsin.', false); }; return ok;
  } catch { return false; }
}
const talk = (t) => show('konusma', 'GAMM', t, button('Kapat', async () => { await send({ k: 'kapat' }).catch(() => {}); stop('Görüşme bitti', ''); }, 'kapat'));
function level(stream) { const a = ac.createAnalyser(); a.fftSize = 512; ac.createMediaStreamSource(stream).connect(a); meter(a); }
function meter(a) { const b = new Float32Array(a.fftSize), f = () => { if (!live && document.body.dataset.durum !== 'baglaniyor') return; a.getFloatTimeDomainData(b); let s = 0; for (const v of b) s += v * v; $('kure').style.setProperty('--ses', Math.min(1, Math.sqrt(s / b.length) * 6).toFixed(2)); requestAnimationFrame(f); }; f(); }

// ---- telsiz: söz bitince gönderilir, cevap sırayla çalınır ----
function play(u8) { const b = stretch(ac, u8), s = ac.createBufferSource(); s.buffer = b; s.connect(play.out ??= (() => { const a = ac.createAnalyser(); a.connect(ac.destination); meter(a); return a; })()); next = Math.max(ac.currentTime + .05, next); s.start(next); next += b.duration; if (!playing) talk('GAMM konuşuyor…'); playing++; nodes.add(s); s.onended = () => { playing--; nodes.delete(s); if (!playing && live) talk('Konuş, sus, cevabı bekle.'); }; }
function quiet() { for (const s of nodes) s.stop(); nodes.clear(); next = 0; }
function radio() {
  const a = ac.createAnalyser(); a.fftSize = 1024; ac.createMediaStreamSource(mic).connect(a); const b = new Float32Array(a.fftSize); let floor = .008, loud = 0, still = 0, spoke = false, t0 = 0;
  const type = ['audio/webm;codecs=opus', 'audio/mp4', ''].find((t) => !t || MediaRecorder.isTypeSupported(t));
  const start = () => { const chunks = []; rec = new MediaRecorder(mic, type ? { mimeType: type, audioBitsPerSecond: 24000 } : {}); rec.ondataavailable = (e) => chunks.push(e.data); rec.onstop = async () => { const keep = rec.keep; if (live) start(); if (!keep) return; try { const u8 = new Uint8Array(await new Blob(chunks).arrayBuffer()); await post(await kilit.seal(u8, call, 't'), { Filename: `${call}-t-${Date.now()}.bin` }); talk('Gitti, cevap geliyor…'); } catch (e) { talk(`Gönderilemedi: ${e.message}`); } }; spoke = false; loud = still = 0; t0 = Date.now(); rec.start(); };
  start(); const timer = setInterval(() => { if (live !== 'telsiz') return clearInterval(timer); if (rec.state !== 'recording') return; if (playing) { if (!spoke && Date.now() - t0 > 1500) rec.stop(); return; }      // kendi sesini kaydetmesin
    a.getFloatTimeDomainData(b); let s = 0; for (const v of b) s += v * v; const r = Math.sqrt(s / b.length), on = r > Math.max(.012, floor * 3); if (!on) floor = floor * .97 + r * .03; loud = on ? loud + 1 : 0; still = on ? 0 : still + 1;
    if (loud >= 3 && !spoke) { spoke = true; talk('Dinliyorum…'); } if (spoke && still >= 18) { rec.keep = true; rec.stop(); } else if ((!spoke && Date.now() - t0 > 5000) || Date.now() - t0 > 28000) { rec.keep = spoke; rec.stop(); } }, 50);
}
function stop(baslik, yazi, close = true) { if (close && !live) es?.close(); live = null; es?.close(); quiet(); try { if (rec?.state === 'recording') rec.stop(); } catch { /* zaten durmuş */ } pc?.close(); pc = null; mic?.getTracks().forEach((t) => t.stop()); ac?.close().catch(() => {}); show('bitti', baslik, yazi); }
addEventListener('hashchange', () => location.reload()); boot().catch((e) => show('bitti', 'Olmadı', e.message));
