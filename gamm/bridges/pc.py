"""Bilgisayar kontrolü: metrikler, ses, uygulama, pencere, komut. Her eylem izin matrisinden geçer.

Uygulama adı asla kabuğa verilmez; yalnızca bilgisayarda kurulu olduğu bulunan uygulama açılır.
Komut çalıştırma her seferinde birebir komut gösterilerek onaylanır.
"""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ..core.config import KEYS
from ..core.text import fold
from ..core.tools import Tool, ToolError

WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
MEDIA = {"artir": 0xAF, "azalt": 0xAE, "kapat": 0xAD, "oynat": 0xB3, "sonraki": 0xB0, "onceki": 0xB1}


def _safe(fn, default=None):
    """Bir ölçüm okunamazsa (sürücü, izin, sanal makine) yalnızca o satır eksik kalır."""
    try:
        return fn()
    except Exception:
        return default


def metrics() -> dict:
    out = {}
    if d := _safe(lambda: shutil.disk_usage(Path.home().anchor or "/")):
        out |= {"disk": round(100 * d.used / max(1, d.total)), "disk_free_gb": round(d.free / 1e9)}
    try:
        import psutil
    except ImportError:
        return {**out, "note": "İşlemci ve bellek için:  pip install psutil"}
    if m := _safe(psutil.virtual_memory):
        out |= {"ram": round(m.percent), "ram_gb": round(m.total / 1e9)}
    if (c := _safe(lambda: psutil.cpu_percent(.3))) is not None:
        out["cpu"] = round(c)
    if b := _safe(getattr(psutil, "sensors_battery", lambda: None)):
        out["battery"], out["plugged"] = round(b.percent), bool(b.power_plugged)

    def heavy() -> list[str]:
        top = [(p.info["memory_info"].rss, p.info["name"] or "?") for p in psutil.process_iter(["name", "memory_info"]) if p.info["memory_info"]]
        return [f"{n} ({r / 1e6:.0f} MB)" for r, n in sorted(top, reverse=True)[:4]]
    out["top"] = _safe(heavy, [])
    return out


def _run(*cmd: str) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ToolError(f"çalıştırılamadı ({type(e).__name__})") from None
    if r.returncode:
        raise ToolError((r.stderr or "komut başarısız").strip()[:200])
    return r.stdout


def media(ne: str) -> None:
    if WIN:
        import ctypes
        for _ in range(5 if ne in ("artir", "azalt") else 1):
            ctypes.windll.user32.keybd_event(MEDIA[ne], 0, 0, 0)
            ctypes.windll.user32.keybd_event(MEDIA[ne], 0, 2, 0)
    elif MAC:
        vol = {"artir": "set volume output volume ((output volume of (get volume settings)) + 10)", "azalt": "set volume output volume ((output volume of (get volume settings)) - 10)",
               "kapat": "set volume output muted (not (output muted of (get volume settings)))"}
        if ne not in vol:
            raise ToolError("medya tuşu bu sistemde desteklenmiyor")
        _run("osascript", "-e", vol[ne])
    elif ne in ("artir", "azalt", "kapat") and shutil.which("pactl"):
        _run("pactl", *(("set-sink-mute", "@DEFAULT_SINK@", "toggle") if ne == "kapat" else ("set-sink-volume", "@DEFAULT_SINK@", "+10%" if ne == "artir" else "-10%")))
    elif shutil.which("playerctl") and ne not in ("artir", "azalt", "kapat"):
        _run("playerctl", {"oynat": "play-pause", "sonraki": "next", "onceki": "previous"}[ne])
    else:
        raise ToolError("bu sistemde ses denetimi bulunamadı")


