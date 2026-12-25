"""Küçük SIP istemcisi: bir hesaba bağlanır, TEK bir hedefi arar, sesi iki yönlü taşır. Yalnızca egress.phone() açar.

Taşıma: TLS (Linphone; ses SRTP ile şifreli, ICE ile en sağlam yol) ya da UDP (SIP hizmetleri). Ses: G.711, 8 kHz, 20 ms.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import secrets
import ssl
import time
from dataclasses import dataclass

from .hat import Media, SipError, Udp as _Udp

log = logging.getLogger("gamm.sip")
WHY = {403: "sunucu aramaya izin vermedi", 404: "aranan hesap bulunamadı", 408: "telefona ulaşılamadı", 480: "telefon şu an ulaşılamıyor", 486: "meşgul", 487: "açılmadı", 488: "ses biçimi uyuşmadı",
       402: "hesapta bakiye yok", 503: "arama hizmeti şu an çalışmıyor", 603: "reddedildi", 600: "meşgul"}
_SHORT = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact", "l": "content-length", "c": "content-type"}


@dataclass
class Account:
    server: str
    user: str
    password: str
    tls: bool = True
    port: int = 0


class Msg:
    def __init__(self, raw: bytes):
        head, _, self.body = raw.partition(b"\r\n\r\n")
        lines = re.sub(r"\r\n[ \t]+", " ", head.decode("utf-8", "replace")).split("\r\n")
        self.start, self.h = lines[0], []
        for l in lines[1:]:
            k, sep, v = l.partition(":")
            if sep:
                k = k.strip().lower()
                self.h.append((_SHORT.get(k, k), v.strip()))
        p = self.start.split(" ", 2)
        self.code = int(p[1]) if p[0].startswith("SIP/") and len(p) > 1 and p[1].isdigit() else 0
        self.method = "" if self.code else p[0]

    def get(self, k: str) -> str:
        return next((v for n, v in self.h if n == k), "")

    def all(self, k: str) -> list[str]:
        return [v for n, v in self.h if n == k]

    @property
    def cseq(self) -> tuple[int, str]:
        n, _, m = self.get("cseq").partition(" ")
        return int(n) if n.isdigit() else 0, m.strip()


def digest(ch: str, user: str, pw: str, method: str, uri: str) -> str | None:
    f = {k.lower(): a or b for k, a, b in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))', ch)}
    alg = f.get("algorithm", "MD5").upper()
    fn = {"MD5": hashlib.md5, "SHA-256": hashlib.sha256}.get(alg)
    if not fn or not ch.lower().startswith("digest") or ("qop" in f and "auth" not in re.split(r"[,\s]+", f["qop"])):
        return None
    H = lambda s: fn(s.encode()).hexdigest()
    ha1, ha2, nonce, realm = H(f"{user}:{f.get('realm', '')}:{pw}"), H(f"{method}:{uri}"), f.get("nonce", ""), f.get("realm", "")
    out = f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{uri}", algorithm={alg}'
    if "qop" in f:
        cn = secrets.token_hex(8)
        out += f', qop=auth, nc=00000001, cnonce="{cn}", response="{H(f"{ha1}:{nonce}:00000001:{cn}:auth:{ha2}")}"'
    else:
        out += f', response="{H(f"{ha1}:{nonce}:{ha2}")}"'
    return out + (f', opaque="{f["opaque"]}"' if "opaque" in f else "")


# ---------- arama ----------
class Call:
    def __init__(self, acct: Account, target: str, on_frame, on_end, ctx: ssl.SSLContext | None = None):
        self.a, self.target, self.on_end, self.ctx = acct, target, on_end, ctx
        self.uri = f"sip:{target}@{acct.server}"
        self.media = Media(acct.tls, on_frame)
        self.cid, self.tag, self.n = f"{secrets.token_hex(12)}@gamm", secrets.token_hex(6), 0
        self.wait: dict[tuple[int, str], asyncio.Queue] = {}
        self.state, self.to, self.contact, self.route = "new", f"<{self.uri}>", self.uri, []
        self.ack, self.ip, self.invite, self.jobs = b"", "0.0.0.0", None, []
        self.w = self.u = None
        self.logged = False

    # ---- taşıma ----
    async def open(self) -> None:
        port = self.a.port or (5061 if self.a.tls else 5060)
        try:
            if self.a.tls:
                r, self.w = await asyncio.wait_for(asyncio.open_connection(self.a.server, port, ssl=self.ctx or ssl.create_default_context(), server_hostname=self.a.server), 12)
                self.ip, self.lport = self.w.get_extra_info("sockname")[:2]
                self.jobs.append(asyncio.create_task(self._read(r)))
            else:
                self.u, _ = await asyncio.get_running_loop().create_datagram_endpoint(lambda: _Udp(lambda d, a: self._on(d)), remote_addr=(self.a.server, port))
                self.ip, self.lport = self.u.get_extra_info("sockname")[:2]
        except (OSError, asyncio.TimeoutError, ssl.SSLError) as e:
            raise SipError(f"arama sunucusuna bağlanılamadı ({type(e).__name__})") from None
        self.jobs.append(asyncio.create_task(self._alive()))

    async def _alive(self) -> None:
        while True:
            await asyncio.sleep(25)
            self._send(b"\r\n\r\n")

    def _send(self, raw: bytes) -> None:
        if self.w and not self.w.is_closing():
            self.w.write(raw)
        elif self.u:
            self.u.sendto(raw)

    async def _read(self, r: asyncio.StreamReader) -> None:
        try:
            while True:
                line = await r.readline()
                if not line:
                    break
                if not line.strip():
                    continue
                head = line + await r.readuntil(b"\r\n\r\n")
                n = int(Msg(head).get("content-length") or 0)
                if n > 65536:
                    break
                self._on(head + (await r.readexactly(n) if n else b""))
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError) as e:
            log.info("bağlantı koptu: %r", e)
        for q in self.wait.values():
            q.put_nowait(None)
        self._ended("bağlantı koptu")

    def _on(self, raw: bytes) -> None:
        if not raw.strip():
            return
        m = Msg(raw)
        if not m.code:
            return self._request(m)
        if q := self.wait.get(m.cseq):
            q.put_nowait(m)
        elif m.cseq[1] == "INVITE" and 200 <= m.code < 300 and self.ack:
            self._send(self.ack)                                 # sunucu ACK'i duymamış, 200'ü tekrarladı

    # ---- istekler ----
    def _build(self, method: str, uri: str, n: int, to: str, branch: str, extra=(), body: bytes = b"", route=(), cid: str = "", tag: str = "") -> bytes:
        tr = "TLS" if self.a.tls else "UDP"
        h = [f"{method} {uri} SIP/2.0", f"Via: SIP/2.0/{tr} {self.ip}:{self.lport};branch={branch};rport", "Max-Forwards: 70", *(f"Route: {r}" for r in route),
             f'From: "GAMM" <sip:{self.a.user}@{self.a.server}>;tag={tag or self.tag}', f"To: {to}", f"Call-ID: {cid or self.cid}", f"CSeq: {n} {method}", f"Contact: {self._contact()}",
             "User-Agent: GAMM", "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, UPDATE, INFO", *extra, *(["Content-Type: application/sdp"] if body else []), f"Content-Length: {len(body)}"]
        return ("\r\n".join(h) + "\r\n\r\n").encode() + body

    def _contact(self) -> str:
        return f"<sip:{self.a.user}@{self.ip}:{self.lport}{';transport=tls' if self.a.tls else ''}>"

    async def _ask(self, method: str, uri: str, *, to: str, body: bytes = b"", extra=(), route=(), cid: str = "", tag: str = "", timeout: float = 20, progress=None) -> Msg:
        """Kimlik sorusunu yanıtlayarak isteği tamamlar. INVITE'ta 1xx progress'e verilir."""
        auth: list[str] = []
        for turn in range(3):
            self.n += 1
            n, branch, q = self.n, "z9hG4bK" + secrets.token_hex(8), asyncio.Queue()
            raw = self._build(method, uri, n, to, branch, [*extra, *auth], body, route, cid, tag)
            self.wait[(n, method)] = q
            if method == "INVITE":
                self.invite = (n, branch)
            self._send(raw)
            end, gap, provisional = time.monotonic() + timeout, .5, False
            try:
                while True:
                    left = end - time.monotonic()
                    if left <= 0:
                        raise SipError(WHY[408], 408)
                    try:
                        m = await asyncio.wait_for(q.get(), left if self.a.tls or provisional else min(gap, left))
                    except asyncio.TimeoutError:
                        if not self.a.tls and not provisional:   # UDP'de kaybolmuş olabilir
                            self._send(raw)
                            gap = min(gap * 2, 4)
                        continue
                    if m is None:
                        raise SipError("arama sunucusuyla bağlantı koptu")
                    if m.code < 200:
                        provisional = True
                        if progress and m.code >= 180:
                            progress()
                        continue
                    break
            finally:
                if method != "INVITE" or time.monotonic() < end:
                    self.wait.pop((n, method), None)
            if method == "INVITE" and m.code >= 300:
                self._send(self._build("ACK", uri, n, m.get("to"), branch, route=route))
            if m.code not in (401, 407) or auth and turn >= 2:
                return m
            name, reply = ("www-authenticate", "Authorization") if m.code == 401 else ("proxy-authenticate", "Proxy-Authorization")
            d = next((x for c in m.all(name) if (x := digest(c, self.a.user, self.a.password, method, uri))), None)
            if not d or (auth and "stale=true" not in m.get(name).lower().replace('"', "") and any(a.startswith(reply + ":") for a in auth)):
                raise SipError("kullanıcı adı ya da şifre yanlış", m.code)
            auth = [a for a in auth if not a.startswith(reply + ":")] + [f"{reply}: {d}"]
        return m

    async def register(self, expires: int = 300) -> None:
        me = f"<sip:{self.a.user}@{self.a.server}>"
        m = await self._ask("REGISTER", f"sip:{self.a.server}", to=me, extra=[f"Expires: {expires}"], cid="r" + self.cid, tag="r" + self.tag)
        if m.code >= 300:
            raise SipError("kullanıcı adı ya da şifre yanlış" if m.code in (401, 407) else "sunucu girişe izin vermedi (hesap etkin mi?)" if m.code == 403 else f"hesaba girilemedi ({m.code})", m.code)
        self.logged = expires > 0

    async def dial(self, ring: float = 40, progress=None) -> None:
        """Açılana kadar bekler. Açılmazsa SipError."""
        await self.media.open()
        self.state = "calling"
        try:
            m = await self._ask("INVITE", self.uri, to=f"<{self.uri}>", body=self.media.sdp(self.ip), timeout=ring, progress=progress)
        except (SipError, asyncio.CancelledError) as e:
            await self._cancel()
            if isinstance(e, SipError) and e.code == 408:
                raise SipError("açılmadı", 487) from None
            raise
        if m.code >= 300:
            self.state = "ended"
            raise SipError(WHY.get(m.code, f"arama yapılamadı ({m.code})"), m.code)
        self._answered(m)
        self.media.remote(m.body)
        self.state = "talking"

    def _answered(self, m: Msg) -> None:
        self.to = m.get("to")
        c = re.search(r"<([^>]+)>", m.get("contact")) or re.match(r"(sips?:[^\s;]+)", m.get("contact"))
        self.contact = c[1] if c else self.uri
        self.route = [r.strip() for h in m.all("record-route") for r in re.split(r",(?=\s*<)", h)][::-1]
        self.ack = self._build("ACK", self.contact, m.cseq[0], self.to, "z9hG4bK" + secrets.token_hex(8), route=self.route)
        self._send(self.ack)

    async def _cancel(self) -> None:
        if not self.invite:
            return
        n, branch = self.invite
        q = self.wait.setdefault((n, "INVITE"), asyncio.Queue())
        self._send(self._build("CANCEL", self.uri, n, f"<{self.uri}>", branch))
        try:
            for _ in range(6):
                m = await asyncio.wait_for(q.get(), 2)
                if m is None:
                    break
                if 200 <= m.code < 300:                          # tam o anda açılmış
                    self._answered(m)
                    self.state = "talking"
                    await self.hangup()
                    break
                if m.code >= 300:
                    self._send(self._build("ACK", self.uri, n, m.get("to"), branch))
                    break
        except asyncio.TimeoutError:
            pass
        self.state = "ended"

    async def hangup(self) -> None:
        if self.state == "talking":
            self.state = "ended"
            try:
                await self._ask("BYE", self.contact, to=self.to, route=self.route, timeout=3)
            except SipError:
                pass

    # ---- gelen istekler ----
    def _request(self, m: Msg) -> None:
        mine = m.get("call-id") == self.cid
        if m.method == "ACK":
            return
        body = b""
        if m.method in ("INVITE", "UPDATE") and mine and self.state == "talking":
            if m.body:
                try:
                    self.media.remote(m.body)
                except SipError:
                    return self._reply(m, "488 Not Acceptable Here")
            body = self.media.sdp(self.ip) if m.body or m.method == "INVITE" else b""
        elif m.method == "INVITE":
            return self._reply(m, "486 Busy Here")               # GAMM yalnızca arar, aranmaz
        self._reply(m, "200 OK" if m.method in ("INVITE", "UPDATE", "BYE", "OPTIONS", "INFO", "NOTIFY", "MESSAGE") else "501 Not Implemented", body)
        if m.method == "BYE" and mine:
            self._ended("kapattı")

    def _reply(self, m: Msg, status: str, body: bytes = b"") -> None:
        to = m.get("to") + ("" if ";tag=" in m.get("to") else f";tag={self.tag}")
        h = [f"SIP/2.0 {status}", *(f"Via: {v}" for v in m.all("via")), *(f"Record-Route: {v}" for v in m.all("record-route")), f"From: {m.get('from')}", f"To: {to}", f"Call-ID: {m.get('call-id')}", f"CSeq: {m.get('cseq')}",
             f"Contact: {self._contact()}", *(["Content-Type: application/sdp"] if body else []), f"Content-Length: {len(body)}"]
        self._send(("\r\n".join(h) + "\r\n\r\n").encode() + body)

    def _ended(self, why: str) -> None:
        if self.state == "talking":
            self.state = "ended"
            self.on_end(why)

    async def close(self) -> None:
        await self.hangup()
        if self.logged:                                          # oturum sunucuda birikmesin
            try:
                await asyncio.wait_for(self.register(0), 3)
            except (SipError, asyncio.TimeoutError):
                pass
        self.media.close()
        for j in self.jobs:
            j.cancel()
        if self.w:
            self.w.close()
        if self.u:
            self.u.close()
