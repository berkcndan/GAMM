"""3B şekil atölyesi: elle ya da sözle yapılan modeller. Parçalar basit cisimlerdir; model yalnızca parça listesi önerir, sınırları burası çizer."""
from __future__ import annotations

import math
import re

from ..brain.brain import NoRoute, find_json
from ..brain.providers import ProviderError
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool

TYPES = ("kup", "kure", "silindir", "koni", "halka", "cizgi")
COLORS = {"kirmizi": "#e2574c", "mavi": "#4c8ee2", "yesil": "#54b36a", "sari": "#e8c34a", "turuncu": "#ff9d5c", "mor": "#9a6be0", "pembe": "#e87fb0", "beyaz": "#ece8e1", "siyah": "#2a2c33", "gri": "#8f939c", "kahverengi": "#8a5a3a"}
_NAMES = {"kup": "kup", "kutu": "kup", "kure": "kure", "top": "kure", "silindir": "silindir", "koni": "koni", "halka": "halka", "simit": "halka"}
MAX = 120
DRAFT = """İstenen nesneyi basit cisimlerle kur. Yalnızca JSON döndür: {"parcalar":[{"t":"kup","p":[x,y,z],"r":[x,y,z],"s":[en,boy,derinlik],"c":"#rrggbb"}]}
t: kup | kure | silindir | koni | halka. Hepsi birim boydadır (en=boy=derinlik=1); s ile ölçeklenir. Silindir ve koni y ekseni boyunca dikeydir, halka xy düzlemindedir.
p merkezdir; y yukarıdır; zemin y=0. r derecedir. Bütün model yaklaşık 4 birim içinde kalsın, 6-40 parça kullan, parçalar birbirine değsin, bakışımlı ve tanınır olsun, renkleri uygun seç.
"""


def clean(raw) -> list[dict]:
    """Dışarıdan gelen parça listesini doğrular; bozuk parçayı atar, sınırlara çeker."""
    def vec(v, lo, hi, base):
        v = v if isinstance(v, (list, tuple)) and len(v) == 3 else base
        out = [float(x) for x in v]
        if not all(math.isfinite(x) for x in out):
            raise ValueError
        return [round(min(hi, max(lo, x)), 4) for x in out]
    out = []
    for x in raw if isinstance(raw, list) else []:
        try:
            t = fold(str(x["t"]))
            if t not in TYPES:
                continue
            c = str(x.get("c") or "")
            item = {"t": t, "p": vec(x.get("p"), -20, 20, (0, .5, 0)), "r": vec(x.get("r"), -720, 720, (0, 0, 0)), "s": vec(x.get("s"), .02, 20, (1, 1, 1)), "c": c.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else COLORS.get(fold(c), "#ff9d5c")}
            if t == "cizgi":
                item["pts"] = [vec(p, -20, 20, (0, 0, 0)) for p in x["pts"][:400]]
                if len(item["pts"]) < 2:
                    continue
            out.append(item)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out[:MAX]


def simple(text: str) -> dict | None:
    """"kırmızı küp" -> modelsiz tek cisim."""
    w = fold(text).split()
    w = [x for x in w if x not in ("bir", "bi", "tane", "buyuk", "kucuk")]
    if not w or w[-1] not in _NAMES or any(x not in COLORS for x in w[:-1]):
        return None
    k = 2 if "buyuk" in fold(text).split() else .5 if "kucuk" in fold(text).split() else 1
    return {"t": _NAMES[w[-1]], "p": [0, .5 * k, 0], "r": [0, 0, 0], "s": [k, k, k], "c": COLORS[w[0]] if len(w) > 1 else "#ff9d5c"}


def register(app) -> None:
    path = app.cfg.data / "sekil.json"

    async def view(d):
        return {"items": clean(read_json(path, [])), "colors": list(COLORS.values())}

    async def save(d):
        write_json(path, clean(d.get("items")))
        return True

    async def draft(d):
        text = str(d.get("text") or "").strip()[:300]
        if not text:
            raise ValueError("Ne yapayım? Örneğin: kırmızı bir araba.")
        if one := simple(text):
            return {"items": [one], "add": True}
        try:
            raw = await app.brain.ask(f"{DRAFT}\nİstek: {text}", heavy=True, max_tokens=3500, needs={"chat"}, only=True)
        except NoRoute as e:
            raise ValueError("Model yok; şekilleri elle ekleyebilirsin. (" + "; ".join(t["why"] for t in e.trace) + ")") from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        j = find_json(raw)
        items = [x for x in clean(j.get("parcalar") if isinstance(j, dict) else j) if x["t"] != "cizgi"]
        if not items:
            raise ValueError("Bunu çizemedim; daha basit anlatır mısın?")
        return {"items": items, "add": False}
    for n, f in (("view", view), ("save", save), ("draft", draft)):
        app.command(f"shape.{n}", f)

    def opened(ne: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "sekil", "arg": {"text": ne} if ne else None}, src="sekil")
        return f"3B atölyede yapıyorum: {ne}." if ne else "3B atölyeyi açtım."
    d3 = r"(?:3[ -]?(?:b|d|boyutlu)|üç boyutlu)"
    app.tools.add(Tool("sekil_yap", "3B atölyeyi açar; istenirse sözle anlatılan nesneyi basit cisimlerle kurar", opened, None, {"ne": ("string", "Yapılacak nesne")}, (),
                       ((rf"{d3} (?:atölye(?:yi|sini)?|şekil(?:leri)?|çizim)(?: aç| yap)?[.!?]*", lambda m: {}),
                        (rf"(?:bana )?{d3} (?:bir |bi )?(.+?) (?:yap|oluştur|çiz|tasarla|yarat|ekle)(?:ar mısın|sana)?[.!?]*", lambda m: {"ne": m[1]})), hint=r"\b3 ?[bd]\b|uc boyutlu"))
