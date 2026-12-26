// Telefonla konuşma: bildirimden açılan sayfa arar, GAMM açar (WebRTC). GAMM'ın kulağı ve ağzı bu süre boyunca telefona bağlanır.
import { btn, el, toast } from './dom.js';
import { Goz } from './goz.js';
import { ICE, Kilit, mark, sdp } from './hat.js';
export class WebAra {
  constructor(ctx) {
    this.ctx = ctx; ctx.on('webcall.ring', (d) => this.ring(d).catch((e) => { toast(`Telefon hattı kurulamadı: ${e.message}`); ctx.call('webcall.fail', { id: d.id }).catch(() => {}); }));
    ctx.on('ui.command', (d) => { if (!this.goz) return; if (d.name === 'phone.camera') this.post({ t: 'kamera', on: d.on }); if (d.name === 'phone.look') this.goz.look(d.q); if (d.name === 'phone.scan') { if (d.on && !this.goz.cam) { this.scanNext = true; this.post({ t: 'kamera', on: true }); } else this.goz.analyse(d.on); } });
    ctx.on('approval.request', (d, ev) => this.ask({ ...d, id: ev.id })); ctx.on('approval.closed', (d) => this.post({ t: 'onaybitti', id: d.id }));      // onay telefonda da çıkar
    ctx.on('webcall.msg', (d) => { this.q = (this.q || Promise.resolve()).then(() => this.got(d)).catch((e) => console.warn('hat:', e)); }); ctx.on('webcall.end', (d) => { if (d.id === this.id && d.id !== 'es') this.end(); });
  }
  post(m) { if (this.live && this.id !== 'es' && this.dc?.readyState === 'open') this.dc.send(JSON.stringify(m)); }
  ask(a) { this.post({ t: 'onay', id: a.id, title: a.title, detail: a.detail + (a.image ? '\n(Bu onayda bir görüntü var; bilgisayarda görünür.)' : ''), preview: (a.kind === 'send' || a.kind === 'diff' ? a.preview || '' : '').slice(0, 12000), options: a.options }); }
  /** Telefondaki düğmeler ve kameranın durumu. */
  phone(m) {
    if (!this.goz) return; if (m.t === 'kamera') { this.goz.camera(m.on === true, this.scanNext); if (m.on && this.scanNext) this.goz.analyse(true); this.scanNext = false; if (m.hata) this.ctx.tts.say(String(m.hata).slice(0, 120)); }
    if (m.t === 'analiz') this.ctx.call('eye.scan', { on: m.on === true }).then(() => { if (m.on) this.ctx.tts.say('Sistemler yükleniyor efendim.'); }).catch((e) => { this.ctx.tts.say(e.message); this.post({ t: 'analiz', on: false }); }); if (m.t === 'dokun') this.goz.touch(+m.i);
  }
  /** id: arama kimliği ya da eşleşirken "es". */
  async ring({ id, key }) { this.end(); if (id !== 'es' && !this.ctx.tts.core.ready) throw new Error('önce GAMM’ın kendi sesini kur (Panel > GAMM > Erkek ses)'); this.k = await Kilit.from(key); this.id = id; await this.ctx.call('webcall.ready', { id }); }
  async got({ payload: p }) {
    const id = this.id; if (!id || !this.k || this.pc?.connectionState === 'connected' || typeof p?.sdp?.sdp !== 'string') return;
    const m = await this.k.unpack(String(p.metadata?.z || ''), id, 't'); if (m.iz !== mark(p.sdp.sdp)) throw new Error('mühür tutmadı');      // teklif gerçekten eşleşmiş telefondan mı?
    this.pc?.close(); const pc = this.pc = new RTCPeerConnection({ iceServers: ICE }), line = id === 'es' ? null : this.ctx.tts.core.line(); let dc = null;
    pc.ontrack = (e) => { if (e.track.kind === 'video') this.eye = e.track; else this.remote = new MediaStream([e.track]); }; pc.onconnectionstatechange = () => { if (this.pc === pc && ['failed', 'closed'].includes(pc.connectionState) && this.live) this.ctx.call('webcall.hangup').catch(() => {}); };
    pc.ondatachannel = (e) => { dc = this.dc = e.channel; const kapa = () => { if (this.dc === dc && this.id === id && id !== 'es') this.ctx.call('webcall.hangup').catch(() => {}); }; dc.onmessage = (x) => { if (x.data === 'kapat') kapa(); if (x.data === 'var') this.beat = performance.now(); if (x.data[0] === '{' && this.live && id !== 'es') { try { const m = JSON.parse(x.data); if (m.t === 'cevap') this.ctx.call('approval.answer', { id: String(m.id), choice: String(m.choice), extra: [] }).catch(() => {}); this.phone(m); } catch { /* bozuk ileti */ } } }; dc.onclose = kapa; const go = async () => { dc.send(await this.k.pack({ iz: mark(pc.localDescription.sdp), hedef: m.iz }, id, 'p')); this.up(id, line); }; if (dc.readyState === 'open') go(); else dc.onopen = go; };
    await pc.setRemoteDescription({ type: 'offer', sdp: p.sdp.sdp }); if (line) { const t = pc.getTransceivers().find((x) => x.receiver.track.kind === 'audio'); await t.sender.replaceTrack(line.stream.getAudioTracks()[0]); t.direction = 'sendrecv'; }
    await pc.setLocalDescription(await pc.createAnswer()); await this.ctx.call('webcall.answer', { id, payload: { sdp: { type: 'answer', sdp: await sdp(pc) }, type: p.type, connectionId: p.connectionId, browser: 'chrome' } });
  }
  up(id, line) {
    if (this.live || this.id !== id) return; const { ctx } = this, { tts, voice } = ctx; this.live = true; if (id === 'es') { ctx.call('webcall.paired').then(() => toast('Telefonun eşleşti.'), () => {}); setTimeout(() => { if (this.id === 'es') this.end(); }, 1500); return; }
    if (!this.remote) return void ctx.call('webcall.hangup');      // telefonun sesi yoksa bilgisayarın mikrofonuna düşme
    this.beat = 0; const { dc, pc } = this; let koptu = 0; clearInterval(this.nabiz); this.nabiz = setInterval(() => { if (dc.readyState === 'open') dc.send('var'); koptu = pc.connectionState === 'disconnected' ? koptu + 1 : 0; if (koptu > 3 || (this.beat && performance.now() - this.beat > 9000)) { clearInterval(this.nabiz); ctx.call('webcall.hangup').catch(() => {}); } }, 2000);      // telefon habersiz giderse en çok 9 saniyede kapanır
    this.goz = null; if (this.eye) { this.goz = new Goz(ctx, (m) => this.post(m)); this.goz.attach(this.eye); }
    this.was = voice.on; tts.stop(); if (voice.on) voice.stop(); tts.enabled = true; tts.core.route(line); tts.core.onLine = (l) => this.pc?.getTransceivers().find((x) => x.receiver.track.kind === 'audio')?.sender.replaceTrack(l.stream.getAudioTracks()[0]).catch(() => {}); this.pipe = el('audio', { muted: true, autoplay: true }); this.pipe.srcObject = this.remote; voice.start(this.remote);      // Chrome uzak sesi ancak bir öğeye bağlıyken akıtır
    this.bar = el('div.gorusme', { role: 'status', 'aria-label': 'Telefon görüşmesi' }, el('b', {}, 'Telefonda konuşuyoruz'), btn('Kapat', () => ctx.call('webcall.hangup').catch(() => this.end()), '.sm')); document.body.append(this.bar); ctx.call('webcall.up', { id }).catch(() => {}); ctx.waiting?.().forEach((a) => this.ask(a));
  }
  end() {
    clearInterval(this.nabiz); if (!this.id) return; this.goz?.end(); this.goz = this.eye = null; const { tts, voice } = this.ctx, talk = this.live && this.id !== 'es', { pc, dc } = this; if (talk && dc?.readyState === 'open') dc.send('kapat'); this.id = this.pc = this.dc = null; this.live = false; setTimeout(() => pc?.close(), 300);
    if (talk) { voice.stop(); tts.stop(); tts.core.route(null); tts.enabled = this.ctx.prefs.speak; if (this.was && this.ctx.prefs.wake) voice.start(); }      // görüşme bitti: mikrofon yalnızca uyandırma sözü bekleniyorsa yeniden açılır
    this.remote = null; this.pipe = null; this.bar?.remove(); this.bar = null;
  }
}
