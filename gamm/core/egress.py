"""Ağa çıkan TEK modül. Her istek önce gizlilik kapısından geçer."""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from .pencere import AppWindow, BrowserWindow
from .privacy import DESTS, PrivacyBlocked, PrivacyGate, Ticket


@dataclass
class Request:
    dest: str
    url: str
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    method: str = "POST"


class Egress:
    def __init__(self, gate: PrivacyGate, transport: httpx.AsyncBaseTransport | None = None):
        self.gate = gate
        # Yerel istemci sistem vekilini (proxy) kullanmaz: yoksa "yerel" trafik dışarı sızabilir.
        self._local = httpx.AsyncClient(trust_env=False, follow_redirects=False, transport=transport)
        self._pw = None
        self.phone_ca = ""
        self.shell = None                       # masaüstü uygulamasında core.kabuk.Shell
        self._cloud = httpx.AsyncClient(follow_redirects=False, transport=transport)

    @asynccontextmanager
    async def open(self, req: Request, classes: set[str], *, timeout: float, ticket: Ticket | None = None):
        self.gate.check(req.dest, classes, req.url, req.body, ticket)
        client = self._cloud if DESTS[req.dest] else self._local
        async with client.stream(req.method, req.url, content=req.body, headers=req.headers,
                                 timeout=httpx.Timeout(timeout, connect=min(timeout, 4))) as r:
            yield r

    @asynccontextmanager
    async def websocket(self, dest: str, url: str, classes: set[str]):
        """Sürekli bağlantı (Discord). Her gönderim ayrıca kapıdan geçer; kilit açılırsa gönderim durur."""
        import websockets
        self.gate.check(dest, classes, url, b"")
        async with websockets.connect(url, max_size=1 << 24, open_timeout=10, user_agent_header=None) as ws:
            async def send(text: str) -> None:
                if not classes <= self.gate.granted(dest):
                    raise PrivacyBlocked(dest, classes, "izin geri alındı")
                await ws.send(text)
            yield send, ws

    async def phone(self, server: str, user: str, password: str, tls: bool, port: int, target: str, classes: set[str], on_frame, on_end):
        """SIP araması. Kapıdan izin almadan sunucuya bağlanılmaz; hesaba girilmiş bir Call döner."""
        from .sip import Account, Call
        self.gate.check("telefon", classes, f"https://{server}/", b"")
        ctx = None
        if tls:
            import ssl
            ctx = ssl.create_default_context()
            try:
                import certifi
                ctx.load_verify_locations(certifi.where())
            except (ImportError, OSError):
                pass
            if self.phone_ca:                                    # yalnızca testler
                ctx.load_verify_locations(self.phone_ca)
        c = Call(Account(server, user, password, tls, port), target, on_frame, on_end, ctx)
        try:
            await c.open()
            await c.register()
        except BaseException:
            await c.close()
            raise
        return c

    async def window(self, dest: str, url: str, classes: set[str], profile: Path, on_close, *, path: str = "", hidden: bool = False, prepare=None, quiet: bool = False):
        """Kullanıcının kendi hesabı için ayrı oturumlu pencere. Kapıdan izin almadan açılmaz."""
        self.gate.check(dest, classes, url, b"")
        profile.mkdir(parents=True, exist_ok=True)
        if self.shell:
            await self.shell.call("open", k=dest, url=url, quiet=quiet, timeout=40)
            return AppWindow(self.shell, dest, on_close)
        ctx = await self._launch(profile, path, hidden)
        try:
            if prepare:
                await prepare(ctx)
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except BaseException:
            await ctx.close()
            raise
        return BrowserWindow(ctx, page, on_close)

    async def _launch(self, profile: Path, path: str, hidden: bool):
        try:
            from playwright.async_api import Error, async_playwright
        except ImportError:
            raise ValueError("bu özellik GAMM uygulamasında çalışır (tarayıcı sürümü için: pip install playwright)") from None
        if self._pw is None:
            self._pw = await async_playwright().start()
        for how in [{"executable_path": path}] if path else [{"channel": c} for c in ("msedge", "chrome", "chromium")]:
            try:
                return await self._pw.chromium.launch_persistent_context(str(profile), headless=hidden, no_viewport=True, accept_downloads=False,
                                                                         chromium_sandbox=not hidden, **how)
            except Error as e:
                if not any(x in str(e) for x in ("not found", "is not installed", "Executable doesn't exist", "Looks like")):
                    raise
        raise ValueError("Edge ya da Chrome bulunamadı")

    async def aclose(self) -> None:
        if self._pw:
            await self._pw.stop()
        await self._local.aclose()
        await self._cloud.aclose()
