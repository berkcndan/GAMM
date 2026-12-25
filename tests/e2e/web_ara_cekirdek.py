"""Uçtan uca deneme için çekirdek: ntfy.sh istekleri yerel taklide gider. Kullanım: web_ara_cekirdek.py <http portu>"""
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parents[2]))
from gamm.core import egress  # noqa: E402

sys.argv_meet = sys.argv.pop(2)
mock, real = f"http://127.0.0.1:{sys.argv.pop(1)}/", egress.Egress.open


@asynccontextmanager
async def open_(self, req, classes, *, timeout, ticket=None):
    if req.dest != "ntfy":
        async with real(self, req, classes, timeout=timeout, ticket=ticket) as r:
            yield r
        return
    self.gate.check(req.dest, classes, req.url, req.body, ticket)
    async with httpx.AsyncClient(trust_env=False) as c, c.stream(req.method, req.url.replace("https://ntfy.sh/", mock), content=req.body, headers=req.headers, timeout=timeout) as r:
        yield r
egress.Egress.open = open_
real_ws = egress.Egress.websocket


@asynccontextmanager
async def websocket(self, dest, url, classes):
    self.gate.check(dest, classes, url, b"")
    import websockets
    async with websockets.connect(url.replace("wss://0.peerjs.com", f"ws://127.0.0.1:{sys.argv_meet}"), proxy=None) as ws:
        yield ws.send, ws
egress.Egress.websocket = websocket
from gamm.__main__ import main  # noqa: E402

main()
