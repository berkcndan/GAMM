// Telefon hattının ortak parçası: şifreleme, sıkıştırma, telsiz sesi. docs/ara/hat.js bunun birebir kopyasıdır (test denetler).
export const ICE = [{ urls: ['stun:stun.cloudflare.com:3478', 'stun:stun.l.google.com:19302'] }];
export const b64 = (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 8192) s += String.fromCharCode(...u8.subarray(i, i + 8192)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
export const un64 = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
const pipe = async (u8, t) => new Uint8Array(await new Response(new Blob([u8]).stream().pipeThrough(t)).arrayBuffer()), aad = (call, from) => new TextEncoder().encode(`gamm|${call}|${from}`);
/** Anahtar yalnızca karekodla telefona geçer; aradaki sunucu şifreli veriden başka şey görmez. call ve from da mühürlüdür: başka aramanın ya da kendi mesajının tekrarı açılmaz. */
export class Kilit {
  static async from(secret) { const k = new Kilit(); k.key = await crypto.subtle.importKey('raw', un64(secret), 'AES-GCM', false, ['encrypt', 'decrypt']); return k; }
  async seal(u8, call, from) { const iv = crypto.getRandomValues(new Uint8Array(12)), c = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: aad(call, from) }, this.key, u8)), o = new Uint8Array(12 + c.length); o.set(iv); o.set(c, 12); return o; }
  async open(u8, call, from) { return new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: u8.subarray(0, 12), additionalData: aad(call, from) }, this.key, u8.subarray(12))); }
  async pack(obj, call, from) { return b64(await this.seal(await pipe(new TextEncoder().encode(JSON.stringify(obj)), new CompressionStream('deflate')), call, from)); }
  async unpack(s, call, from) { return JSON.parse(new TextDecoder().decode(await pipe(await this.open(un64(s), call, from), new DecompressionStream('deflate')))); }
}
/** Bağlantı adayları toplanınca (ya da süre dolunca) tek parça SDP. */
export async function sdp(pc, ms = 2500) { if (pc.iceGatheringState !== 'complete') await new Promise((ok) => { const t = setTimeout(ok, ms); pc.addEventListener('icegatheringstatechange', () => { if (pc.iceGatheringState === 'complete') { clearTimeout(t); ok(); } }); }); return pc.localDescription.sdp; }
// Telsiz sesi: 16 kHz, örnek başına 8 bit (µ-law). Her tarayıcı aynı biçimde açar.
const enc = (x) => { const s = x < 0 ? 128 : 0; x = Math.min(32635, Math.abs(x)) + 132; const e = 24 - Math.clz32(x); return ~(s | (e << 4) | ((x >> (e + 3)) & 15)) & 255; }, dec = (u) => { u = ~u & 255; const t = (((u & 15) << 3) + 132 << ((u >> 4) & 7)) - 132; return u & 128 ? -t : t; };
export async function squeeze(buf) { const n = Math.ceil(buf.duration * 16000), o = new OfflineAudioContext(1, Math.max(1, n), 16000), s = o.createBufferSource(); s.buffer = buf; s.connect(o.destination); s.start(); const c = (await o.startRendering()).getChannelData(0); return Uint8Array.from(c, (v) => enc(Math.round(Math.max(-1, Math.min(1, v)) * 32767))); }
export function stretch(ctx, u8) { const b = ctx.createBuffer(1, Math.max(1, u8.length), 16000), c = b.getChannelData(0); for (let i = 0; i < u8.length; i++) c[i] = dec(u8[i]) / 32768; return b; }
