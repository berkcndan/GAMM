// Arkadaşın telefonundaki ders sayfası. Erişim anahtarı bu telefonda kalır; cevapları anahtarı veren kişinin bilgisayarındaki GAMM hazırlar.
import ders from './js/stages/ders.js';
import { Topla, yolla } from './js/ders/parca.js';
import { btn, el, toast } from './js/dom.js';
import { ICE, Kilit, MEET, mark, sdp } from './js/hat.js';
const $ = (i) => document.getElementById(i), KEY = 'gamm-ders', oku = (k) => { try { return localStorage[k]; } catch { return undefined; } }, yaz = (k, v) => { try { if (v === null) delete localStorage[k]; else localStorage[k] = v; } catch { /* gizli sekme */ } };
const OKUL = 'GAMM’a ulaşamadım. Erişimi veren kişinin bilgisayarı ve GAMM açık olmalı.', temiz = (s) => /(?:gamm_|#k=)?([\w-]{43})\s*$/.exec(String(s).trim())?.[1] || '';
let anahtar = '', konu = '', kilit, dc = null, pc = null, no = 0, kapat = null, kuran = null, son = 0; const bekleyen = new Map(), dinle = new Map();
const durum = (t, c = '') => { $('hat').textContent = t; $('hat').className = c; };
const cihaz = () => { const v = oku('gamm-cihaz') || [...crypto.getRandomValues(new Uint8Array(6))].map((b) => b.toString(16).padStart(2, '0')).join(''); yaz('gamm-cihaz', v); return v; };

/** Buluşma noktasından geçip bilgisayara bağlanır; karşıdakinin gerçekten o GAMM olduğu mühürle doğrulanır. */
async function kur() {
  durum('Bağlanıyor…'); dc = null; pc?.close(); const p = pc = new RTCPeerConnection({ iceServers: ICE }), k = p.createDataChannel('ders'), id = [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, '0')).join(''), t = new Topla(), ben = `${konu}t${cihaz()}`; let ws, nabiz;
  try {
    await new Promise((ok, no_) => {
      const sure = setTimeout(() => no_(new Error(OKUL)), 25000), bit = (e) => { clearTimeout(sure); no_(new Error(e)); }; let tamam = false;
      ws = new WebSocket(`${MEET}&id=${ben}&token=${cihaz()}`); nabiz = setInterval(() => ws.readyState === 1 && ws.send('{"type":"HEARTBEAT"}'), 5000); ws.onerror = () => bit('Buluşma sunucusuna ulaşılamadı. İnternetini denetle.');
      ws.onmessage = async (e) => { const m = JSON.parse(e.data); if (m.type === 'OPEN') { await p.setLocalDescription(await p.createOffer()); const d = await sdp(p); ws.send(JSON.stringify({ type: 'OFFER', dst: `${konu}p`, payload: { sdp: { type: 'offer', sdp: d }, type: 'data', connectionId: `dc_${id}`, label: 'ders', reliable: true, serialization: 'json', metadata: { id, z: await kilit.pack({ iz: mark(d), an: Date.now() }, id, 't') } } })); } if (m.type === 'EXPIRE') bit(OKUL); if (m.type === 'ID-TAKEN') bit('Bu sayfa başka bir sekmede açık. Onu kapatıp yeniden dene.'); if (m.type === 'ANSWER' && m.src === `${konu}p` && p.signalingState === 'have-local-offer') p.setRemoteDescription({ type: 'answer', sdp: m.payload.sdp.sdp }).catch(() => bit(OKUL)); };
      k.onmessage = async (e) => { son = performance.now(); if (!tamam) { try { const m = await kilit.unpack(e.data, id, 'p'); if (m.iz !== mark(p.remoteDescription.sdp) || m.hedef !== mark(p.localDescription.sdp)) throw 0; tamam = true; clearTimeout(sure); dc = k; ok(); } catch { bit('Karşıdaki GAMM doğrulanamadı.'); } return; } const s = t.al(e.data); if (s) geldi(JSON.parse(s)); };
      k.onclose = () => koptu(k); p.onconnectionstatechange = () => { if (p.connectionState === 'failed') { bit('Bu internetten bağlantı kurulamadı. Wi-Fi ile mobil veri arasında geçiş yapıp yeniden dene.'); koptu(k); } };
    }); durum('Bağlı', 'iyi');
  } catch (e) { p.close(); durum('Bağlı değil', 'kotu'); throw e; } finally { clearInterval(nabiz); ws?.close(); }
}
const bagla = () => (dc?.readyState === 'open' ? Promise.resolve() : (kuran ||= kur().finally(() => { kuran = null; })));
function koptu(k) { if (dc !== k) return; dc = null; durum('Bağlantı koptu', 'kotu'); for (const [i, b] of bekleyen) { bekleyen.delete(i); b.no(new Error('Bağlantı koptu, bir daha dene.')); } if (document.visibilityState === 'visible') setTimeout(() => bagla().then(() => olay('study.changed'), () => {}), 1500); }
const olay = (ad) => (dinle.get(ad) || []).forEach((f) => f({}));
function geldi(m) { if (m.e === 'say') { toast(m.t); return ctx.tts.say(m.t); } if (m.e) return olay(m.e); const b = bekleyen.get(m.i); if (!b) return; bekleyen.delete(m.i); if (m.x) b.no(new Error(m.x)); else b.ok(m.r); }
/** Bilgisayardaki GAMM'a tek istek. */
async function call(c, d = {}) {
  if (c === 'study.open') { open(d.url, '_blank', 'noopener'); return 'Video açılıyor.'; }
  await bagla(); const i = ++no; return new Promise((ok, no_) => { bekleyen.set(i, { ok, no: no_ }); yolla(dc, { i, c, d }); setTimeout(() => { if (bekleyen.delete(i)) no_(new Error('Cevap gelmedi, bir daha dene.')); }, 240000); });
}
setInterval(() => { if (dc?.readyState !== 'open' || document.visibilityState !== 'visible') return; if (performance.now() - son > 22000) { const k = dc; pc.close(); return koptu(k); } yolla(dc, { n: 1 }); }, 7000);      // sessiz kopmayı fark eder
document.addEventListener('visibilitychange', () => { son = performance.now(); if (document.visibilityState === 'visible' && kapat && !dc) bagla().then(() => olay('study.changed'), () => {}); });

