"""Elimde ne var: kameradan alınan TEK kareye bakar; adı, özellikleri ve kaba bir fiyat aralığı verir.

Kare yalnızca sen isteyince alınır, diske yazılmaz; dışarıya ancak "kamera karen" iznini verdiysen gider. Fiyat modelin tahminidir ve öyle yazılır.
"""
from __future__ import annotations

import asyncio
import base64

from ..brain.brain import NoRoute, find_json
from ..brain.providers import ProviderError
from ..core.tools import Tool, ToolError

PROMPT = """Görüntüde kişinin elinde tuttuğu ya da kameraya gösterdiği nesneye bak. Kişiyi anlatma, tanımaya çalışma. Yalnızca JSON döndür:
{"nesne":"kısa ad, okunuyorsa marka ve model","emin":"yuksek|orta|dusuk","ozellikler":["en çok 6 kısa madde: tür, malzeme, renk, ne işe yarar, görünen yazı, durumu"],"fiyat":{"en_az":sayı,"en_cok":sayı},"arama":"fiyatını aramak için kısa söz"}
Fiyat Türkiye'de yeni ürün için TL cinsinden kaba aralıktır; tahmin edemiyorsan null yaz. Görmediğin özelliği uydurma. Elde nesne yoksa {"nesne":""} yaz."""


def clean(j) -> dict:
    j = j if isinstance(j, dict) else {}
    text = lambda v, n: " ".join(str(v or "").split())[:n]
    out = {"name": text(j.get("nesne"), 90), "sure": j.get("emin") if j.get("emin") in ("yuksek", "orta", "dusuk") else "dusuk", "price": None,
           "features": [t for x in (j.get("ozellikler") if isinstance(j.get("ozellikler"), list) else [])[:6] if (t := text(x, 110))]}
    out["search"] = text(j.get("arama"), 90) or out["name"]
    try:
        a, b = sorted(float(j["fiyat"][k]) for k in ("en_az", "en_cok"))
        if 0 < a <= b < 1e9:
            out["price"] = [round(a), round(b)]
    except (KeyError, TypeError, ValueError):
        pass
    return out


def register(app) -> None:
    async def look(d):
        img = str(d.get("image", ""))
        if not img or len(img) > 4_000_000 or not base64.b64decode(img, validate=True).startswith(b"\xff\xd8"):
            raise ValueError("Görüntü okunamadı.")
        info: dict = {}
        try:
            raw = await app.brain.ask(PROMPT, needs={"camera"}, only=True, images=[img], info=info, max_tokens=900)
        except NoRoute as e:
            raise ValueError("Görüntüye bakabilecek bir model yok: " + "; ".join(t["why"] for t in e.trace)) from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        return {**clean(find_json(raw)), "provider": info.get("provider")}

    async def prices(d):
        from ..bridges import tarayici                           # görsel katman ile köprü yalnızca burada buluşur
        q = " ".join(str(d.get("q", "")).split())[:90]
        if not q or not await app.perms.allow("pc.app", "user", f"Tarayıcıda aranacak: {q} fiyatı"):
            raise ValueError("Aramayı açmadım.")
        try:
            return await asyncio.to_thread(tarayici.show, tarayici.address(f"{q} fiyatı"), "")
        except ToolError as e:
            raise ValueError(str(e)) from None
    app.command("held.look", look)
    app.command("held.prices", prices)

    def ask() -> str:
        app.bus.publish("ui.command", {"name": "held.look"}, src="eldeki")
        return "Elindekini kameraya göster, bakıyorum."
    app.tools.add(Tool("elimde_ne_var", "Kullanıcının kameraya gösterdiği nesneyi tanır, özelliklerini ve tahmini fiyatını söyler", ask, "camera.open", {}, (),
                       ((r"(?:bu |şu )?elimde(?:ki)? (?:ne|nedir|ne var|bu ne|tuttuğum ne|şey ne|şeye bak|ürün ne|ürün nedir)(?: var)?\W*", lambda m: {}), (r"(?:elimdeki(?:nin)?|bunun|şunun|bu) (?:şeyin |ürünün )?(?:fiyatı )?(?:ne kadar|kaç para|kaç lira|fiyatı ne|fiyatı nedir)\W*", lambda m: {}),
                        (r"(?:elimdekine|elimdeki şeye|elimdeki ürüne) bak\W*", lambda m: {})), hint=r"elimde|kac para|fiyat"))
