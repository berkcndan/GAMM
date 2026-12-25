// Telefonla konuşma: bildirimden açılan sayfayla doğrudan (WebRTC) ya da olmazsa telsiz düzeninde. GAMM'ın kulağı ve ağzı telefona bağlanır.
import { btn, el, toast } from './dom.js';
import { ICE, Kilit, b64, sdp, squeeze, un64 } from './hat.js';
import * as net from './net.js';
export class WebAra {
  constructor(ctx) { this.ctx = ctx; ctx.on('webcall.ring', (d) => this.ring(d).catch((e) => { toast(`Telefon hattı kurulamadı: ${e.message}`); ctx.call('webcall.fail', { id: d.id }).catch(() => {}); })); ctx.on('webcall.msg', (d) => { this.q = (this.q || Promise.resolve()).then(() => this.got(d)).catch(() => {}); }); ctx.on('webcall.end', () => this.end()); }
  async send(o) { await this.ctx.call('webcall.send', { call: this.id, d: await this.k.pack(o, this.id, 'p') }); }
  async ring({ id, key }) {
    this.end(); const { tts } = this.ctx; if (!tts.core.ready) throw new Error('önce GAMM’ın kendi sesini kur (Panel > GAMM > Erkek ses)');
    this.id = id; this.k = await Kilit.from(key); this.seq = 0; const pc = this.pc = new RTCPeerConnection({ iceServers: ICE }); this.line = tts.core.line(); pc.addTrack(this.line.stream.getAudioTracks()[0], this.line.stream);
    pc.ontrack = (e) => { this.remote = e.streams[0] || new MediaStream([e.track]); }; pc.onconnectionstatechange = () => { if (this.pc !== pc) return; if (pc.connectionState === 'connected') this.up('canli'); if (['failed', 'closed'].includes(pc.connectionState) && this.mode === 'canli') this.ctx.call('webcall.hangup').catch(() => {}); };
    await pc.setLocalDescription(await pc.createOffer()); await this.send({ k: 'teklif', sdp: await sdp(pc) });
  }
  async got({ call, d, data }) {
    if (call !== this.id || !this.k) return;
    if (data) { if (this.mode === 'telsiz') await this.hear(await this.k.open(un64(data), call, 't')); return; }
    const m = await this.k.unpack(d, call, 't');
    if (m.k === 'cevap' && this.pc?.signalingState === 'have-local-offer') await this.pc.setRemoteDescription({ type: 'answer', sdp: m.sdp });
    if (m.k === 'telsiz' && !this.mode) this.up('telsiz'); if (m.k === 'hayir') this.ctx.call('webcall.reject', { id: call }).catch(() => {}); if (m.k === 'kapat') this.ctx.call('webcall.hangup').catch(() => {});
  }
  up(mode) {
    if (this.mode) return; const { ctx } = this, { tts, voice } = ctx; this.mode = mode; this.was = voice.on; tts.stop(); if (voice.on) voice.stop(); tts.enabled = true;
    if (mode === 'canli') { tts.core.route(this.line); this.pipe = el('audio', { muted: true, autoplay: true }); this.pipe.srcObject = this.remote; voice.start(this.remote); }      // Chrome uzak sesi ancak bir öğeye bağlıyken akıtır
    else { this.pc?.close(); this.pc = null; tts.core.relay = { play: (b) => { this.out = (this.out || Promise.resolve()).then(async () => ctx.call('webcall.audio', { call: this.id, data: b64(await this.k.seal(await squeeze(b), this.id, 'p')), n: this.seq++ })).catch((e) => toast(e.message)); }, stop: () => this.send({ k: 'sus' }).catch(() => {}) }; }
    this.bar = el('div.gorusme', { role: 'status', 'aria-label': 'Telefon görüşmesi' }, el('b', {}, 'Telefonda konuşuyoruz'), el('small', {}, mode === 'canli' ? 'doğrudan hat' : 'telsiz düzeni'), btn('Kapat', () => ctx.call('webcall.hangup').catch(() => this.end()), '.sm')); document.body.append(this.bar); ctx.call('webcall.up', { id: this.id, mode }).catch(() => {});
  }
  /** Telsiz: gelen ses parçası tek bir söz olarak kulağa verilir. */
  async hear(u8) {
    this.ear ??= new AudioContext({ sampleRate: 16000 }); const c = (await this.ear.decodeAudioData(u8.slice().buffer)).getChannelData(0); this.ctx.tts.stop(); net.voice('start', { utt: `web${++this.seq}`, during_tts: false });
    for (let i = 0; i < c.length; i += 3200) net.audio(Int16Array.from(c.subarray(i, i + 3200), (v) => Math.max(-1, Math.min(1, v)) * 32767).buffer); net.voice('end');
  }
  end() {
    if (!this.id) return; const { tts, voice } = this.ctx, had = this.mode; if (had) this.send({ k: 'kapat' }).catch(() => {}); const pc = this.pc; this.id = this.mode = this.pc = null; setTimeout(() => pc?.close(), 200);
    if (had) { if (had === 'canli') voice.stop(); tts.stop(); tts.core.relay = null; tts.core.route(null); tts.enabled = this.ctx.prefs.speak; if (this.was) voice.start(); } this.pipe = null; this.bar?.remove(); this.bar = null;
  }
}