const ctx = {
  call, toast, on: (ad, f) => { const l = dinle.get(ad) || []; l.push(f); dinle.set(ad, l); return () => l.splice(l.indexOf(f), 1); }, provider: (p) => ({ groq: 'Groq', gemini: 'Gemini', ollama: 'Yerel model' }[p] || 'Yapay zekâ'),
  tts: { stop: () => globalThis.speechSynthesis?.cancel(), say: (t, elle) => { if (!globalThis.speechSynthesis || (!elle && oku('gamm-ses') !== '1')) return; for (const p of String(t).match(/[^.!?]+[.!?]*/g) || []) { const u = new SpeechSynthesisUtterance(p); u.lang = 'tr-TR'; speechSynthesis.speak(u); } } },
  telefon: {
    foto(fn) { const f = el('input', { type: 'file', accept: 'image/*' }); f.onchange = () => { if (f.files[0]) fn(URL.createObjectURL(f.files[0])); }; f.click(); },
    /** Notları yazdırma ekranına verir; telefonda oradan "PDF olarak kaydet" seçilir. */
    yazdir(r) { const d = new DOMParser().parseFromString(r.html, 'text/html'), k = $('baski'), g = k.shadowRoot || k.attachShadow({ mode: 'open' }), st = document.createElement('style'); st.textContent = d.querySelector('style').textContent.replace(/@page\{[^}]*\}/, '').replace('body{', ':host{'); g.replaceChildren(st, ...[...d.body.childNodes].filter((n) => n.nodeName !== 'SCRIPT').map((n) => document.importNode(n, true))); document.title = r.ad; toast('Açılan ekranda “PDF olarak kaydet”i seç.'); setTimeout(() => { print(); setTimeout(() => { document.title = 'GAMM Ders'; }, 2000); }, 300); },
  },
};
const sesDugme = () => { const a = oku('gamm-ses') === '1'; $('ses').textContent = a ? 'Ses açık' : 'Ses kapalı'; $('ses').setAttribute('aria-pressed', a); };
$('ses').onclick = () => { yaz('gamm-ses', oku('gamm-ses') === '1' ? '0' : '1'); ctx.tts.stop(); sesDugme(); }; $('anahtar').onclick = () => { ctx.tts.stop(); kapat?.(); kapat = null; giris(); };

