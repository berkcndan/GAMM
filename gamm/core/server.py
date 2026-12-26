"""Yerel sunucu: tek sayfa + tek WebSocket. Yalnızca 127.0.0.1 dinler."""
from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .app import App

log = logging.getLogger("gamm.server")
# Bazı Windows kurulumlarında kayıt defteri .js için yanlış tür verir ve sayfa hiç açılmaz; türleri biz söyleriz.
for _ext, _type in {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".svg": "image/svg+xml", ".json": "application/json"}.items():
    mimetypes.add_type(_type, _ext)
UI = Path(__file__).resolve().parents[1] / "ui"
CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "media-src 'self' blob:; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": CSP, "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"}


def _local_host(value: str | None) -> bool:
    """DNS rebinding ve başka sitelerden gelen istekleri dışarıda bırakır."""
    return (urlsplit("//" + (value or "")).hostname or "") in ("127.0.0.1", "localhost")


def create(gamm: App) -> FastAPI:
    @asynccontextmanager
    async def life(_):
        await gamm.start()
        yield
        await gamm.stop()

    api = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def guard(request, call_next):
        if not _local_host(request.headers.get("host")):
            return PlainTextResponse("yalnızca yerel erişim", 403)
        r = await call_next(request)
        r.headers.update(HEADERS)
        return r

    @api.get("/health")
    async def health():
        return {"ok": True, "items": gamm.health()}

    @api.websocket("/ws")
    async def ws(sock: WebSocket):
        origin, host = sock.headers.get("origin"), sock.headers.get("host")
        if not _local_host(host) or not origin or urlsplit(origin).netloc != host:
            await sock.close(1008)
            return
        await sock.accept()
        sub, voice, jobs = gamm.bus.open("*", name="ui"), gamm.voice(), set()
        lock = asyncio.Lock()

        async def send(obj: dict) -> None:
            async with lock:
                await sock.send_text(json.dumps(obj, ensure_ascii=False, default=sorted))

        async def pump() -> None:
            while (ev := await sub.get()) is not None:
                try:
                    await send(ev.wire())
                except TypeError:                      # tek bozuk olay arayüzü sağır etmesin
                    log.exception("olay gönderilemedi: %s", ev.type)
            await sock.close(1013)                     # yetişemedi: arayüz yeniden bağlanıp eşitlenir

        async def run(msg: dict) -> None:
            mid, fn = msg.get("id"), gamm.commands.get(msg.get("type", ""))
            try:
                if fn is None:
                    raise ValueError("bilinmeyen komut")
                await send({"type": "reply", "corr": mid, "ok": True, "data": await fn(msg.get("data") or {})})
            except (WebSocketDisconnect, RuntimeError):
                pass
            except Exception as e:
                log.warning("komut %s: %r", msg.get("type"), e)
                await send({"type": "reply", "corr": mid, "ok": False, "error": str(e) if isinstance(e, ValueError) else type(e).__name__})

        def on_voice(d: dict) -> None:
            op = d.get("op")
            if op == "start":
                voice.start(str(d.get("utt")), bool(d.get("during_tts")))
            elif op in ("pause", "resume", "end", "cancel"):
                getattr(voice, op)()

        await send({"type": "hello", "data": gamm.hello()})
        gamm.bus.publish("ui.ready", {})
        out = asyncio.create_task(pump())
        try:
            while True:
                m = await sock.receive()
                if m["type"] == "websocket.disconnect":
                    break
                if m.get("bytes") is not None:
                    voice.feed(m["bytes"])
                    continue
                try:
                    msg = json.loads(m["text"])
                    assert isinstance(msg, dict)
                except (ValueError, AssertionError):
                    continue
                if msg.get("type") == "voice":          # sıralı işlenmeli: ses kareleriyle yarışmasın
                    on_voice(msg.get("data") or {})
                    continue
                t = asyncio.create_task(run(msg))       # onay bekleyen komut bağlantıyı kilitlemesin
                jobs.add(t)
                t.add_done_callback(jobs.discard)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            voice.cancel()
            sub.close()
            out.cancel()

    models = gamm.cfg.data / "models"                   # el takibi ve OCR dosyaları: yalnızca bu bilgisayardan
    models.mkdir(parents=True, exist_ok=True)
    api.mount("/varlik", StaticFiles(directory=models))
    api.mount("/", StaticFiles(directory=UI, html=True))
    return api
