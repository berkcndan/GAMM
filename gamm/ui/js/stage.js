// Sahne: dünya, oda, merak penceresi, simülasyon, tartışma, oyun. Aynı anda tek sahne; kod ancak açılınca yüklenir.
import { $, el, toast } from './dom.js';
import { kare } from './kare.js';

export const STAGES = {
  ders: ['Ders çalış', '10. sınıf konuları, test, SS ile soru'], brifing: ['Aydınlat beni', 'Günün görsel özeti'], dunya: ['Dünya', 'Olaylar, işaretler, tarama'], anilar: ['Anı Odası', 'İnsanlar, yakınlık, anılar'], sepet: ['Alışveriş', 'Fiyat karşılaştır, sepete koy'], merak: ['Merak penceresi', 'Ekrandan bir bölge seç'], oda: ['3B oda', 'Etrafında dön, odanı çıkarsın'],
  sim: ['Simülasyon', 'Varsayımlarla dene'], tartisma: ['Tartışma', 'Kısa, sesli turlar'], beat: ['Beat stüdyosu', 'Beat yapmayı öğren'], sesdosya: ['Ses dosyası', 'Yazıyı sese çevir, indir'], sekil: ['3B atölye', 'Elinle şekil yap, çiz, indir'], oyun: ['Oyunlar', 'Satranç ve oyun öğretmeni'], ajan: ['Beceriler ve ajanlar', 'Zamanlı özet, izleme, MCP'], atolye: ['Yama atölyesi', 'GAMM’ı güvenle geliştir'], durum: ['Sorun gider', 'Denetim ve kullanım'],
};
let current = null, close_ = null, gen = 0, ctx = null;
export const name = () => current;
export const api = () => close_?.api;

export function init(c) {
  ctx = c; $('stage-close').onclick = () => close();
  const menu = $('menu'), plus = $('plus');
  const toggle = (on) => { menu.hidden = !on; plus.setAttribute('aria-expanded', String(on)); };
  plus.onclick = () => {
    if (!menu.hidden) return toggle(false);
    const w = ctx.prefer().widget ? kare(ctx) : el('button.kare-ac', { type: 'button', onclick: () => ctx.setPref({ widget: true }) }, 'Bilgi kutusunu göster');
    menu.classList.toggle('kareli', ctx.prefer().widget); menu.replaceChildren(el('div.menu-liste', {}, ...Object.entries(STAGES).map(([id, [label, hint]]) => el('button', { type: 'button', role: 'menuitem', 'aria-pressed': String(id === current), onclick: () => { toggle(false); open(id); } }, label, el('small', {}, hint))),
      el('button', { type: 'button', role: 'menuitem', onclick: () => { toggle(false); ctx.call('stream.set', { on: true }).then(ctx.toast, (e) => ctx.toast(e.message)); } }, 'Yayın modu', el('small', {}, 'Ekranında söylediğine dokunur')), el('button', { type: 'button', role: 'menuitem', onclick: () => { toggle(false); ctx.openCamera().then((ok) => ok && ctx.call('eye.scan', { on: true, yer: 'pc' })).catch((e) => ctx.toast(e.message)); } }, 'Analiz modu', el('small', {}, 'Gördüğünü tanır')), el('button', { type: 'button', role: 'menuitem', 'aria-pressed': String(ctx.hands.on), onclick: () => { toggle(false); ctx.hands.toggle(); } }, 'El takibi', el('small', {}, ctx.hands.on ? 'Açık' : 'GAMM’ı elinle gez')), el('button', { type: 'button', role: 'menuitem', 'aria-pressed': String(ctx.hands.desk), onclick: () => { toggle(false); ctx.hands.setDesk(!ctx.hands.desk); } }, 'Elle fare', el('small', {}, ctx.hands.desk ? 'Açık' : 'Bütün bilgisayarı elinle')), el('button', { type: 'button', role: 'menuitem', onclick: () => { toggle(false); ctx.held.look(); } }, 'Elimde ne var', el('small', {}, 'Özellikleri ve tahmini fiyatı')), el('button', { type: 'button', role: 'menuitem', onclick: () => { toggle(false); open('sekil', { scan: true }); } }, 'Eşyayı 3B yap', el('small', {}, 'Kameranın önünde çevir'))), w);
    toggle(true); menu.querySelector('button').focus();
  };
  ctx.redrawMenu = () => { if (!menu.hidden) { menu.hidden = true; plus.click(); } }; ctx.on('live.changed', () => menu.querySelector('.kare')?.refresh());
  addEventListener('pointerdown', (e) => { if (!menu.hidden && !menu.contains(e.target) && !plus.contains(e.target)) toggle(false); });
}
addEventListener('gamm-3b-dustu', () => { const id = current; if (!id) return; close(); toast('Ekran kartı yenilendi, ekranı geri açıyorum.'); setTimeout(() => { if (!current) open(id); }, 1500); });
export async function open(id, arg) {
  if (!STAGES[id]) return;
  if (id === current) return close_?.api?.show?.(arg);
  close(); const g = ++gen; current = id;
  const root = $('stage-root'); root.replaceChildren(el('p', { style: 'padding:60px 24px' }, 'Açılıyor…')); $('stage').hidden = false; document.body.classList.add('staged'); document.body.dataset.stage = id; ctx.onStage();
  try {
    const m = await import(`./stages/${id}.js`);
    if (g !== gen) return;
    root.replaceChildren(); close_ = (await m.default(root, ctx, arg)) || (() => {});
    if (g !== gen) { close_(); close_ = null; }
  } catch (e) { if (g === gen) { console.error(e); close(); if (/import|fetch/i.test(e.message) && await toparla(id)) return; toast(`${STAGES[id][0]} açılamadı: ${e.message}`); } }      // sahne çökerse asistan sürer
}
/** Ekranın dosyası gelmediyse tarayıcı bunu sayfa yenilenene kadar hatırlar: çekirdeği bekler, sayfayı tazeler, aynı ekranı açar. */
async function toparla(id) {
  const son = JSON.parse(sessionStorage.toparla || 'null'); if (son && Date.now() - son.t < 120000) return false; toast(`${STAGES[id][0]} için GAMM kendini toparlıyor, birazdan açılacak…`);
  for (let i = 0; i < 60; i++) { try { if ((await fetch('/health', { cache: 'no-store', signal: AbortSignal.timeout(2000) })).ok) { sessionStorage.toparla = JSON.stringify({ id, t: Date.now(), ac: true }); location.reload(); return true; } } catch { /* çekirdek henüz gelmedi */ } await new Promise((r) => setTimeout(r, 1000)); } return false;
}
export function kaldigi() { const s = JSON.parse(sessionStorage.toparla || 'null'); if (!s?.ac) return; sessionStorage.toparla = JSON.stringify({ ...s, ac: false }); open(s.id); }
export function close() {
  gen++; if (!current) return;
  try { close_?.(); } catch (e) { console.error(e); }
  close_ = null; current = null; $('stage-root').replaceChildren(); $('stage').hidden = true; document.body.classList.remove('staged', 'wide'); delete document.body.dataset.stage; ctx.onStage();
}
