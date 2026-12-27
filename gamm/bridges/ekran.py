"""Ekran komutları: "abone ol'a tıkla", "ikinci videoya tıkla", "barış manço videosunu aç", "aşağı kaydır", "geri dön".

Öndeki pencerenin (GAMM öndeyse hemen arkasındakinin) düğmeleri Windows erişilebilirlik arayüzünden okunur; ekran görüntüsü alınmaz, hiçbir yere gitmez.
Yalnızca senin cümlenle çalışır, model kullanamaz. Satın alma, silme, gönderme gibi düğmeler her seferinde onay ister.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import time
from urllib.parse import quote

from ..core.text import fold
from ..core.tools import Tool, ToolError
from . import tarayici

RISK = re.compile(r"\b(?:satin al\w*|ode(?:me\w*|yi\w*)?|siparis\w*|sepet\w*|onayla\w*|onay|sil|silin\w*|kaldir\w*|gonder\w*|paylas\w*|yayinla\w*|buy|pay\w*|purchase|order|checkout|confirm|delete|remove|send|post|publish|submit|share|"
                  r"transfer\w*|havale\w*|abonelig\w*|hesabi\w*|account|cikis\w*|log ?out|sign ?out|kabul\w*|accept|allow|izin\w*|kur|install|yukle|evet|yes|tamam|ok|bagis\w*|donate|join|uninstall|bicimlendir|format|sifirla\w*|reset)\b")
KEYS = {"asagi": (0x22,), "yukari": (0x21,), "geri": (0x12, 0x25), "ileri": (0x12, 0x27), "yenile": (0x74,), "sekme_kapat": (0x11, 0x57), "tam_ekran": (0x7A,), "basa": (0x11, 0x24), "sona": (0x11, 0x23)}
_ORD = {"ilk": 0, "birinci": 0, "bir": 0, "ikinci": 1, "ucuncu": 2, "dorduncu": 3, "besinci": 4, "sonuncu": -1, "son": -1}
_KIND = r"(?:butonu|dugmesi|tusu|linki|baglantisi|sekmesi|yazisi|videosu|sitesi|sayfasi|menusu|secenegi|ikonu|simgesi|kutusu|sonucu)"

# Betikler sabittir; pencere ve öğe yalnızca sayısal kimlikle, ortam değişkeninden geçer.
_HEAD = r"""
$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$A=[Windows.Automation.AutomationElement]; $w=$A::FromHandle([IntPtr][int64]$env:GAMM_PENCERE)
$req=New-Object Windows.Automation.CacheRequest; foreach($p in $A::NameProperty,$A::ControlTypeProperty,$A::BoundingRectangleProperty,$A::RuntimeIdProperty,$A::IsOffscreenProperty,[Windows.Automation.ValuePattern]::ValueProperty){ $req.Add($p) }
$c=New-Object Windows.Automation.AndCondition((New-Object Windows.Automation.PropertyCondition($A::IsControlElementProperty,$true)),(New-Object Windows.Automation.PropertyCondition($A::IsEnabledProperty,$true)))
$s=$req.Activate(); try { $all=$w.FindAll([Windows.Automation.TreeScope]::Descendants,$c) } finally { $s.Dispose() }
"""
LIST = _HEAD + r"""
$ok='Button','Hyperlink','ListItem','MenuItem','TabItem','CheckBox','RadioButton','TreeItem','SplitButton','Edit','ComboBox','Image','Text','DataItem'
$n=0; $o=@(foreach($e in $all){ $i=$e.Cached; $k=$i.ControlType.ProgrammaticName -replace '^ControlType\.',''; if($ok -notcontains $k -or -not $i.Name -or $i.IsOffscreen){ continue }; $r=$i.BoundingRectangle; if($r.IsEmpty -or $r.Width -lt 3){ continue }
 $u=''; if($k -eq 'Hyperlink'){ $v=$e.GetCachedPropertyValue([Windows.Automation.ValuePattern]::ValueProperty,$true); if($v -is [string]){ $u=$v } }
 @{id=($i.RuntimeId -join '.');name=$i.Name.Substring(0,[Math]::Min(200,$i.Name.Length));kind=$k;url=$u;x=[int]($r.X+$r.Width/2);y=[int]($r.Y+$r.Height/2)}; if(++$n -ge 1500){ break } })
ConvertTo-Json -Compress -Depth 4 @{items=$o}
"""
PRESS = _HEAD + r"""
$done='yok'; foreach($e in $all){ if(($e.Cached.RuntimeId -join '.') -ne $env:GAMM_DUGME){ continue }; $p=$null; $done='nokta'
 if($e.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern,[ref]$p)){ $p.Invoke(); $done='tamam' } elseif($e.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern,[ref]$p)){ $p.Select(); $done='tamam' } elseif($e.TryGetCurrentPattern([Windows.Automation.TogglePattern]::Pattern,[ref]$p)){ $p.Toggle(); $done='tamam' }; break }
