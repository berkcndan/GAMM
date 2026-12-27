"""Ders modunun sözlü komutları: "ders modunu aç", "fotosentez çalışalım", "40 dakika çalışalım", "mola", "ekrandaki soruyu çöz"."""
from __future__ import annotations

from datetime import date

from ..core.text import fold
from ..core.tools import Tool, ToolError
from .mufredat import PLAN, find, guess


def register(app) -> None:
    s = app.study

    def opened(**arg) -> None:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "ders", "arg": arg or None}, src="ders")

    def study(konu: str = "", dakika: int = 0) -> str:
        key = guess(konu) if konu else None
        c = next((x for x in PLAN["dersler"] if konu and fold(konu).split()[0][:5] == fold(x["ad"])[:5]), None)
        opened(**({"key": key} if key else {"ders": c["id"]} if c else {}))
        name = find(key)[2] if key else c["ad"] if c else ""
        s.start(dakika or None, name)
        return f"Ders modunu açtım efendim. {s.timer['dk']} dakika çalışıyoruz{', konumuz ' + name if name else ''}. Bu sırada sizi bölmem."

    def test(konu: str = "") -> str:
        key = guess(konu) if konu else None
        if konu and not key:
            raise ToolError(f"10. sınıf konularında “{konu}” bulamadım")
        opened(**({"key": key, "test": True} if key else {"tekrar": True}))
        return f"{find(key)[2]} testini hazırlıyorum." if key else "Tekrar sorularını açtım."

    def stop() -> str:
        m = s.stop()
        return f"Ders modunu kapattım. Bugün {s.days.get(str(date.today()), 0)} dakika çalıştınız, elinize sağlık.{s.news()}" if m or s.days.get(str(date.today())) else "Ders modunu kapattım."

    def rest() -> str:
        if not s.focus:
            raise ToolError("şu an ders modu açık değil")
        s.pause()
        return f"{s.timer['dk']} dakika mola efendim.{s.news()}"

    def how() -> str:
        d = s.days.get(str(date.today()), 0)
        w = sum(x["dk"] for x in s.view()["week"])
        return f"Bugün {d} dakika, son yedi günde {w} dakika çalıştınız." + (f" Tekrar bekleyen {len(s.due())} soru var." if s.due() else "")

    def snap() -> str:
        opened(ss=True)
        return "Ekranı alıyorum, soruyu çerçeveleyin."
    end = r"[.!?]*"
    app.tools.add(
        Tool("ders_calis", "10. sınıf ders çalışma modunu açar, süre tutar", study, None, {"konu": ("string", "Ders ya da konu"), "dakika": ("integer", "Süre")}, (),
             ((rf"ders(?: çalışma)? mod(?:u|unu)(?:nu)?(?: aç| başlat)?{end}|ders çalış(?:alım|acağım|mak istiyorum|ıyorum){end}", lambda m: {}),
              (rf"(\d{{1,3}}) dakika (?:ders )?çalış(?:alım|acağım){end}", lambda m: {"dakika": int(m[1])}),
              (rf"(?:bana )?(.{{3,60}}?) (?:dersi |konusunu |konusu )?çalış(?:alım|acağım|mak istiyorum){end}", lambda m: {"konu": m[1]} if guess(m[1]) or any(fold(m[1]).split()[0][:5] == fold(c["ad"])[:5] for c in PLAN["dersler"]) else None))),
        Tool("ders_test", "10. sınıf konusundan test açar", test, None, {"konu": ("string", "Konu")}, (),
             ((rf"(?:beni |bana )?(.{{3,60}}?)(?:den|dan|ten|tan)? (?:test (?:yap|et|çözelim|hazırla)|soru sor){end}", lambda m: {"konu": m[1]} if guess(m[1]) else None), (rf"(?:yanlışlarımı|tekrar sorularını) (?:sor|aç|tekrarla){end}", lambda m: {}))),
        Tool("ders_notlar", "", lambda: opened(notlar=True) or "Notlarınızı açtım.", None, says=((rf"(?:ders )?notlarımı? (?:aç|göster){end}", lambda m: {}),), model=False),
        Tool("ders_temel", "", lambda ne: opened(temel=ne) or f"{ne[:1].upper() + ne[1:]} konusunu temelden anlatıyorum.", None, {"ne": ("string", "")}, ("ne",),
             ((rf"(?:bana )?(.{{3,80}}?)(?:[yn]?[ıiuü])? (?:temelden|baştan|sıfırdan|en baştan) anlat{end}", lambda m: {"ne": m[1]}),), model=False),
        Tool("ders_bitir", "", stop, None, says=((rf"ders(?: çalışma)? mod(?:unu|undan)(?:nu)? (?:kapat|bitir|çık){end}|ders(?:i)? bitti{end}|çalışmayı bitir{end}", lambda m: {}),), model=False),
        Tool("ders_mola", "", rest, None, says=((rf"mola(?: ver(?:elim)?| verebilir miyiz)?{end}", lambda m: {}),), model=False),
        Tool("ders_ne_kadar", "", how, None, says=((rf"(?:bugün |bu hafta )?ne kadar (?:ders )?çalıştım{end}", lambda m: {}),), model=False),
        Tool("ders_ss", "", snap, "screen.read", says=((rf"(?:ekrandaki|bu) soruyu çöz{end}|(?:ss|ekran görüntüsü) al(?: ve)?(?: soruyu)?(?: çöz)?{end}|ekrandaki soruya bak{end}", lambda m: {}),), model=False))
    first = {"ders_notlar", "ders_temel", "ders_calis", "ders_test", "ders_bitir", "ders_ss"}
    app.tools._says.sort(key=lambda x: x[2].name not in first)
