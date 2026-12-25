"""Spotify: açar, arar ve çalmayı başlatır. Hesaba bağlanmaz; bilgisayardaki Spotify uygulamasını kullanır.

Spotify bağlantıyla çalmayı başlatmaya izin vermiyor. Windows'ta arama açılır, erişilebilirlik arayüzünden ilk "Çal" düğmesine
basılır ve pencere başlığından (çalarken "Sanatçı - Şarkı" olur) gerçekten çaldığı doğrulanır. Doğrulanamazsa öyle söylenir.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import quote

from ..core.text import fold
from ..core.tools import Tool, ToolError

# Kullanıcının sözü betiğe hiç girmez; yalnızca seçilen düğmenin sayısal kimliği ortam değişkeniyle geçer.
_HEAD = r"""
$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$p=Get-Process Spotify -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
if(-not $p){ '{"title":"","buttons":[]}'; exit }
"""
_TITLE = _HEAD + "ConvertTo-Json -Compress @{title=$p.MainWindowTitle;buttons=@()}"
_TREE = r"""
$w=[Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle); $r=$w.Current.BoundingRectangle
$c=New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ControlTypeProperty,[Windows.Automation.ControlType]::Button)
$all=$w.FindAll([Windows.Automation.TreeScope]::Descendants,$c)
"""
_LIST = _HEAD + _TREE + r"""
$b=@(foreach($e in $all){ $q=$e.Current.BoundingRectangle; if($q.Width -gt 0 -and -not $q.IsEmpty){ @{id=($e.GetRuntimeId() -join '.');name=$e.Current.Name;x=[int]($q.X-$r.X);y=[int]($q.Y-$r.Y)} } })
ConvertTo-Json -Compress -Depth 4 @{title=$p.MainWindowTitle;w=[int]$r.Width;h=[int]$r.Height;buttons=$b}
"""
_PRESS = _HEAD + _TREE + r"""
foreach($e in $all){ if(($e.GetRuntimeId() -join '.') -eq $env:GAMM_DUGME){ $e.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); break } }
'{"title":"","buttons":[]}'
"""
_PLAY = re.compile(r"\b(?:play|cal|oynat)\b")
_FILL = re.compile(r"^(?:bana|bize|biraz|şöyle)\s+|\s*\b(?:bir ?(?:şey(?:ler)?|parça|şarkı)|bi ?şey(?:ler)?|falan|filan)\b", re.I)


def launch(uri: str) -> None:
    if sys.platform == "win32":
        os.startfile(uri)
    elif shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        raise OSError("açılamadı")


def ask(script: str, button: str = "") -> dict:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=20, env={**os.environ, "GAMM_DUGME": button}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except ValueError:
        return {}


def query(text: str) -> str:
    """"bana rahatlatıcı bir şeyler" -> "rahatlatıcı müzik"."""
    t = " ".join(text.split())[:120]
    q = " ".join(_FILL.sub(" ", t).split())
    return t if q == t else f"{q} müzik" if q and not re.search(r"müzik|şarkı", q, re.I) else q or "popüler şarkılar"


def playing(title: str) -> bool:
    return " - " in title


def choose(view: dict, q: str) -> str:
    """Arama sonucundaki ilk "Çal". Alttaki oynatıcı çubuğu ile soldaki kitaplık sayılmaz: onlar eski şarkıyı başlatır."""
    w, h, words = view.get("w", 0), view.get("h", 0), [x for x in fold(q).split() if len(x) > 2]
    ok = [b for b in view.get("buttons") or [] if _PLAY.search(fold(b["name"])) and b["y"] < h - 110 and b["x"] > w * .2]
    ok.sort(key=lambda b: (not any(x in fold(b["name"]) for x in words), b["y"] // 40, b["x"]))
    return ok[0]["id"] if ok else ""


def start(q: str, wait: float = 14.0) -> bool:
    """Aramayı açar, ilk sonucu çaldırır. True: yeni şarkının çaldığı pencere başlığından görüldü."""
    before = ask(_TITLE).get("title", "")
    launch(f"spotify:search:{quote(q)}")
    end = time.monotonic() + wait
    time.sleep(min(2.5, wait))                                   # sonuçlar yüklensin; hemen basmak eski aramayı çaldırır
    while time.monotonic() < end:
        if hit := choose(ask(_LIST), q):
            ask(_PRESS, hit)
            for _ in range(5):
                time.sleep(min(.8, wait / 5))
                now = ask(_TITLE).get("title", "")
                if playing(now) and now != before:
                    return True
            return False
        time.sleep(min(1.0, wait / 5))
    return False


def register(app) -> None:
    async def play(sarki: str = "") -> str:
        try:
            if not sarki.strip():
                await asyncio.to_thread(launch, "spotify:")
                return "Spotify'ı açtım."
            q = query(sarki)
            if sys.platform == "win32":
                if await asyncio.to_thread(start, q):
                    return f"Spotify'da “{q}” çalıyor."
            else:
                await asyncio.to_thread(launch, f"spotify:search:{quote(q)}")
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            raise ToolError("Spotify'ı açamadım; bilgisayarında Spotify uygulaması kurulu mu?") from None
        return f"Spotify'da “{q}” aramasını açtım ama çalmaya başladığını göremedim; ilk sonuca basman gerekebilir."
    sp, go = r"spotify(?:['’]?\w{0,3})?", r"(?:çal|aç|oynat|başlat)(?:ar mısın|sana)?[.!?]*"
    app.tools.add(Tool("spotify", "Spotify'ı açar ya da adı verilen şarkıyı, sanatçıyı, türü çalar", play, "pc.app", {"sarki": ("string", "Şarkı, sanatçı ya da tür; boşsa yalnızca açar")}, (),
                       ((sp + r" (?:aç|başlat)[.!?]*", lambda m: {}), (sp + r"\s+(.+?) " + go, lambda m: {"sarki": m[1]}), (r"(.+?) (?:şarkısını|parçasını|albümünü) " + go, lambda m: {"sarki": m[1]}),
                        (r"(?!müziği|şarkıyı|alarm|zil)(.{3,80}?) çal(?:ar mısın|sana)?[.!?]*", lambda m: {"sarki": m[1]})), hint=r"spotify|sarki|muzik|\bcal\b"))