def apps() -> dict[str, str]:
    """Kurulu uygulamalar: ad -> açılacak dosya."""
    out: dict[str, str] = {}
    if WIN:
        for base in (os.environ.get("PROGRAMDATA"), os.environ.get("APPDATA")):
            root = Path(base or ".") / "Microsoft/Windows/Start Menu/Programs"
            for p in root.rglob("*.lnk") if base and root.exists() else ():
                out.setdefault(p.stem, str(p))
        out |= {"Not Defteri": "notepad.exe", "Hesap Makinesi": "calc.exe", "Dosya Gezgini": "explorer.exe"}
    elif MAC:
        for root in (Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications"):
            out |= {p.stem: str(p) for p in root.glob("*.app")}
    else:
        for root in (Path("/usr/share/applications"), Path.home() / ".local/share/applications"):
            for p in root.glob("*.desktop"):
                if m := re.search(r"^Name=(.+)$", p.read_text(encoding="utf-8", errors="replace"), re.M):
                    out[m[1]] = p.stem
    return out


def find_app(name: str, known: dict[str, str]) -> tuple[str, str]:
    n = fold(name).strip()
    ranked = sorted((0 if fold(k) == n else 1 if fold(k).startswith(n) else 2, len(k), k) for k in known if len(n) > 1 and n in fold(k)
                    and not re.search(r"kaldir|uninstall|yardim|help", fold(k)))
    if not ranked:
        raise ToolError(f"“{name}” adlı kurulu bir uygulama bulamadım")
    return ranked[0][2], known[ranked[0][2]]


def launch(path: str) -> None:
    if WIN:
        os.startfile(path)                                       # yalnızca apps() listesinden gelen yol
    elif MAC:
        _run("open", path)
    else:
        subprocess.Popen(["gtk-launch", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def windows() -> list[tuple[int, str]]:
    if WIN:
        import ctypes
        from ctypes import wintypes
        u, out = ctypes.windll.user32, []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(h, _):
            n = u.GetWindowTextLengthW(h)
            if u.IsWindowVisible(h) and n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                out.append((h, b.value))
            return True
        u.EnumWindows(each, 0)
        return [w for w in out if w[1] != "Program Manager"]
    if shutil.which("wmctrl"):
        return [(int(l.split()[0], 16), l.split(None, 3)[3]) for l in _run("wmctrl", "-l").splitlines() if len(l.split(None, 3)) > 3]
    raise ToolError("pencere yönetimi bu sistemde desteklenmiyor")


def window(ad: str, islem: str) -> str:
    n = fold(ad)
    hit = next(((h, t) for h, t in windows() if n in fold(t)), None)
    if not hit:
        raise ToolError(f"“{ad}” penceresi açık değil")
    if WIN:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        h = wintypes.HWND(hit[0])
        if islem == "kapat":
            u.PostMessageW(h, 0x0010, 0, 0)                      # WM_CLOSE: uygulama kaydetmeyi sorabilir
        else:
            u.ShowWindow(h, {"kucult": 6, "buyut": 3}.get(islem, 9))
            if islem != "kucult":
                u.SetForegroundWindow(h)
    else:
        i = hex(hit[0])
        _run("wmctrl", "-i", *{"kapat": ("-c", i), "buyut": ("-r", i, "-b", "add,maximized_vert,maximized_horz"), "kucult": ("-r", i, "-b", "add,hidden")}.get(islem, ("-a", i)))
    return hit[1]


async def command(komut: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in KEYS.values() and not re.search(r"KEY|TOKEN|SECRET|PASSW", k, re.I)}
    p = await asyncio.create_subprocess_shell(komut, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=Path.home(), env=env,
                                              **({} if WIN else {"start_new_session": True}))
    try:
        out, _ = await asyncio.wait_for(p.communicate(), 60)
    except (asyncio.TimeoutError, asyncio.CancelledError) as e:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            try:
                os.killpg(p.pid, 9)
            except ProcessLookupError:
                pass
        await p.wait()
        if isinstance(e, asyncio.CancelledError):
            raise
        return "60 saniyede bitmedi, durdurdum."
    try:
        text = out.decode("utf-8")
    except UnicodeDecodeError:
        text = out.decode("cp857" if WIN else "latin-1", "replace")
    return f"Çıkış kodu {p.returncode}.\n```\n{text.strip()[-5000:] or '(çıktı yok)'}\n```"


def register(app) -> None:
    async def status() -> str:
        m = await asyncio.to_thread(metrics)
        rows = [f"İşlemci %{m['cpu']}" if "cpu" in m else m.get("note", ""), f"bellek %{m['ram']} ({m['ram_gb']} GB)" if "ram" in m else "", f"disk %{m['disk']} dolu, {m['disk_free_gb']} GB boş" if "disk" in m else "",
                f"pil %{m['battery']}{' (şarjda)' if m['plugged'] else ''}" if "battery" in m else "", f"en çok bellek: {', '.join(m['top'])}" if m.get("top") else ""]
        return ", ".join(r for r in rows if r) + "." if any(rows) else "Sistem bilgisi okunamadı."

    async def volume(ne: str) -> str:
        if ne not in MEDIA:
            raise ToolError("artir, azalt, kapat, oynat, sonraki ya da onceki olmalı")
        await asyncio.to_thread(media, ne)
        return "Tamam."

    async def open_app(ad: str) -> str:
        name, path = find_app(ad, await asyncio.to_thread(apps))
        try:
            await asyncio.to_thread(launch, path)
        except OSError:
            raise ToolError(f"{name} açılamadı; kaldırılmış olabilir") from None
        return f"{name} açılıyor."

    async def manage(ad: str, islem: str) -> str:
        t = await asyncio.to_thread(window, ad, fold(islem))
        return {"kapat": "Kapatma isteği gönderildi", "kucult": "Küçülttüm", "buyut": "Büyüttüm"}.get(fold(islem), "Öne getirdim") + f": {t[:80]}"

    async def listing() -> str:
        return "Açık pencereler:\n" + "\n".join(f"- {t[:100]}" for _, t in (await asyncio.to_thread(windows))[:25])

    ses = lambda v: lambda m: {"ne": v}
    ad = {"ad": ("string", "Uygulama ya da pencere adı")}
    app.tools.add(
        Tool("sistem_durumu", "İşlemci, bellek, disk ve pil durumunu söyler", status, "pc.read",
             says=((r"(?:sistem|bilgisayar|pc)(?:in|ın)? (?:durumu|nasıl)[.!?]*", lambda m: {}),), hint=r"islemci|bellek|\bram|disk|pil|sistem|bilgisayar|yavas"),
        Tool("ses_ve_medya", "Ses düzeyini değiştirir ya da medyayı oynatır/duraklatır", volume, "pc.volume", {"ne": ("string", "artir, azalt, kapat, oynat, sonraki, onceki")}, ("ne",),
             ((r"sesi (?:aç|artır|yükselt)[.!?]*", ses("artir")), (r"sesi (?:kıs|azalt|düşür)[.!?]*", ses("azalt")), (r"sesi kapat[.!?]*", ses("kapat")),
              (r"(?:müziği|şarkıyı) (?:durdur|duraklat|devam ettir|oynat)[.!?]*", ses("oynat")), (r"(?:sonraki|bir sonraki) şarkı[.!?]*", ses("sonraki")), (r"önceki şarkı[.!?]*", ses("onceki"))),
             hint=r"\bses|muzik|sarki"),
        Tool("uygulama_ac", "Kurulu bir uygulamayı açar", open_app, "pc.app", ad, ("ad",),
             ((r"(.+?)['’]\w+ (?:aç|başlat|çalıştır)[.!?]*", lambda m: {"ad": m[1]}), (r"(.+?) uygulamasını (?:aç|başlat)[.!?]*", lambda m: {"ad": m[1]})), hint=r"\bac\b|baslat|uygulama|program"),
        Tool("pencere", "Açık pencereyi öne getirir, küçültür, büyütür ya da kapatır", manage, "pc.app", {**ad, "islem": ("string", "one, kucult, buyut ya da kapat")}, ("ad", "islem"),
             ((r"(.+?)(?:['’]\w+)? penceresini (küçült|büyüt|kapat|öne getir)[.!?]*", lambda m: {"ad": m[1], "islem": m[2].split()[0]}),), hint=r"pencere"),
        Tool("pencereler", "Açık pencereleri listeler", listing, "pc.read", says=((r"açık pencereler[.!?]*|pencereleri listele[.!?]*", lambda m: {}),), hint=r"pencere", yields=frozenset({"screen"})),
        Tool("komut_calistir", "Kullanıcının bilgisayarında kabuk komutu çalıştırır; kullanıcı her seferinde onaylar", command, "pc.command", {"komut": ("string", "Tam komut")}, ("komut",),
             ((r"(?:komut|çalıştır)\s*:\s*(.+)", lambda m: {"komut": m[1]}),), hint=r"komut|terminal|calistir", yields=frozenset({"screen"}), detail=lambda a: f"Bilgisayarında şu komut çalışacak:\n{a['komut']}"))

    async def view(d):
        return await asyncio.to_thread(metrics) if await app.perms.allow("pc.read", "user", "Sistem metrikleri okunacak.") else {}
    app.command("pc.view", view)
