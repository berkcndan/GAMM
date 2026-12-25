"""Telefon hattının sesi: RTP/SRTP ve en küçük ICE. sip.py kullanır."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import struct
import time
import zlib

from .srtp import Srtp

log = logging.getLogger("gamm.sip")
FRAME, MAGIC = 160, 0x2112A442


class SipError(ValueError):
    def __init__(self, text: str, code: int = 0):
        super().__init__(text)
        self.code = code


class Udp(asyncio.DatagramProtocol):
    def __init__(self, fn):
        self.fn = fn

    def datagram_received(self, data, addr):
        self.fn(data, addr)

    def error_received(self, exc):
        log.debug("udp: %r", exc)


# ---------- ses kanalı: RTP/SRTP + en küçük ICE ----------
class Media:
    def __init__(self, secure: bool, on_frame):
        self.secure, self.on_frame = secure, on_frame
        self.key, self.ufrag, self.pwd = os.urandom(30), secrets.token_hex(4), secrets.token_hex(12)
        self.tx = Srtp(self.key) if secure else None
        self.rx: Srtp | None = None
        self._rxkey, self.pt, self.to = b"", 8, None
        self.ssrc, self.seq, self.ts = struct.unpack(">I", os.urandom(4))[0], struct.unpack(">H", os.urandom(2))[0] >> 1, 0
        self.out, self.cands, self.rice, self.checks, self.valid = bytearray(), {}, None, {}, {}
        self.want, self.hold, self.got, self.lost, self.nominated = None, {}, 0, 0, None
        self.rxt = 0.0
        self.ver, self.sid, self.task = 0, int(time.time()), None

    async def open(self) -> None:
        self.udp, _ = await asyncio.get_running_loop().create_datagram_endpoint(lambda: Udp(self._recv), local_addr=("0.0.0.0", 0))
        self.port = self.udp.get_extra_info("sockname")[1]

    def sdp(self, ip: str) -> bytes:
        self.ver += 1
        l = ["v=0", f"o=- {self.sid} {self.ver} IN IP4 {ip}", "s=GAMM", f"c=IN IP4 {ip}", "t=0 0"]
        if self.secure:
            l += [f"a=ice-ufrag:{self.ufrag}", f"a=ice-pwd:{self.pwd}"]
        l += [f"m=audio {self.port} RTP/{'S' if self.secure else ''}AVP 8 0 101", "a=rtpmap:8 PCMA/8000", "a=rtpmap:0 PCMU/8000", "a=rtpmap:101 telephone-event/8000", "a=fmtp:101 0-16", "a=ptime:20", "a=sendrecv"]
        if self.secure:
            l += [f"a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:{base64.b64encode(self.key).decode()}", "a=rtcp-mux", f"a=candidate:1 1 UDP 2130706431 {ip} {self.port} typ host"]
        return ("\r\n".join(l) + "\r\n").encode()

    def remote(self, body: bytes) -> None:
        t = body.decode("utf-8", "replace")
        m = re.search(r"^m=audio (\d+) RTP/(S?)AVPF? ([\d ]+)", t, re.M)
        if not m or m[1] == "0":
            raise SipError("karşı taraf sesi kabul etmedi", 488)
        audio = t[m.start():].split("\nm=")[0]
        c = re.search(r"^c=IN IP4 (\S+)", audio, re.M) or re.search(r"^c=IN IP4 (\S+)", t, re.M)
        pts = [int(x) for x in m[3].split() if x in ("8", "0")]
        if not pts or not c:
            raise SipError("ortak ses biçimi yok", 488)
        self.pt = pts[0]
        if self.secure:
            k = re.search(r"^a=crypto:\d+ AES_CM_128_HMAC_SHA1_80 inline:([A-Za-z0-9+/=]+)", audio, re.M)
            if not k or not m[2]:
                raise SipError("karşı taraf şifreli sesi kabul etmedi", 488)       # şifresize sessizce düşülmez
            key = base64.b64decode(k[1] + "=" * (-len(k[1]) % 4))
            if key != self._rxkey:
                self._rxkey, self.rx = key, Srtp(key)
        if not self.nominated:
            self.to = (c[1], int(m[1]))
        u, p = re.search(r"^a=ice-ufrag:(\S+)", audio, re.M) or re.search(r"^a=ice-ufrag:(\S+)", t, re.M), re.search(r"^a=ice-pwd:(\S+)", audio, re.M) or re.search(r"^a=ice-pwd:(\S+)", t, re.M)
        if self.secure and u and p:
            self.rice = (u[1], p[1])
            for prio, ip, port in re.findall(r"^a=candidate:\S+ 1 [Uu][Dd][Pp] (\d+) ([\d.]+) (\d+) typ", audio, re.M):
                self.cands.setdefault((ip, int(port)), int(prio))
        if not self.task:
            self.task = asyncio.create_task(self._run())

    # ---- ICE (RFC 8445, denetleyen taraf) ----
    def _stun(self, typ: int, tid: bytes, attrs: list[tuple[int, bytes]], key: str) -> bytes:
        body = b"".join(struct.pack(">HH", t, len(v)) + v + bytes(-len(v) % 4) for t, v in attrs)
        head = lambda n: struct.pack(">HHI", typ, n, MAGIC) + tid
        body += struct.pack(">HH", 8, 20) + hmac.new(key.encode(), head(len(body) + 24) + body, hashlib.sha1).digest()
        crc = zlib.crc32(head(len(body) + 8) + body) ^ 0x5354554E
        return head(len(body) + 8) + body + struct.pack(">HHI", 0x8028, 4, crc)

    def _check(self, addr, use: bool = False) -> None:
        tid = os.urandom(12)
        self.checks[tid] = addr
        a = [(6, f"{self.rice[0]}:{self.ufrag}".encode()), (0x24, struct.pack(">I", 1862270975)), (0x802A, struct.pack(">Q", self.sid)), *([(0x25, b"")] if use else [])]
        self.udp.sendto(self._stun(1, tid, a, self.rice[1]), addr)

    def _on_stun(self, d: bytes, addr) -> None:
        typ, tid = struct.unpack_from(">H", d)[0], d[8:20]
        if typ == 0x101 and tid in self.checks:
            a = self.checks.pop(tid)
            self.valid.setdefault(a, self.cands.get(a, 0))
        elif typ == 1 and self.secure:
            x = struct.pack(">BBHI", 0, 1, addr[1] ^ MAGIC >> 16, int.from_bytes(bytes(map(int, addr[0].split("."))), "big") ^ MAGIC)
            self.udp.sendto(self._stun(0x101, tid, [(0x20, x)], self.pwd), addr)
            if self.rice and addr not in self.cands and len(self.cands) < 24:
                self.cands[addr] = 1                             # NAT arkasından gelen yeni adres

    async def _ice(self) -> None:
        for i in range(40):                                      # ~8 sn; bu sırada ses varsayılan adrese zaten akar
            for a in [a for a in self.cands if a not in self.valid]:
                self._check(a)
                await asyncio.sleep(.02)
            await asyncio.sleep(.18)
            if self.valid and (i >= 4 or max(self.valid.values()) == max(self.cands.values())):
                self.to = self.nominated = max(self.valid, key=self.valid.get)
                for _ in range(3):
                    self._check(self.nominated, True)
                    await asyncio.sleep(.1)
                log.info("ice: yol bulundu")
                return
        log.info("ice: yanıt yok, varsayılan yol")

    # ---- ses ----
    def _recv(self, d: bytes, addr) -> None:
        if len(d) < 12:
            return
        if d[0] < 2 and len(d) >= 20:
            return self._on_stun(d, addr)
        if d[0] >> 6 != 2 or 64 <= (d[1] & 127) <= 95:            # RTCP
            return
        if self.secure:
            d = self.rx.unprotect(d) if self.rx else None
        if not d or (d[1] & 127) not in (0, 8):
            return
        h, seq = Srtp._head(d), struct.unpack_from(">H", d, 2)[0]
        self._order(seq, d[1] & 127, d[h:])

    def _order(self, seq: int, pt: int, data: bytes) -> None:
        if self.want is None:
            self.want = seq
        if (seq - self.want) & 0xFFFF > 32768:
            return                                               # geç kalmış ya da ikinci kopya
        self.hold[seq] = (pt, data)
        self.rxt = time.perf_counter()
        while self.hold:
            if self.want in self.hold:
                self.got += 1
                self.on_frame(*self.hold.pop(self.want))
            elif max((s - self.want) & 0xFFFF for s in self.hold) >= 4:       # 80 ms bekledi, kayıp say
                self.lost += 1
                self.on_frame(8, b"\xd5" * FRAME)
                if min((s - self.want) & 0xFFFF for s in self.hold) > 50:
                    self.want = (min(self.hold, key=lambda s: (s - self.want) & 0xFFFF) - 1) & 0xFFFF
            else:
                break
            self.want = (self.want + 1) & 0xFFFF

    async def _run(self) -> None:
        ice = asyncio.create_task(self._ice()) if self.rice else None
        t0, n, prev, quiet = time.perf_counter(), 0, b"", {8: b"\xd5", 0: b"\xff"}
        try:
            while True:
                while n * .02 <= time.perf_counter() - t0:
                    chunk = bytes(self.out[:FRAME])
                    del self.out[:FRAME]
                    chunk += quiet[self.pt] * (FRAME - len(chunk))
                    p = struct.pack(">BBHII", 0x80, self.pt, self.seq, self.ts, self.ssrc) + chunk
                    self.seq, self.ts, n = (self.seq + 1) & 0xFFFF, (self.ts + FRAME) & 0xFFFFFFFF, n + 1
                    p = self.tx.protect(p) if self.tx else p
                    if self.to:
                        self.udp.sendto(p, self.to)
                        if self.secure and prev:                 # ücretsiz aktarma sunucusu paket düşürür: her paket iki kez gider
                            self.udp.sendto(prev, self.to)
                    prev = p
                    if self.rxt and time.perf_counter() - self.rxt > .12:      # karşı taraf susunca paket kesilebilir: sessizlik say
                        self.on_frame(8, b"\xd5" * FRAME)
                await asyncio.sleep(max(.001, n * .02 - (time.perf_counter() - t0)))
        finally:
            if ice:
                ice.cancel()

    def close(self) -> None:
        if self.task:
            self.task.cancel()
        if hasattr(self, "udp"):
            self.udp.close()