function giris(hata = '') {
  const kayit = temiz(oku(KEY) || ''), f = el('input.field', { placeholder: 'gamm_…', 'aria-label': 'Erişim anahtarı', autocomplete: 'off', autocapitalize: 'off', spellcheck: false }); if (dc?.readyState !== 'open') durum('Bağlı değil'); $('anahtar').hidden = true; $('ses').hidden = true;
  const gonder = (e) => { e.preventDefault(); if (/^(gsk_|AIza)/.test(f.value.trim())) return giris('Bu bir Groq ya da Gemini anahtarı; buraya değil, bilgisayardaki GAMM’a yazılır (Panel > Gizlilik). Buraya gamm_ ile başlayan anahtar gelir.'); const k = temiz(f.value); if (!k) return giris('Bu anahtar eksik ya da yanlış. Tamamını kopyalayıp yapıştır.'); if (dc) { const x = dc; dc = null; x.close(); } basla(k); };
  $('kok').replaceChildren(el('section.giris-ekran', {}, el('h1', {}, kayit ? 'Erişim anahtarı' : 'Derse başlayalım'), el('p', {}, kayit ? `Bu telefonda bir anahtar kayıtlı (gamm_…${kayit.slice(-4)}). Değiştirmek için yenisini yapıştır.` : 'Sana verilen erişim anahtarını yapıştır.'), hata ? el('p.bad', { role: 'alert' }, hata) : '', el('form', { onsubmit: gonder }, f, el('button.btn.main', {}, 'Bağlan')),
    kayit ? el('div.row', {}, btn('‹ Derslere dön', () => basla(kayit)), btn('Anahtarı bu telefondan sil', () => { if (!confirm('Yeniden girmek için anahtara ihtiyacın olur. Silinsin mi?')) return; yaz(KEY, null); location.reload(); })) : '', el('p', {}, 'Soruların ve fotoğrafların, anahtarı veren kişinin bilgisayarı üzerinden yapay zekâya (Groq ya da Gemini) gider. Ona gösterilmez.')));
}
async function basla(k) {
  anahtar = k; kilit = await Kilit.from(k); const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`gamm-ders|${anahtar}`))); konu = 'gammders' + [...h].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 28);
  $('kok').replaceChildren(el('section.giris-ekran', {}, el('h1', {}, 'Bağlanıyor'), el('p', { role: 'status' }, 'GAMM’a ulaşmaya çalışıyorum…')));
  try { await bagla(); yaz(KEY, k); $('ses').hidden = !globalThis.speechSynthesis; $('anahtar').hidden = false; sesDugme(); $('kok').replaceChildren(); kapat = await ders($('kok'), ctx, null); } catch (e) { if (oku(KEY) !== k) return giris(e.message); $('anahtar').hidden = false; $('kok').replaceChildren(el('section.giris-ekran', {}, el('h1', {}, 'Şu an ulaşamadım'), el('p', { role: 'alert' }, e.message), btn('Yeniden dene', () => basla(k), '.main'))); }
}
const h = /k=([\w-]{43})/.exec(location.hash)?.[1]; if (h) history.replaceState(null, '', location.pathname);      // anahtar adres çubuğunda ve geçmişte kalmasın
document.body.dataset.hazir = '1';      // bekci.js: sayfa sağlam açıldı
if (!globalThis.RTCPeerConnection || !globalThis.CompressionStream) giris('Bu tarayıcı eski. Chrome ya da Safari’yi güncelle.'); else if (h || temiz(oku(KEY) || '')) basla(h || oku(KEY)); else giris();
addEventListener('hashchange', () => location.reload());
