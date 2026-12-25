"""Kullanıcının kendi tarayıcısında site açar: "opera'dan youtube aç", "chrome'da hava durumu aç", "youtube aç".

Adres her zaman https ile başlar ve kabuğa verilmez. Tarayıcı yolu Windows'un kendi tarayıcı kaydından okunur.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import sys
import webbrowser
from urllib.parse import quote

from ..core.text import fold
from ..core.tools import Tool, ToolError

SITES = {"youtube": "www.youtube.com", "google": "www.google.com", "gmail": "mail.google.com", "twitch": "www.twitch.tv", "netflix": "www.netflix.com", "twitter": "x.com", "x": "x.com", "reddit": "www.reddit.com", "tiktok": "www.tiktok.com",
         "facebook": "www.facebook.com", "github": "github.com", "eksi sozluk": "eksisozluk.com", "eksi": "eksisozluk.com", "trendyol": "www.trendyol.com", "hepsiburada": "www.hepsiburada.com", "sahibinden": "www.sahibinden.com",
         "vikipedi": "tr.wikipedia.org", "wikipedia": "tr.wikipedia.org", "haritalar": "www.google.com/maps", "chatgpt": "chatgpt.com", "steam": "store.steampowered.com", "e-devlet": "www.turkiye.gov.tr", "kick": "kick.com",
         "instagram": "www.instagram.com", "whatsapp": "web.whatsapp.com", "spotify": "open.spotify.com", "discord": "discord.com/app"}
_BARE = set(SITES) - {"x", "instagram", "whatsapp", "spotify", "discord", "steam"}      # tarayıcı söylenmeden: bunlar uygulama da olabilir
_DOMAIN = re.compile(r"(?:https?://)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24})(/[^\s\"'<>\\^`{|}]*)?", re.I)


def address(what: str) -> str:
    t = " ".join(what.split())[:300].strip(" .!?")
    name = re.sub(r"['’]\w{1,3}$", "", re.sub(r"\s+(?:sitesi(?:ni)?|sayfası(?:nı)?)$", "", t))
    if m := _DOMAIN.fullmatch(name):
        return f"https://{m[1].lower()}{m[2] or ''}"
    return f"https://{SITES[fold(name)]}" if fold(name) in SITES else f"https://www.google.com/search?q={quote(t)}"


def browsers() -> dict[str, str]:
    """Kurulu tarayıcılar: ad -> çalıştırılacak dosya."""
    if sys.platform != "win32":
        return {n: p for n in ("opera", "google-chrome", "chromium", "firefox", "brave-browser", "microsoft-edge") if (p := shutil.which(n))}
    import winreg
    out: dict[str, str] = {}
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"Software\Clients\StartMenuInternet") as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    n = winreg.EnumKey(k, i)
                    try:
                        cmd = winreg.QueryValue(k, n + r"\shell\open\command")
                        title = winreg.QueryValue(k, n) or n
                    except OSError:
                        continue
                    if m := re.match(r'\s*"([^"]+\.exe)"|\s*(.+?\.exe)', cmd, re.I):
                        out.setdefault(title, m[1] or m[2])
        except OSError:
            continue
    return out


def show(url: str, browser: str) -> str:
    if not browser:
        if not webbrowser.open(url):
            raise ToolError("tarayıcıyı açamadım")
        return "Tarayıcında"
    n = fold(browser)
    hit = sorted((len(k), k, p) for k, p in browsers().items() if n in fold(k) or n in fold(p.replace("\\", "/").rsplit("/", 1)[-1]))
    if not hit:
        raise ToolError(f"{browser.capitalize()} tarayıcısını bu bilgisayarda bulamadım")
    try:
        subprocess.Popen([hit[0][2], url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise ToolError(f"{hit[0][1]} açılamadı") from None
    return f"{browser.capitalize()} tarayıcısında"


def register(app) -> None:
    async def site(site: str, tarayici: str = "") -> str:
        if re.fullmatch(r"(?:bir|bi|herhangi bir)? ?(?:site|sayfa|şey)", site.strip(), re.I):
            return "Hangi siteyi açayım? Örneğin: opera'dan youtube aç."
        url = address(site)
        where = await asyncio.to_thread(show, url, tarayici)
        return f"{where} {url.split('//')[1].split('/')[0]} açılıyor." if "/search?q=" not in url else f"{where} “{site.strip()}” aramasını açtım."

    def pick(m):
        b = m[1].lower()
        return {"site": m[2], "tarayici": "" if b.startswith(("tarayıcı", "internet")) else b}
    app.tools.add(Tool("site_ac", "Bir siteyi ya da aramayı kullanıcının tarayıcısında açar", site, "pc.app", {"site": ("string", "Site adı, adresi ya da aranacak söz"), "tarayici": ("string", "opera, chrome, edge, firefox, brave; boşsa varsayılan")}, ("site",),
                       ((r"(opera(?: gx)?|(?:google )?chrome|edge|firefox|brave|tarayıcı|internet)['’]?(?:[ıiuü]?[nm]?[dt][ae]n?|y?l[ae]) (.+?) (?:aç|ara|başlat)(?:ar mısın|sana)?[.!?]*", pick),
                        (r"(\S+\.\S+|.+? sitesini) aç(?:ar mısın|sana)?[.!?]*", lambda m: {"site": m[1]}),
                        (r"(.+?)(?:['’]\w{1,3})? aç(?:ar mısın|sana)?[.!?]*", lambda m: {"site": m[1]} if fold(m[1]) in _BARE else None)),
                       hint=r"opera|chrome|edge|firefox|brave|tarayici|\bsite|internette", detail=lambda a: f"{a.get('tarayici') or 'Tarayıcın'}: {address(a['site'])}"))
