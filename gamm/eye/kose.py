"""Köşe kartları, kamera modu ve uygulamayı kapatma: söyleyince ekranı düzenleyen komutlar."""
from __future__ import annotations

import asyncio
import re

from ..core import consent
from ..core.prefs import CORNERS
from ..core.privacy import PrivacyBlocked
from ..core.text import fold
from ..core.tools import Tool, ToolError

KINDS = (("hava", r"\bhava"), ("doviz", r"dolar|euro|doviz|\bkur"), ("haber", r"haber|gundem|manset"), ("saat", r"\bsaat|\btarih"), ("sistem", r"sistem|islemci|\bram|performans"),
         ("hatirlatma", r"hatirlat|alarm|gorev|yapilacak"), ("not", r"\bnot(?:lar|um|un|u|$)"))
NAMES = {"hava": "Hava durumunu", "doviz": "Döviz kurunu", "haber": "Haberleri", "saat": "Saati", "sistem": "Sistem durumunu", "hatirlatma": "Hatırlatıcıları", "not": "Notlarını", "metin": "Onu"}
WHERE = {"sol-ust": "sol üst", "sag-ust": "sağ üst", "sol-alt": "sol alt", "sag-alt": "sağ alt"}
_POS = r"(?:(sol|sağ)\s+(üst|alt)(?:taki|e|a)?\s*)"


