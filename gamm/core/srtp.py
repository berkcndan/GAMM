"""SRTP (RFC 3711), AES_CM_128_HMAC_SHA1_80. Ek paket gerekmesin diye saf Python; saniyede ~100 küçük paket için yeterli."""
from __future__ import annotations

import hashlib
import hmac
import struct


def _tables():
    p, q, sbox = 1, 1, [0] * 256
    while True:
        p ^= ((p << 1) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    t0 = []
    for s in sbox:
        d = ((s << 1) ^ (0x1B if s & 0x80 else 0)) & 0xFF
        t0.append(d << 24 | s << 16 | s << 8 | d ^ s)
    ror = lambda t: [(x >> 8 | x << 24) & 0xFFFFFFFF for x in t]
    t1 = ror(t0)
    t2 = ror(t1)
    return sbox, t0, t1, t2, ror(t2)


S, T0, T1, T2, T3 = _tables()


class Aes:
    def __init__(self, key: bytes):
        n = len(key) // 4                                        # 4: AES-128 (SRTP) · 8: AES-256 (mühür)
        w, r = list(struct.unpack(f">{n}I", key)), 1
        for i in range(n, 4 * (n + 7)):
            t = w[-1]
            if n == 8 and i % 8 == 4:
                t = S[t >> 24] << 24 | S[t >> 16 & 255] << 16 | S[t >> 8 & 255] << 8 | S[t & 255]
            if i % n == 0:
                t = (t << 8 | t >> 24) & 0xFFFFFFFF
                t = S[t >> 24] << 24 | S[t >> 16 & 255] << 16 | S[t >> 8 & 255] << 8 | S[t & 255]
                t ^= r << 24
                r = (r << 1) ^ (0x11B if r & 0x80 else 0)
            w.append(w[-n] ^ t)
        self.k, self.end = w, 4 * (n + 6)

    def block(self, n: int) -> bytes:
        k = self.k
        a, b, c, d = (n >> 96 & 0xFFFFFFFF) ^ k[0], (n >> 64 & 0xFFFFFFFF) ^ k[1], (n >> 32 & 0xFFFFFFFF) ^ k[2], (n & 0xFFFFFFFF) ^ k[3]
        for i in range(4, self.end, 4):
            a, b, c, d = (T0[a >> 24] ^ T1[b >> 16 & 255] ^ T2[c >> 8 & 255] ^ T3[d & 255] ^ k[i], T0[b >> 24] ^ T1[c >> 16 & 255] ^ T2[d >> 8 & 255] ^ T3[a & 255] ^ k[i + 1],
                          T0[c >> 24] ^ T1[d >> 16 & 255] ^ T2[a >> 8 & 255] ^ T3[b & 255] ^ k[i + 2], T0[d >> 24] ^ T1[a >> 16 & 255] ^ T2[b >> 8 & 255] ^ T3[c & 255] ^ k[i + 3])
        f = lambda w, x, y, z, q: (S[w >> 24] << 24 | S[x >> 16 & 255] << 16 | S[y >> 8 & 255] << 8 | S[z & 255]) ^ q
        return struct.pack(">4I", f(a, b, c, d, k[self.end]), f(b, c, d, a, k[self.end + 1]), f(c, d, a, b, k[self.end + 2]), f(d, a, b, c, k[self.end + 3]))

    def ctr(self, iv: int, data: bytes) -> bytes:
        n = len(data)
        ks = b"".join(self.block(iv + i) for i in range((n + 15) // 16))[:n]
        return (int.from_bytes(data, "big") ^ int.from_bytes(ks, "big")).to_bytes(n, "big") if n else b""


class Srtp:
    """Tek yön. key: 30 bayt (16 anahtar + 14 tuz)."""

    def __init__(self, key: bytes):
        if len(key) != 30:
            raise ValueError("SRTP anahtarı 30 bayt olmalı")
        master, salt = Aes(key[:16]), int.from_bytes(key[16:], "big")
        d = lambda label, n: master.ctr((salt ^ label << 48) << 16, bytes(n))
        self.aes, self.auth, self.salt = Aes(d(0, 16)), d(1, 20), int.from_bytes(d(2, 14), "big")
        self.roc, self.top, self.seen = 0, None, set()

    def _iv(self, ssrc: int, index: int) -> int:
        return (self.salt << 16) ^ (ssrc << 64) ^ (index << 16)

    def _tag(self, p: bytes, roc: int) -> bytes:
        return hmac.new(self.auth, p + struct.pack(">I", roc), hashlib.sha1).digest()[:10]

    @staticmethod
    def _head(p: bytes) -> int:
        n = 12 + 4 * (p[0] & 15)
        return n + 4 + 4 * struct.unpack_from(">H", p, n + 2)[0] if p[0] & 16 else n

    def protect(self, p: bytes) -> bytes:
        seq, ssrc = struct.unpack_from(">H", p, 2)[0], struct.unpack_from(">I", p, 8)[0]
        if self.top is not None and seq < self.top and self.top - seq > 32768:
            self.roc += 1
        self.top = seq
        h = self._head(p)
        out = p[:h] + self.aes.ctr(self._iv(ssrc, self.roc << 16 | seq), p[h:])
        return out + self._tag(out, self.roc)

    def unprotect(self, p: bytes) -> bytes | None:
        """Doğrulanamayan ya da ikinci kez gelen paket None döner."""
        if len(p) < 22 or p[0] >> 6 != 2:
            return None
        body, tag = p[:-10], p[-10:]
        seq, ssrc = struct.unpack_from(">H", p, 2)[0], struct.unpack_from(">I", p, 8)[0]
        roc = self.roc
        if self.top is not None:
            roc += 1 if self.top - seq > 32768 else -1 if seq - self.top > 32768 and roc else 0
        index = roc << 16 | seq
        if index in self.seen or not hmac.compare_digest(self._tag(body, roc), tag):
            return None
        if self.top is None or index > (self.roc << 16 | self.top):
            self.roc, self.top = roc, seq
        self.seen.add(index)
        if len(self.seen) > 1024:
            self.seen = {i for i in self.seen if i > index - 512}
        h = self._head(body)
        return body[:h] + self.aes.ctr(self._iv(ssrc, index), body[h:]) if h <= len(body) else None
