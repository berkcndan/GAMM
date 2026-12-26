// Analiz modu: görüntüde nesneleri bulur, kutuları çizene yollar, sorulunca tek kareyi modele sorar. Goz telefonun, PcGoz bu bilgisayarın kamerasına bakar.
import { $, el } from './dom.js';
import { Iz, TR } from './iz.js';
import { Kask } from './kask.js';
const ARA = 6000, EN_COK = 25;      // ayrıntı için kare gönderme: en az 6 saniyede bir, görüşmede en çok 25
export class Goz {
  constructor(ctx, post) { Object.assign(this, { ctx, post }); this.cam = this.scan = false; }
  attach(track) { this.v = el('video', { muted: true, autoplay: true, playsInline: true, style: 'position:fixed;width:2px;height:2px;opacity:0;pointer-events:none' }); this.v.srcObject = new MediaStream([track]); document.body.append(this.v); this.v.play().catch(() => {}); }
  yer = 'tel';
  camera(on, sessiz) {
    if (on === this.cam) return; this.cam = on; this.ctx.call('eye.state', { cam: on, yer: this.yer }).catch(() => {}); if (!on) return this.analyse(false);
    if (!sessiz) this.ctx.tts.say('Etrafı görüyorum efendim.');
  }
  analyse(on) {
    if (on === this.scan) return; this.scan = on; clearInterval(this.timer); if (!on) { this.w?.terminate(); this.w = null; this.post({ t: 'kutu', k: [] }); this.post({ t: 'analiz', on: false }); return; }
    this.iz = new Iz(); this.wait = true; this.asked = 0; this.count = 0; this.off = this.said = this.soran = false; this.also = []; this.post({ t: 'analiz', on: 'yukleniyor' }); const bas = performance.now(); this.w = new Worker('js/goz-worker.js', { type: 'module' });
    this.w.onerror = () => { this.fail('Nesne tanıma başlatılamadı.'); }; this.w.onmessage = ({ data: d }) => { if (d.error) return this.fail(`Analiz durdu: ${d.error}`); if (d.ready) { const w = this.w; setTimeout(() => { if (this.w !== w) return; this.wait = false; this.t0 = performance.now(); this.post({ t: 'analiz', on: true }); this.ctx.tts.say('Görüş hazır.'); }, Math.max(0, 1500 - (performance.now() - bas))); return; } const g = performance.now(), mesgul = /listening|thinking/.test(document.body.dataset.state); this.dinlen = g + Math.min(1500, (g - d.t) * (mesgul ? 3 : .7)); this.wait = false; this.found(this.iz.push(d.found, d.t / 1000)); };
    this.w.postMessage({ init: true }); this.timer = setInterval(() => this.tick(), 60);
  }
  fail(text) { this.ctx.tts.say(text); this.analyse(false); this.ctx.call('eye.scan', { on: false, yer: this.yer }).catch(() => {}); }
  tick() {
    if (performance.now() < (this.dinlen || 0) || this.wait || !this.v || this.v.readyState < 2 || !this.v.videoWidth) return; this.wait = true;
    createImageBitmap(this.v, { resizeWidth: 640, resizeHeight: Math.round(640 * this.v.videoHeight / this.v.videoWidth) }).then((frame) => { if (this.w) this.w.postMessage({ frame, t: performance.now() }, [frame]); else frame.close(); }, () => { this.wait = false; });
  }
  found(list) {
    const r = (n) => Math.round(n * 1000) / 1000; this.post({ t: 'kutu', a: this.also, k: list.map((q) => ({ i: q.i, ad: q.bilgi?.ad || TR[q.tur], not: q.bilgi?.not || '', b: q.bilgi?.bilgi || [], p: r(q.p), x: r(q.x), y: r(q.y), w: r(q.w), h: r(q.h) })) });
    const now = performance.now(); if (!this.said && now - this.t0 > 2600 && list.length && !this.ctx.tts.busy) { this.said = true; this.ctx.tts.say(`Şunları görüyorum: ${Iz.say(list)}.`); }
    const yeni = list.filter((q) => !q.bilgi && !q.soruldu && q.tur !== 'person' && q.son - q.ilk > .8); if (yeni.length && !this.off && !this.soran && !/listening|thinking/.test(document.body.dataset.state) && this.count < EN_COK && now - this.asked > ARA) { this.asked = now; this.count++; this.name(yeni.slice(0, 8)); }
  }
  async name(list) {
    const iz = this.iz; this.soran = true; list.forEach((q) => { q.soruldu = true; }); this.post({ t: 'bakiyor', i: list.map((q) => q.i) });
    try { const r = await this.ctx.call('eye.name', { image: this.frame(), boxes: list.map((q) => ({ i: q.i, ad: TR[q.tur], x: q.x, y: q.y, w: q.w, h: q.h })) }); if (this.iz !== iz) return; if (r.heavy) this.off = true; if (r.again) list.forEach((q) => { q.soruldu = false; }); else { for (const q of list) if (r.names[q.i]) q.bilgi = r.names[q.i]; this.also = r.also; } } catch { if (this.iz === iz) this.off = true; } finally { if (this.iz === iz) { this.soran = false; this.asked = performance.now(); } }      // izin yok ya da model yok: kutular genel adla sürer
  }
  frame() { const v = this.v, k = Math.min(1, 1024 / Math.max(v.videoWidth, v.videoHeight)), c = el('canvas', { width: Math.round(v.videoWidth * k), height: Math.round(v.videoHeight * k) }); c.getContext('2d').drawImage(v, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .82).split(',')[1]; }
  look(q) { if (!this.cam || !this.v?.videoWidth) return this.ctx.tts.say('Kamerayı göremiyorum, açık mı?'); this.post({ t: 'bakiyor', i: [] }); this.ctx.call('eye.look', { q, image: this.frame() }).catch((e) => this.ctx.tts.say(e.message)); }
  /** Telefonda bir kutuya dokunuldu. */
  touch(i) { const q = this.iz?.t.find((x) => x.i === i); if (q) this.look(`Ekranda dokunduğum şu nesne ne: ${q.bilgi?.ad || TR[q.tur]} (karenin %${Math.round((q.x + q.w / 2) * 100)} sağında, %${Math.round((q.y + q.h / 2) * 100)} aşağısında). Ne olduğunu, ne işe yaradığını ve kaba fiyatını söyle.`); }
  end() { this.scan && this.analyse(false); this.cam = false; this.v?.remove(); this.v = null; }
}
/** Bu bilgisayarın kamerası: aynı kask, kamera modunun üstünde. */
export class PcGoz extends Goz {
  yer = 'pc';
  constructor(ctx, mod) {
    super(ctx, (m) => { if (m.t === 'analiz') this.kask.mode(m.on); if (m.t === 'kutu') this.kask.boxes(m.k, m.a); if (m.t === 'bakiyor') this.kask.look(m.i); }); this.mod = mod; this.v = $('cam');
    this.kask = new Kask({ video: this.v, canvas: $('kask'), ayna: true, onTap: (i) => this.touch(i), alan: () => [26, 48, innerWidth - 26 - Math.min(150, innerWidth * .14), innerHeight - 96] });
  }
  async ac() { if (this.scan) return; this.no = (this.no || 0) + 1; this.actim = document.body.dataset.mode !== 'kamera'; if (this.actim) await this.mod(true); if (document.body.dataset.mode !== 'kamera') return this.ctx.call('eye.scan', { on: false, yer: 'pc' }).catch(() => {}); this.kask.start(); document.body.classList.add('kaskli'); this.camera(true, true); this.analyse(true); }
  /** kamera: kamera zaten kapanıyorsa bir daha kapatılmaz. */
  kapat(kamera = true) { if (!this.cam) return; this.camera(false); this.kask.mode(false); const n = this.no = (this.no || 0) + 1; setTimeout(() => { if (this.no === n) { this.kask.stop(); document.body.classList.remove('kaskli'); } }, 400); if (kamera && this.actim) this.mod(false); }
  fail(text) { this.ctx.tts.say(text); this.kapat(); }
}
