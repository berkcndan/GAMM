// Arkadaşların telefonları: yalnızca ders isteklerini çekirdeğe taşır. Ekranda hiçbir şey göstermez.
import { Topla, yolla } from './ders/parca.js';
import { ICE, Kilit, mark, sdp } from './hat.js';
export class Misafir {
  constructor(ctx) {
    this.ctx = ctx; this.acik = new Map(); ctx.on('guest.offer', (d) => this.gel(d).catch((e) => console.warn('ders hattı:', e.message)));
    ctx.on('guest.out', (d) => { for (const c of this.acik.values()) if (c.g === d.g && c.dc?.readyState === 'open') yolla(c.dc, d.m); }); ctx.on('guest.end', (d) => { for (const [k, c] of this.acik) if (c.g === d.g) { c.pc.close(); this.acik.delete(k); } });
  }
  async gel({ g, c, key, src, payload: p }) {
    const k = await Kilit.from(key), m = await k.unpack(String(p.metadata?.z || ''), c, 't'); if (m.iz !== mark(p.sdp.sdp)) throw new Error('mühür tutmadı');
    for (const [x, o] of this.acik) if (o.src === src || ['failed', 'closed'].includes(o.pc.connectionState)) { o.pc.close(); this.acik.delete(x); } if (this.acik.size >= 10) throw new Error('çok bağlantı');
    const pc = new RTCPeerConnection({ iceServers: ICE }), o = { g, src, pc, dc: null }, bit = () => { pc.close(); if (this.acik.get(c) === o) this.acik.delete(c); }; this.acik.set(c, o); setTimeout(() => { if (o.dc?.readyState !== 'open') bit(); }, 45000); pc.onconnectionstatechange = () => { if (pc.connectionState === 'failed') bit(); };
    pc.ondatachannel = (e) => {
      const dc = o.dc = e.channel, t = new Topla(), go = async () => dc.send(await k.pack({ iz: mark(pc.localDescription.sdp), hedef: m.iz }, c, 'p')); dc.onclose = bit; if (dc.readyState === 'open') go(); else dc.onopen = go;
      dc.onmessage = async (x) => { let q; try { const s = t.al(x.data); if (!s) return; q = JSON.parse(s); } catch { return; } if (q.n) return yolla(dc, { n: 1 }); let r; try { r = await this.ctx.call('guest.run', { g, c: String(q.c), d: q.d }); } catch { r = { x: 'Bilgisayardaki GAMM cevap veremedi.' }; } yolla(dc, { i: q.i, ...r }); };
    };
    await pc.setRemoteDescription({ type: 'offer', sdp: p.sdp.sdp }); await pc.setLocalDescription(await pc.createAnswer()); await this.ctx.call('guest.answer', { g, src, payload: { sdp: { type: 'answer', sdp: await sdp(pc) }, type: 'data', connectionId: p.connectionId, browser: 'chrome' } });
  }
}
