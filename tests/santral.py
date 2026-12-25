"""Testler için küçük SIP santrali (UDP): şifre sorar, açar, sesi yankılar ya da susar. Gerçek ağa çıkmaz."""
import asyncio
import re


class Pbx(asyncio.DatagramProtocol):
    def __init__(self, mode="yanki"):
        self.mode, self.seen, self.rtp, self.frames, self.bye = mode, [], None, [], 0

    def connection_made(self, t):
        self.t = t
        self.port = t.get_extra_info("sockname")[1]

    def send(self, m, status, extra="", body=""):
        keep = "".join(l + "\r\n" for l in m.split("\r\n\r\n")[0].split("\r\n")[1:] if re.match(r"(Via|From|Call-ID|CSeq):", l))
        to = re.search(r"^To: (.*)$", m, re.M)[1].strip()
        self.t.sendto(f"SIP/2.0 {status}\r\n{keep}To: {to}{'' if ';tag=' in to else ';tag=pbx'}\r\nContact: <sip:x@127.0.0.1:{self.port}>\r\n{extra}{'Content-Type: application/sdp' + chr(13) + chr(10) if body else ''}Content-Length: {len(body)}\r\n\r\n{body}".encode(), self.addr)

    def datagram_received(self, d, addr):
        self.addr, m = addr, d.decode("utf-8", "replace")
        if not m.strip():
            return
        meth = m.split(" ", 1)[0]
        self.seen.append(m)
        if meth in ("REGISTER", "INVITE") and "uthorization:" not in m:
            return self.send(m, "401 Unauthorized", 'WWW-Authenticate: Digest realm="t", nonce="n1", qop="auth", algorithm=MD5\r\n')
        if meth == "REGISTER":
            return self.send(m, "200 OK")
        if meth == "INVITE":
            if self.mode == "mesgul":
                return self.send(m, "486 Busy Here")
            self.send(m, "180 Ringing")
            if self.mode == "calar":
                self.inv = m
                return
            self.peer = ("127.0.0.1", int(re.search(r"m=audio (\d+)", m)[1]))
            self.send(m, "200 OK", body=f"v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=-\r\nc=IN IP4 127.0.0.1\r\nt=0 0\r\nm=audio {self.rtp_port} RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\n")
        if meth == "CANCEL":
            self.send(m, "200 OK")
            self.send(self.inv, "487 Request Terminated")
        if meth == "BYE":
            self.bye += 1
            self.send(m, "200 OK")


class Rtp(asyncio.DatagramProtocol):
    def __init__(self, pbx):
        self.pbx = pbx

    def connection_made(self, t):
        self.t = t
        self.pbx.rtp_port = t.get_extra_info("sockname")[1]

    def datagram_received(self, d, addr):
        self.pbx.frames.append(d)
        if self.pbx.mode == "yanki":
            self.t.sendto(d, addr)


async def start(mode="yanki"):
    loop = asyncio.get_running_loop()
    p = Pbx(mode)
    r, _ = await loop.create_datagram_endpoint(lambda: Rtp(p), local_addr=("127.0.0.1", 0))
    s, _ = await loop.create_datagram_endpoint(lambda: p, local_addr=("127.0.0.1", 0))
    p.close = lambda: (r.close(), s.close())
    return p