ConvertTo-Json -Compress @{done=$done}
"""


def variants(text: str) -> list[str]:
    """"ayarlara" -> ["ayarlara", "ayarlar", "ayarla"]: yönelme eki kesme işaretsiz de söylenir."""
    t = re.sub(rf"\s+{_KIND}\w*$", "", re.sub(r"\s+", " ", fold(text)).strip(" .!?'’\""))
    out = [t]
    for cut in (1, 2):
        if len(t) - cut > 2 and re.search(r"[ae]$" if cut == 1 else r"[yn][ae]$", t):
            out.append(t[:-cut])
    return out


def choose(items: list[dict], text: str) -> dict | None:
    """Söylenen öğe: sıra ("ikinci video") ya da ad. Bulunamazsa None; uzak benzerliğe tıklanmaz."""
    f = fold(text).strip(" .!?")
    if m := re.match(r"(\w+)\s+(video|sonuc|link|baglanti|haber|site)", f):
        if (n := _ORD.get(m[1])) is not None:
            got, seen = [], set()
            for i in items:
                u = i.get("url", "").split("&")[0]
                good = re.search(r"/watch\?|/shorts/|/video/", u) if m[2] == "video" else u.startswith("http") and len(i["name"]) > 14 and not re.search(r"^https?://[^/]*google\.[a-z.]+/", u)
                if good and u not in seen:
                    seen.add(u)
                    got.append(i)
            return got[n] if got and -len(got) <= n < len(got) else None
    weight = {"Button": 0, "Hyperlink": 0, "MenuItem": 0, "TabItem": 0, "SplitButton": 0, "CheckBox": 1, "RadioButton": 1, "ListItem": 1, "TreeItem": 1, "DataItem": 2, "Edit": 2, "ComboBox": 2, "Image": 3, "Text": 4}
    best = None
    for v, t in enumerate(variants(text)):
        words = t.split()
        for i in items:
            n = " ".join(fold(i["name"]).split())
            r = 0 if n == t else 1 if re.match(re.escape(t) + r"\b", n) else 2 if re.search(r"\b" + re.escape(t) + r"\b", n) else 3 if len(words) > 1 and all(re.search(r"\b" + re.escape(w), n) for w in words) else None
            if r is not None and words:
                s = (r, v, weight.get(i["kind"], 5), len(n), i["y"], i["x"])
                if best is None or s < best[0]:
                    best = (s, i)
    return best[1] if best else None


class Screen:
    """Windows'a dokunan tek yer; testte sahtesi takılır."""
    def _run(self, script: str, hwnd: int, button: str = "") -> dict:
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=25, env={**os.environ, "GAMM_PENCERE": str(hwnd), "GAMM_DUGME": button}, creationflags=0x08000000)
            return json.loads(r.stdout.decode("utf-8", "replace") or "{}")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return {}

    def target(self) -> tuple[int, str]:
        """Öndeki pencere; GAMM öndeyse onun hemen arkasındaki."""
        import ctypes
        from ctypes import wintypes as w
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.GetForegroundWindow.restype = u.GetWindow.restype = k.OpenProcess.restype = w.HWND
        u.GetWindow.argtypes = (w.HWND, w.UINT)
        k.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
        k.CloseHandle.argtypes = (w.HANDLE,)
        h = u.GetForegroundWindow()
        for _ in range(200):
            if not h:
                break
            pid, n = w.DWORD(), w.DWORD(600)
            u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(pid))
            b, t, r = ctypes.create_unicode_buffer(600), ctypes.create_unicode_buffer(300), w.RECT()
            p = k.OpenProcess(0x1000, False, pid)
            if p:
                k.QueryFullProcessImageNameW(p, 0, b, ctypes.byref(n))
                k.CloseHandle(p)
            u.GetWindowTextW(w.HWND(h), t, 300)
            u.GetWindowRect(w.HWND(h), ctypes.byref(r))
            if t.value and t.value != "Program Manager" and u.IsWindowVisible(w.HWND(h)) and not u.IsIconic(w.HWND(h)) and r.right - r.left > 200 and not b.value.lower().endswith(("\\gamm.exe", "\\textinputhost.exe")):
                return int(h), t.value
            h = u.GetWindow(h, 2)
        raise ToolError("üzerinde çalışacak açık bir pencere bulamadım")

    def items(self, hwnd: int) -> list[dict]:
        r = self._run(LIST, hwnd).get("items") or []
        return r if isinstance(r, list) else [r]

    def front(self, hwnd: int) -> None:
        import ctypes
        from ctypes import wintypes as w
        ctypes.windll.user32.SetForegroundWindow(w.HWND(hwnd))
        time.sleep(.15)

    def press(self, hwnd: int, item: dict) -> bool:
        done = self._run(PRESS, hwnd, item["id"]).get("done")
        if done == "nokta":
            self.front(hwnd)
            self.click(item["x"], item["y"])
        return done in ("nokta", "tamam")

    def click(self, x: int | None = None, y: int | None = None, times: int = 1) -> None:
        import ctypes
        u = ctypes.windll.user32
        if x is not None:
            u.SetCursorPos(x, y)
        for _ in range(times):
            u.mouse_event(2, 0, 0, 0, 0)
            u.mouse_event(4, 0, 0, 0, 0)

    def touch(self, x: int, y: int, times: int = 1, right: bool = False) -> None:
        """Gerçek ekran noktasına dokunur; Windows ölçeği (%125, %150) ne olursa olsun kaymaz."""
        import ctypes
        u = ctypes.windll.user32
        u.SetThreadDpiAwarenessContext.restype, u.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, (ctypes.c_void_p,)
        old = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        try:
            u.SetCursorPos(int(x), int(y))
            time.sleep(.05)
            for _ in range(times):
                u.mouse_event(8 if right else 2, 0, 0, 0, 0)
                u.mouse_event(16 if right else 4, 0, 0, 0, 0)
        finally:
            u.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))

    def write(self, text: str) -> None:
        """Odaktaki kutuya harf harf yazar (SendInput, Unicode); pano kullanılmaz."""
        import ctypes
        from ctypes import wintypes as w

        class Key(ctypes.Structure):
            _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class Union(ctypes.Union):
            _fields_ = [("k", Key), ("pad", ctypes.c_byte * 32)]

        class Input(ctypes.Structure):
            _fields_ = [("type", w.DWORD), ("u", Union)]
        raw = text.encode("utf-16-le")
        for i in range(0, len(raw), 2):
            c = int.from_bytes(raw[i:i + 2], "little")
            for up in (0, 2):
                n = Input(1, Union(k=Key(0, c, 4 | up, 0, 0)))
                ctypes.windll.user32.SendInput(1, ctypes.byref(n), ctypes.sizeof(n))
            time.sleep(.008)

    def keys(self, hwnd: int, name: str) -> None:
        import ctypes
        u = ctypes.windll.user32
        self.front(hwnd)
        ks = KEYS[name]
        ext = lambda k: 1 if 0x21 <= k <= 0x28 else 0
        for k in ks:
            u.keybd_event(k, 0, ext(k), 0)
        for k in reversed(ks):
            u.keybd_event(k, 0, 2 | ext(k), 0)


