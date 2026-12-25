"""Elle fare: arayüzün gördüğü el hareketleri bu bilgisayarın faresine ve birkaç gezinme tuşuna çevrilir.

Yalnızca sen açınca çalışır, GAMM kapanınca biter. Görüntü buraya gelmez; yalnızca 0..1 arası konum ve hareket adı gelir.
Yazı yazamaz; basabildiği tuşlar aşağıdaki listeden ibarettir. GAMM'ın onay penceresi açıkken arayüz tıklama göndermez.
"""
from __future__ import annotations

import asyncio
import re
import sys

from ..core.text import fold
from ..core.tools import Tool

KEYS = {"asagi": 0x28, "yukari": 0x26, "sag": 0x27, "sol": 0x25, "sayfa_asagi": 0x22, "sayfa_yukari": 0x21}
_FEED = re.compile(r"instagram|tiktok|shorts|reels|facebook")
_READ = re.compile(r"\.pdf|\bpdf|kindle|powerpoint|slayt|slide|\.pptx?|\.epub|kitap|manga|webtoon|foto|photo|galeri|resim|\.jpe?g|\.png|okuyucu|reader|acrobat|gazete|dergi")
STUCK = 1.5                                                      # tuş basılıyken arayüzden ses gelmezse bırakılır


def meaning(title: str, way: str) -> str:
    """Savurma, öndeki pencereye göre anlam kazanır: akışta sonraki video, okurken sonraki sayfa, başka yerde aşağı kaydırma."""
    t, on = fold(title), way in ("sag", "yukari")                # sağa ya da yukarı savurmak hep "ileri"dir
    if _FEED.search(t):
        return "asagi" if on else "yukari"
    if _READ.search(t) and way in ("sag", "sol"):
        return way
    return "sayfa_asagi" if on else "sayfa_yukari"


class Mouse:
    """Windows faresi. Koordinat 0..1, ana ekran."""
    def __init__(self):
        import ctypes
        self.u = ctypes.windll.user32

    def move(self, x: float, y: float) -> None:
        self.u.mouse_event(0x8001, int(x * 65535), int(y * 65535), 0, 0)

    def button(self, flag: int) -> None:
        self.u.mouse_event(flag, 0, 0, 0, 0)

    def wheel(self, n: int) -> None:
        self.u.mouse_event(0x0800, 0, 0, n & 0xFFFFFFFF, 0)

    def key(self, name: str) -> None:
        self.u.keybd_event(KEYS[name], 0, 1, 0)                  # 1: genişletilmiş tuş (ok ve sayfa tuşları)
        self.u.keybd_event(KEYS[name], 0, 3, 0)

    def title(self) -> str:
        import ctypes
        from ctypes import wintypes
        self.u.GetForegroundWindow.restype = wintypes.HWND
        b = ctypes.create_unicode_buffer(300)
        self.u.GetWindowTextW(wintypes.HWND(self.u.GetForegroundWindow()), b, 300)
        return b.value


class Hand:
    def __init__(self, mouse=None):
        self.mouse, self.on, self.pressed, self._timer = mouse, False, False, None

    def release(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self.pressed and self.mouse:
            self.pressed = False
            self.mouse.button(0x0004)

    def _alive(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = asyncio.get_running_loop().call_later(STUCK, self.release) if self.pressed else None

    def do(self, d: dict) -> None:
        if not self.on:
            raise ValueError("Elle fare kapalı.")
        m, what = self.mouse, d.get("what")
        num = lambda k: min(1.0, max(-1.0 if k == "n" else 0.0, float(d[k])))
        if what in ("move", "down", "tap", "right"):
            m.move(num("x"), num("y"))
        if what == "down" and not self.pressed:
            self.pressed = True
            m.button(0x0002)
        elif what == "up":
            self.release()
        elif what in ("tap", "right"):
            self.release()
            m.button(0x0002 if what == "tap" else 0x0008)
            m.button(0x0004 if what == "tap" else 0x0010)
        elif what == "scroll":
            m.wheel(int(-num("n") * 2400))
        elif what == "swipe":
            if d.get("dir") not in ("sag", "sol", "yukari", "asagi"):
                raise ValueError("bilinmeyen yön")
            m.key(meaning(m.title(), d["dir"]))
        elif what not in ("move", "down"):
            raise ValueError("bilinmeyen hareket")
        self._alive()


def register(app) -> None:
    hand = app.hand = Hand()

    async def desk(d):
        if not d.get("on"):
            hand.release()
            hand.on = False
            return {"on": False}
        if hand.mouse is None:
            if sys.platform != "win32":
                raise ValueError("Elle fare yalnızca Windows'ta çalışıyor; el takibi GAMM'ın içinde çalışmaya devam eder.")
            hand.mouse = Mouse()
        if not await app.perms.allow("pc.mouse", "user", "El hareketlerin fareyi sürecek"):
            raise ValueError("Elle fare izni kapalı. Gizlilik panelinden açabilirsin.")
        hand.on = True
        return {"on": True}

    async def do(d):
        hand.do(d)
        return True
    app.command("hand.desk", desk)
    app.command("hand.do", do)

    def switch(ac: bool, fare: bool = False) -> str:
        app.bus.publish("ui.command", {"name": "hands.set", "on": ac, "desk": fare}, src="el")
        return ("Elle fareyi açıyorum: işaret parmağın imleç, kısa çimdik tık." if fare else "El takibini açıyorum.") if ac else "Elle kontrolü kapattım."
    on, off, what = r"(?:aç|başlat)[.!?]*", r"(?:kapat|durdur|kapa)[.!?]*", r"(?:elle (?:kontrolü?|fareyi|fare)|el (?:kontrolünü|kontrolü|faresini)|elimle (?:kontrolü|fareyi)|kamerayla (?:mouse|fare)(?:yi|u|'u)?(?: kontrolü?n?ü?)?)"
    app.tools.add(Tool("elle_kontrol", "El hareketleriyle kontrolü açar ya da kapatır", switch, "pc.mouse", {"ac": ("boolean", "açılsın mı"), "fare": ("boolean", "bütün bilgisayarda fare olsun mu")}, ("ac",),
                       ((what + " " + on, lambda m: {"ac": True, "fare": True}), (r"el takibini " + on, lambda m: {"ac": True}), (rf"(?:{what}|el takibini) {off}", lambda m: {"ac": False})), model=False))
