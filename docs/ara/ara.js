// Telefonda açılan arama sayfası. Hesap yok, kayıt yok: anahtar karekodla gelir, bu telefonda kalır, sunucuya hiç gitmez.
import { Kask } from './kask.js';
import { ICE, Kilit, MEET, mark, sdp } from './hat.js';
const $ = (i) => document.getElementById(i), KEY = 'gamm-hat', wait = (ms) => new Promise((r) => setTimeout(r, ms));
const uygulama = (ne) => globalThis.GammTelefon?.oldu(ne);      // telefon uygulamasının içindeysek ona haber ver
let kilit, konu, call = '', pc, dc, ac, mic, ws, beat, live = false, over = false, out, nabiz, son = 0, giden = false, surum = 1, vt = null, kam = null, on_ = false, goz = null, olmadi = null;
const show = (durum, baslik, yazi, ...b) => { document.body.dataset.durum = durum; $('baslik').textContent = baslik; $('yazi').textContent = yazi; $('dugmeler').replaceChildren(...b); }, button = (t, fn, c = '') => { const b = document.createElement('button'); b.textContent = t; b.className = c; b.onclick = fn; return b; };
const parse = (hash) => Object.fromEntries(new URLSearchParams(hash.replace(/^#/, ''))), BAD = 'Buluşma sunucusuna ulaşılamadı. İnternetini denetle.';

async function boot() {
  const h = parse(location.hash); let saved = null; try { saved = JSON.parse(localStorage.getItem(KEY)); } catch { /* bozuk kayıt */ }
  if (h.k && h.t) { saved = { k: h.k, t: h.t }; localStorage.setItem(KEY, JSON.stringify(saved)); history.replaceState(null, '', location.pathname); }      // anahtar adres çubuğunda ve geçmişte kalmasın
  if (!saved || !/^[\w-]{43}$/.test(saved.k) || !/^[A-Za-z0-9]{10,64}$/.test(saved.t)) return show('bos', 'Eşleşmemiş', 'Bilgisayarındaki GAMM’da Panel > GAMM > Beni ara bölümünü aç ve karekodu telefonunun kamerasıyla okut.');
  kilit = await Kilit.from(saved.k); konu = saved.t;
  if (h.k && !h.c && !globalThis.GammTelefon && h.b && /Android/.test(navigator.userAgent)) await new Promise((ok) => show('bos', 'Telefonunu eşle', 'Normal arama gibi çalması için GAMM uygulamasını kullan. İndirip kurduktan sonra bu sayfaya dönüp “Uygulamayla eşle”ye bas.', button('Uygulamayla eşle', () => { location.href = `gamm://esles#k=${h.k}&t=${h.t}&b=${h.b}`; }, 'ac'), button('Uygulamayı indir', () => { location.href = 'https://github.com/berkcndan/GAMM/raw/main/indir/GAMM-Telefon.apk'; }), button('Uygulamasız kullan', ok)));
  if (h.k && !h.c) { show('baglaniyor', 'Eşleşiyor', 'Bağlantı deneniyor…'); await link('es', false); uygulama('eslesti'); return show('bos', 'Eşleşti', 'Bağlantı çalışıyor. Mikrofona şimdi izin verirsen ilk aramada beklemezsin.', button('Mikrofona izin ver', async () => { try { (await navigator.mediaDevices.getUserMedia({ audio: true })).getTracks().forEach((t) => t.stop()); show('bos', 'Hazır', 'GAMM aradığında gelen bildirime bas, bu sayfa açılır.'); } catch { show('bos', 'İzin verilmedi', 'Tarayıcı ayarlarından bu sayfaya mikrofon izni ver.'); } }, 'ac')); }
  if (h.m && /^[0-9a-f]{16}$/.test(h.i || '')) { history.replaceState(null, '', location.pathname); try { const d = await kilit.unpack(h.m, h.i, 'p'); if (d.unut) localStorage.removeItem(KEY); return show('bos', String(d.b), String(d.y)); } catch { return show('bos', 'Okunamadı', 'Bu haber başka bir eşleşmeyle gönderilmiş. Telefonunu yeniden eşle.'); } }
  if (h.ara) return ara();
  if (!/^[0-9a-f]{16}$/.test(h.c || '')) return show('bos', 'GAMM', 'Eşleşme tamam. GAMM aradığında gelen bildirime bas ya da sen ara.', button('GAMM’ı ara', ara, 'ac'));
  surum = +h.v || 1;
  const reddet = async () => { try { await meet(); ws.send(JSON.stringify({ type: 'LEAVE', dst: `${konu}p` })); await wait(500); } catch { /* ulaşılamadıysa zaten açılmayacak */ } stop('Reddedildi', ''); }, ac = () => open().catch((e) => stop('Bağlanamadı', e.message));
  call = h.c; if (h.red) return reddet(); if (h.ac) return ac();
  show('caliyor', 'GAMM arıyor', 'Efendim, sizinle konuşmak istiyor.', button('Reddet', reddet), button('Aç', ac, 'ac'));
}
/** Telefon GAMM'ı arar: bilgisayar açık ve GAMM çalışıyor olmalı. */
function ara() { giden = true; surum = 2; call = [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, '0')).join(''); open().catch((e) => stop('Ulaşamadım', e.message)); }
/** Aynı kalır: sayfa birden kapanıp yeniden açılınca sunucu eskisinin yerine alır, “açık” sanıp reddetmez. */
const simge = () => { try { return localStorage['gamm-simge'] ||= Math.random().toString(36).slice(2, 12); } catch { return Math.random().toString(36).slice(2, 12); } };
/** Buluşma noktası: yalnızca bağlantı teklifi ve cevabı geçer; ses buradan geçmez. */
const meet = () => new Promise((ok, no) => {
  const w = new WebSocket(`${MEET}&id=${konu}t&token=${simge()}`), t = setTimeout(() => no(new Error(BAD)), 12000); ws = w; clearInterval(beat); beat = setInterval(() => w.readyState === 1 && w.send('{"type":"HEARTBEAT"}'), 5000);
  w.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === 'OPEN') { clearTimeout(t); ok(); } if (m.type === 'ID-TAKEN' || m.type === 'ERROR') no(new Error('Bu sayfa başka bir sekmede açık. Onu kapatıp yeniden dene.')); if (m.type === 'LEAVE' && m.src === `${konu}p`) olmadi?.('GAMM şu an cevap veremiyor. Başka bir görüşmede olabilir.'); if (m.type === 'EXPIRE') olmadi?.('Bilgisayarındaki GAMM’a ulaşamadım. Bilgisayar açık mı, GAMM çalışıyor mu? Panel > GAMM > Beni ara’da “Telefonumdan arayabileyim” açık olmalı.'); if (m.type === 'ANSWER' && m.src === `${konu}p` && pc?.signalingState === 'have-local-offer') pc.setRemoteDescription({ type: 'answer', sdp: m.payload.sdp.sdp }).catch(() => {}); }; w.onerror = () => no(new Error(BAD));
});
/** Bağlanır ve karşıdakinin gerçekten eşleşmiş GAMM olduğunu mühürle doğrular; doğrulanana kadar ses açılmaz. */
async function link(id, voice) {
  await meet(); pc = new RTCPeerConnection({ iceServers: ICE }); dc = pc.createDataChannel('gamm'); if (voice) { pc.ontrack = (e) => { out.srcObject = e.streams[0] || new MediaStream([e.track]); }; mic.getAudioTracks().forEach((t) => { t.enabled = false; pc.addTrack(t, mic); }); if (surum >= 2) vt = pc.addTransceiver('video', { direction: 'sendonly', sendEncodings: [{ maxBitrate: 700000 }] }); }      // görüntü yolu baştan açılır, kamera kapalıyken boştur
  const proof = new Promise((ok, no) => { olmadi = (t) => { if (!live) no(new Error(t)); }; dc.onmessage = async (e) => { if (e.data === 'var') { son = performance.now(); return; } if (live && e.data[0] === '{') return ileti(e.data); if (e.data === 'kapat') return stop('Görüşme bitti', 'İyi günler efendim.'); try { const m = await kilit.unpack(e.data, id, 'p'); if (m.iz !== mark(pc.remoteDescription.sdp) || m.hedef !== mark(pc.localDescription.sdp)) throw 0; ok(true); } catch { no(new Error('Karşıdaki GAMM doğrulanamadı.')); } }; pc.onconnectionstatechange = () => { if (pc?.connectionState === 'failed') { if (live) stop('Bağlantı koptu', 'GAMM’dan yeniden aramasını isteyebilirsin.'); else no(new Error('Bu internetten bağlantı kurulamadı. Telefonunu Wi-Fi’a alıp yeniden dene.')); } }; });
  await pc.setLocalDescription(await pc.createOffer()); const d = await sdp(pc); ws.send(JSON.stringify({ type: 'OFFER', dst: `${konu}p`, payload: { sdp: { type: 'offer', sdp: d }, type: voice ? 'media' : 'data', connectionId: `mc_${id}${Math.random().toString(36).slice(2, 8)}`, metadata: { z: await kilit.pack({ iz: mark(d), an: Date.now() }, id, 't'), ...(giden ? { id } : {}) }, ...(voice ? {} : { label: 'gamm', reliable: true, serialization: 'json' }) } }));
  if (!await Promise.race([proof, wait(25000)])) throw new Error(id === 'es' ? 'GAMM cevap vermedi. Bilgisayarda karekod ekranı açık mı?' : giden ? 'GAMM cevap vermedi. Bilgisayar açık mı, GAMM çalışıyor mu? Panel > GAMM > Beni ara’da “Telefonumdan arayabileyim” açık olmalı.' : 'GAMM cevap vermedi. Arama bitmiş olabilir; yeniden aramasını iste.'); live = true; clearInterval(beat); ws.close();
}
async function open() {
  ac = new AudioContext(); await ac.resume(); out = new Audio(); out.autoplay = true; out.playsInline = true; out.muted = true; show(giden ? 'caliyor' : 'baglaniyor', giden ? 'GAMM aranıyor' : 'Bağlanıyor', giden ? 'Bilgisayarına ulaşıyorum…' : 'Mikrofon izni istenirse izin ver.', ...(giden ? [button('Vazgeç', () => stop('Vazgeçildi', ''), 'kapat')] : []));
  try { mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); } catch { throw new Error('Mikrofon izni verilmedi. Tarayıcı ayarlarından izin verip bildirime yeniden bas.'); }
  if (over) throw new Error(''); navigator.wakeLock?.request('screen').catch(() => {}); await link(call, true); mic.getAudioTracks().forEach((t) => { t.enabled = true; }); out.muted = false; out.play().catch(() => {}); meter(out.srcObject);
  son = 0; nabiz = setInterval(() => { if (dc.readyState === 'open') dc.send('var'); if (dc.readyState === 'closed' || (son && performance.now() - son > 12000)) stop('Bağlantı koptu', 'GAMM’dan yeniden aramasını isteyebilirsin.'); }, 2000);
  dugmeler(); uygulama('konusma');
}
const yolla = (m) => { if (dc?.readyState === 'open') dc.send(JSON.stringify(m)); };
function dugmeler() {
  if (over) return; const b = surum < 2 ? [] : on_ ? [button('Analiz', () => { yolla({ t: 'analiz', on: !goz.scan }); }, goz.scan ? 'acik' : ''), button('Çevir', () => kamera(true, !goz.yuz)), button('Kamera', () => kamera(false), 'acik')] : [button('Kamera', () => kamera(true, false))];
  show('konusma', 'GAMM', on_ ? '' : 'Konuşabilirsin.', ...b, button('Kapat', kapat, 'kapat')); document.body.classList.toggle('kamera', on_); if (on_) for (const q of $('dugmeler').children) if (/Analiz|Kamera/.test(q.textContent)) q.setAttribute('aria-pressed', q.className === 'acik');
}
/** Kamera: görüntü yalnızca açıkken ve yalnızca kendi bilgisayarına gider. */
async function kamera(ac, yuz = false) {
  goz ??= new Kask({ video: $('goruntu'), canvas: $('cizim'), onTap: (i) => yolla({ t: 'dokun', i }), alan: () => [16, $('kure').getBoundingClientRect().bottom + 14, innerWidth - 16, $('dugmeler').getBoundingClientRect().top - 54] }); kam?.getTracks().forEach((t) => t.stop()); kam = null;
  if (ac) { try { kam = await navigator.mediaDevices.getUserMedia({ video: { facingMode: yuz ? 'user' : { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 24 } } }); } catch { on_ = false; await vt?.sender.replaceTrack(null); goz.stop(); dugmeler(); yolla({ t: 'kamera', on: false, hata: 'Telefonda kamera izni verilmedi.' }); return; } }
  if (over) { kam?.getTracks().forEach((t) => t.stop()); return; } on_ = !!kam; goz.yuz = yuz; await vt.sender.replaceTrack(kam?.getVideoTracks()[0] || null); if (on_) goz.start(kam); else goz.stop(); dugmeler(); yolla({ t: 'kamera', on: on_ }); uygulama(on_ ? 'kamera' : 'kamerasiz');
}
/** Bilgisayarda onay bekleyen iş: burada da sorulur. Hat uçtan uca doğrulandığı için cevap yalnızca bu telefondan gelebilir. */
const sira = new Map();
function ileti(d) { let m; try { m = JSON.parse(d); } catch { return; } if (m.t === 'kamera' && vt && !!m.on !== on_) return kamera(m.on === true); if (m.t === 'analiz') { goz?.mode(m.on); return dugmeler(); } if (m.t === 'kutu') return goz?.boxes(m.k, m.a); if (m.t === 'bakiyor') return goz?.look(m.i); if (m.t === 'onay') { sira.set(m.id, m); navigator.vibrate?.(200); } if (m.t === 'onaybitti') sira.delete(m.id); onayCiz(); }
function onayCiz() {
  const [m] = sira.values(), k = $('onay'); k.hidden = !m || over; document.body.classList.toggle('soru', !k.hidden); if (k.hidden) return; const n = (t, x) => { const e = document.createElement(t); e.textContent = x; return e; }, b = document.createElement('div');
  b.append(...m.options.map((o, i) => button(o.label, () => { if (dc.readyState === 'open') dc.send(JSON.stringify({ t: 'cevap', id: m.id, choice: o.id })); sira.delete(m.id); onayCiz(); }, o.id === 'deny' ? '' : i ? '' : 'ac'))); k.replaceChildren(n('h2', m.title), n('p', m.detail), ...(m.preview ? [n('pre', m.preview)] : []), b);
}
function kapat() { if (over) return; if (dc?.readyState === 'open') dc.send('kapat'); stop('Görüşme bitti', ''); }
globalThis.gammKapat = kapat; addEventListener('pagehide', () => { if (live && dc?.readyState === 'open') { dc.send('kapat'); pc.close(); } });      // sayfa kapanırsa bilgisayar da kapansın
function meter(stream) { const a = ac.createAnalyser(); a.fftSize = 512; ac.createMediaStreamSource(stream).connect(a); const b = new Float32Array(512), f = () => { if (!live) return; a.getFloatTimeDomainData(b); let s = 0; for (const v of b) s += v * v; $('kure').style.setProperty('--ses', Math.min(1, Math.sqrt(s / 512) * 6).toFixed(2)); requestAnimationFrame(f); }; f(); }
function stop(baslik, yazi) { if (over) return; over = true; live = false; clearInterval(beat); clearInterval(nabiz); mic?.getTracks().forEach((t) => t.stop()); kam?.getTracks().forEach((t) => t.stop()); goz?.stop(); document.body.classList.remove('kamera'); const p = pc, w = ws; setTimeout(() => { p?.close(); w?.close(); ac?.close().catch(() => {}); }, 300); sira.clear(); onayCiz(); show('bitti', baslik, yazi, ...(giden && !globalThis.GammTelefon ? [button('Yeniden ara', () => location.reload())] : [])); uygulama('bitti'); }
addEventListener('hashchange', () => location.reload()); boot().catch((e) => stop('Olmadı', e.message));