def register(app) -> None:
    def corners() -> dict:
        return dict(app.prefs.value["corners"])

    def save(c: dict) -> None:
        app.prefs.update({"corners": c})
        app.bus.publish("ui.command", {"name": "corner.set", "corners": app.prefs.value["corners"]}, src="kose")

    async def place(ne: str, kose: str = "") -> str:
        f, c = fold(ne), corners()
        kind = next((k for k, r in KINDS if re.search(r, f)), None)
        text = ""
        if not kind:
            if re.fullmatch(r"(?:bunu|sunu|onu|cevabi|son cevabi|son cevabini|bu cevabi)", f.strip()):
                text = app.assistant.last_reply
            elif m := re.match(r"\s*(?:şunu|bunu)?\s*(?:yaz|metin)?\s*[:,]\s*(.+)", ne, re.S):
                text = m[1]
            else:
                text = ne
            kind = "metin"
            if not text.strip():
                raise ToolError("köşeye koyacak bir şey bulamadım")
        at = "-".join(fold(kose).split()) if kose else ""
        if at not in CORNERS:
            at = next((k for k, v in c.items() if v["tur"] == kind != "metin"), None) or next((k for k in ("sag-ust", "sol-ust", "sag-alt", "sol-alt") if k not in c), "sag-ust")
        if kind != "metin":
            c = {k: v for k, v in c.items() if v["tur"] != kind}
        c[at] = {"tur": kind, "metin": text.strip()}
        if kind in ("hava", "doviz", "haber") and not app.live.allowed():
            app.spawn(turn_on())
        save(c)
        return f"{NAMES[kind]} {WHERE[at]} köşeye koydum."

    async def turn_on() -> None:
        try:
            await app.commands["live.set"]({"on": True})
        except (ValueError, PrivacyBlocked):
            pass
        save(corners())

    def clear(ne: str = "", kose: str = "") -> str:
        c, at = corners(), "-".join(fold(kose).split())
        if not c:
            return "Köşelerde bir şey yok."
        if at in CORNERS:
            c.pop(at, None)
        elif ne:
            kind = next((k for k, r in KINDS if re.search(r, fold(ne))), "metin")
            c = {k: v for k, v in c.items() if v["tur"] != kind}
        else:
            c = {}
        save(c)
        return "Kaldırdım."

    def mode(ac: bool) -> str:
        app.bus.publish("ui.command", {"name": "camera.mode", "on": ac}, src="kose")
        return "Kamera modu." if ac else "Normal ekrana döndüm."

    def later(op: str, text: str) -> str:
        if not app.egress.shell:
            raise ToolError("bunu yalnızca kurulu GAMM uygulamasında yapabilirim")

        async def go():
            await asyncio.sleep(1.6)                             # veda cümlesi duyulsun
            await app.egress.shell.call(op)
        app.spawn(go())
        return text
    pos = lambda a, b: f"{a} {b}" if a and b else ""
    app.tools.add(
        Tool("koseye_koy", "Ekranın köşesine bilgi kartı yerleştirir: hava, döviz, haber, saat, sistem, hatırlatma, not ya da serbest metin", place, None,
             {"ne": ("string", "Ne gösterilsin"), "kose": ("string", "sol ust, sag ust, sol alt ya da sag alt; boşsa uygun olan")}, ("ne",),
             ((r"(?:bir )?" + _POS + r"?köşeye (?:şunu |bunu )?(?:yaz|koy)\s*[:,]\s*(.+)", lambda m: {"ne": m[3], "kose": pos(m[1], m[2])}),
              (r"(.+?)\s+(?:ekranda |ekranın )?" + _POS + r"(?:köşeye |köşesine )?(?:koy|al|yerleştir|sabitle|taşı|getir|göster)[.!?]*", lambda m: {"ne": m[1], "kose": pos(m[2], m[3])}),
              (r"(.+?)\s+(?:bir )?(?:köşeye|kenara|köşelere)\s+(?:koy|al|yerleştir|sabitle|taşı|getir|göster)[.!?]*", lambda m: {"ne": m[1]})), hint=r"kose|kenara|ust|alt"),
        Tool("koseden_kaldir", "", clear, None, {"ne": ("string", ""), "kose": ("string", "")}, (),
             ((r"köşe(?:leri|yi|dekileri)? (?:temizle|boşalt|kaldır)[.!?]*", lambda m: {}), (_POS + r"köşeyi (?:temizle|boşalt|kaldır)[.!?]*", lambda m: {"kose": pos(m[1], m[2])}),
              (r"(.+?) köşeden (?:kaldır|al|sil)[.!?]*", lambda m: {"ne": m[1]})), model=False),
        Tool("kamera_modu", "Uygulamayı tam ekran kameraya çevirir ya da normale döndürür", mode, "camera.open", {"ac": ("boolean", "true aç")}, ("ac",),
             ((r"(?:tam ekran kamera|kamera mod(?:u|una geç|unu aç|u aç))[.!?]*", lambda m: {"ac": True}),), hint=r"kamera mod",
             detail=lambda a: "Kamera tam ekran açılacak. Görüntü bu bilgisayardan çıkmaz."),
        Tool("kamera_modu_cik", "", lambda: mode(False), None, says=((r"kamera mod(?:undan çık|unu kapat|u kapat|u kapalı)[.!?]*", lambda m: {}), (r"normal (?:moda|ekrana) dön[.!?]*", lambda m: {})), model=False),
        Tool("kendini_kapat", "", lambda: later("quit", "Kapanıyorum efendim. Görüşmek üzere."), None,
             says=((r"(?:gamm[, ]+)?(?:kend(?:ini|imi|in) kapat(?:ır mısın|abilirsin|sana)?|kapat kendini|kapan(?:abilirsin|sana)?|(?:uygulamayı|programı|gamm['’]?[ıi]?) (?:tamamen )?kapat)[.!?]*", lambda m: {}),), model=False),
        Tool("arkaya_gec", "", lambda: later("hide", "Arka plandayım, çağırman yeter."), None,
             says=((r"(?:arka plana (?:geç|al)|kendini (?:gizle|küçült)|küçül|gizlen|ekrandan çekil)[.!?]*", lambda m: {}),), model=False))

    async def set_(d):
        save(d["corners"])

    async def system(d):
        try:
            import psutil
        except ImportError:
            return []
        out = [["İşlemci", f"%{psutil.cpu_percent():.0f}"], ["Bellek", f"%{psutil.virtual_memory().percent:.0f}"]]
        b = getattr(psutil, "sensors_battery", lambda: None)()
        return out + ([["Pil", f"%{b.percent:.0f}{' şarjda' if b.power_plugged else ''}"]] if b else [])
    app.command("system.view", system)

    async def full(d):
        if app.egress.shell:
            await app.egress.shell.call("full", on=bool(d["on"]))

    async def groq_stt(d):
        if d["engine"] == "groq":
            if not app.cfg.key("groq"):
                raise ValueError("Önce Gizlilik panelinden Groq anahtarını gir.")
            try:
                await consent.ask(app, "groq", {"audio"}, "Sesin yazıya Groq'ta çevrilsin mi?", "Daha doğru ve hızlı anlar. Mikrofona söylediklerin Groq'a gider; uyandırma sözünü beklerken duyulanlar gitmez.", once=False)
            except PrivacyBlocked as e:
                raise ValueError(f"Değişmedi: {e.reason}") from None
        return app.prefs.update({"stt": d["engine"]})
    for n, fn in (("corner.set", set_), ("shell.full", full), ("stt.set", groq_stt)):
        app.command(n, fn)
