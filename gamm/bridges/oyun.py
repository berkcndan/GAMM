"""Oyun modu. Yalnızca ÖNDEKİ pencereye bakar; arkada açık olan hiçbir şey oyun sayılmaz.

Oyun demek için iki koşul birden: pencere ekranı tümüyle kaplıyor VE program ya bilinen bir oyun klasöründen ya da kullanıcının listesinden.
Tarayıcı, video, sunum gibi tam ekran programlar oyun değildir. Karar 8 saniye sabit kalmadan mod değişmez.
"""
from __future__ import annotations

import asyncio
import re
import sys
import time

from ..core.store import read_json, write_json
from ..core.text import fold

FOLDERS = re.compile(r"\\(?:steamapps\\common|epic games|riot games|xboxgames|gog galaxy\\games|gog games|ubisoft game launcher\\games|ea games|origin games|battle\.net|rockstar games|roblox\\versions|\.minecraft)\\", re.I)
NOT = {"steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "riotclientservices.exe", "riotclientux.exe", "battle.net.exe", "eadesktop.exe", "upc.exe", "galaxyclient.exe", "gamm.exe", "explorer.exe", "wallpaper32.exe", "wallpaper64.exe",
       "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vlc.exe", "powerpnt.exe", "obs64.exe", "discord.exe", "spotify.exe"}
ENTER, LEAVE = 8.0, 20.0


def is_game(path: str, full: bool, mine: set[str], never: set[str]) -> bool:
    exe = path.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    if not exe or exe in NOT or exe in never or not full:
        return False
    return exe in mine or bool(FOLDERS.search(path.replace("/", "\\")))


class Settle:
    """Alt-Tab ya da yükleme ekranı modu açıp kapatmasın."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.on, self.since = clock, False, None

    def push(self, seen: bool) -> bool:
        if seen == self.on:
            self.since = None
        elif self.since is None:
            self.since = self.clock()
        elif self.clock() - self.since >= (ENTER if seen else LEAVE):
            self.on, self.since = seen, None
        return self.on


def foreground() -> tuple[str, bool] | None:
    """(program yolu, ekranı tümüyle kaplıyor mu). Yalnızca Windows."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.GetForegroundWindow.restype = w.HWND
    u.MonitorFromWindow.restype, u.MonitorFromWindow.argtypes = w.HANDLE, [w.HWND, w.DWORD]
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    k.CloseHandle.argtypes = [w.HANDLE]

    class Info(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("mon", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]
    u.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
    u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    h = u.GetForegroundWindow()
    if not h:
        return None
    pid, r, i = w.DWORD(), w.RECT(), Info(ctypes.sizeof(Info))
    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if not u.GetWindowRect(h, ctypes.byref(r)) or not u.GetMonitorInfoW(u.MonitorFromWindow(h, 2), ctypes.byref(i)):
        return None
    full = r.left <= i.mon.left and r.top <= i.mon.top and r.right >= i.mon.right and r.bottom >= i.mon.bottom
    p = k.OpenProcess(0x1000, False, pid.value)                  # yalnızca adını okuma hakkı; oyunun belleğine dokunulmaz
    if not p:
        return "", full
    try:
        b, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        return (b.value if k.QueryFullProcessImageNameW(p, 0, b, ctypes.byref(n)) else ""), full
    finally:
        k.CloseHandle(p)


def register(app) -> None:
    path = app.cfg.data / "oyunlar.json"
    raw = read_json(path, {})
    raw = raw if isinstance(raw, dict) else {}
    mine, never, s = {fold(str(x)) for x in raw.get("mine", [])}, {fold(str(x)) for x in raw.get("never", [])}, Settle()
    seen: dict = {"last": ""}

    def step(fg) -> None:
        exe = fg[0].rsplit("\\", 1)[-1] if fg else ""
        if fg and fg[1] and exe and exe.lower() not in NOT:
            seen["last"] = exe
        on = s.push(bool(fg) and app.prefs.value["game"] and is_game(fg[0], fg[1], mine, never))
        if on != app.wake.game:
            app.wake.game = on
            if on:
                app.wake.sleep()
            app.wake.report()
    app.game_step = step

    async def loop():
        while True:
            try:
                step(await asyncio.to_thread(foreground))
            except OSError:
                pass
            await asyncio.sleep(2)

    async def boot():
        if sys.platform == "win32":
            app.spawn(loop())
    app.starts.append(boot)

    async def view(d):
        return {"on": app.wake.game, "last": seen["last"], "mine": sorted(mine), "never": sorted(never), "supported": sys.platform == "win32"}

    async def mark(d):
        exe = fold(str(d["exe"]))[:80]
        mine.discard(exe)
        never.discard(exe)
        if d["as"] in ("oyun", "degil"):
            (mine if d["as"] == "oyun" else never).add(exe)
        write_json(path, {"mine": sorted(mine), "never": sorted(never)})
    app.command("game.view", view)
    app.command("game.mark", mark)