def first_video(s: Screen, wait: float = 14.0) -> str:
    """YouTube araması açılınca ilk videoyu başlatır; başlığını döndürür, bulamazsa boş."""
    end = time.monotonic() + wait
    time.sleep(min(2.5, wait))
    while time.monotonic() < end:
        h, title = s.target()
        if "youtube" in fold(title) and (i := choose(s.items(h), "ilk video")) and s.press(h, i):
            return re.sub(r"\s+", " ", i["name"])[:90]
        time.sleep(min(1.2, wait / 5))
    return ""


def register(app) -> None:
    app.screen = Screen() if sys.platform == "win32" else None

    def eyes() -> Screen:
        if app.screen is None:
            raise ToolError("ekran komutları yalnızca Windows'ta çalışıyor")
        return app.screen

    async def click(ne: str = "", kez: int = 1, sade: bool = False) -> str:
        s = eyes()
        if not ne.strip():
            await asyncio.to_thread(s.click, None, None, 2 if kez == 2 else 1)
            return "Tıkladım."
        h, title = await asyncio.to_thread(s.target)
        i = choose(await asyncio.to_thread(s.items, h), ne)
        if not i:
            if app.stream and app.stream.on and not sade:        # yayın açık: gözle bul
                return await app.stream.touch(ne, 2 if kez == 2 else 1)
            raise ToolError(f"“{title[:50]}” penceresinde “{ne.strip()}” diye bir şey göremedim")
        name = re.sub(r"\s+", " ", i["name"])[:90]
        if RISK.search(fold(name)) and not await app.perms.allow("pc.click.risk", "user", f"{title[:80]} penceresinde şu düğmeye basılacak:\n{name}"):
            return "Basmadım."
        if not await asyncio.to_thread(s.press, h, i):
            raise ToolError(f"“{name}” düğmesine basamadım; sayfa değişmiş olabilir")
        return f"“{name}” tıklandı."

    app.look_first = lambda ne: click(ne, sade=True)

    async def move(ne: str) -> str:
        s = eyes()
        if ne not in KEYS:
            raise ToolError("bilinmeyen hareket")
        h, _ = await asyncio.to_thread(s.target)
        await asyncio.to_thread(s.keys, h, ne)
        return "Tamam."

    async def video(ne: str, tarayici_adi: str = "") -> str:
        q = " ".join(ne.split())[:120]
        await asyncio.to_thread(tarayici.show, f"https://www.youtube.com/results?search_query={quote(q)}", tarayici_adi)
        if app.screen and (t := await asyncio.to_thread(first_video, app.screen)):
            return f"Açtım: {t}"
        return f"YouTube'da “{q}” aramasını açtım ama videoya kendim basamadım; “ilk videoya tıkla” diyebilir ya da kendin seçebilirsin."

    async def quest(gorev: str, oyun: str = "") -> str:
        r = await video(f"{oyun} {gorev} görevi nasıl yapılır rehber".strip())
        return f"Oyunu senin yerine oynamam: çevrimiçi oyunlar bunu hile sayıp hesabını kapatabiliyor. Rehberini buldum. {r}"
    low = lambda s: s.lower().strip()
    br = r"(?:(opera(?: gx)?|(?:google )?chrome|edge|firefox|brave)['’]?(?:[ıiuü]?[nm]?[dt][ae]n?) )?(?:youtube['’]?(?:dan|da|tan|ta|den|de)? )?"
    end = r"(?:ar mısın|sana|ır mısın)?[.!?]*"
    app.tools.add(
        Tool("tikla", "", click, "pc.click", {"ne": ("string", ""), "kez": ("integer", "")}, (),
             ((rf"(?:buraya |şuraya )?tıkla{end}", lambda m: {}), (rf"(?:buraya |şuraya )?çift tıkla{end}", lambda m: {"kez": 2}), (r"(?:şuna |buna )?tıkla\s*[:,]\s*(.+)", lambda m: {"ne": m[1]}),
              (r"(?!.*(?:yaz|köşe))(.{2,80}?)(?:['’](?:y|n)?[ae])? tıkla" + end, lambda m: {"ne": m[1]}), (r"(.{2,80}? (?:düğmesine|butonuna|tuşuna|linkine|bağlantısına|sekmesine)) (?:bas|gir)" + end, lambda m: {"ne": m[1]})), model=False),
        Tool("ekran_hareket", "", move, "pc.click", {"ne": ("string", "")}, ("ne",),
             ((rf"(?:sayfayı |ekranı )?(?:biraz )?aşağı(?:ya)? (?:kaydır|in|indir){end}", lambda m: {"ne": "asagi"}), (rf"(?:sayfayı |ekranı )?(?:biraz )?yukarı(?:ya)? (?:kaydır|çık|çıkar){end}", lambda m: {"ne": "yukari"}), (rf"(?:sayfada |tarayıcıda |önceki sayfaya )(?:geri )?(?:dön|git|gel){end}|geri dön{end}", lambda m: {"ne": "geri"}),
              (rf"(?:sayfayı|siteyi) yenile{end}", lambda m: {"ne": "yenile"}), (rf"(?:bu )?sekmeyi kapat{end}", lambda m: {"ne": "sekme_kapat"}), (rf"tam ekran(?: yap| ol)?{end}", lambda m: {"ne": "tam_ekran"}), (rf"(?:sayfanın )(başına|sonuna) (?:git|in|çık){end}", lambda m: {"ne": "basa" if m[1].lower() == "başına" else "sona"})), model=False),
        Tool("gorev_rehberi", "", quest, "pc.app", {"gorev": ("string", ""), "oyun": ("string", "")}, ("gorev",),
             ((r"(?:oyunda |(.+?)(?:['’][dt][ae]| oyununda) )?(.+?) görevini (?:yap|geç|bitir|tamamla|nasıl yaparım|nasıl geçerim)" + end, lambda m: {"gorev": m[2], "oyun": m[1] or ""}),), model=False),
        Tool("video_ac", "", video, "pc.app", {"ne": ("string", ""), "tarayici_adi": ("string", "")}, ("ne",),
             ((br + r"(.{2,100}?) (?:videosunu|videolarını|klibini|fragmanını) (?:aç|oynat|izlet|başlat|göster)" + end, lambda m: {"ne": m[2] + (" klip" if "klibini" in low(m[0]) else " fragman" if "fragman" in low(m[0]) else ""), "tarayici_adi": low(m[1] or "")}),
              (r"youtube['’]?(?:dan|da|tan|ta|den|de) (.{2,100}?) (?:aç|oynat|çal|izlet)" + end, lambda m: {"ne": m[1]})), model=False))
