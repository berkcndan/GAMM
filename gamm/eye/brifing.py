"""“Aydınlat beni”: canlı veriden sahne sahne görsel brifing. Anlatım veriden kurulur, model yazmaz; bu yüzden uydurma içeremez."""
from __future__ import annotations

import re
import time

from ..core.tools import Tool
from .canli import CODES, group, tr

DAYS, MONTHS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"), ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_NUM = re.compile(r"%\s?\d+(?:[.,]\d+)*|\b\d+(?:[.,]\d+)*\s(?:milyar|milyon|bin|kişi|ton|yüzde|puan|derece|gün|yıl|sefer)\b(?:\s(?:lira|TL|dolar|euro|kişi|öğrenci|ton))?")


def scenes(live, geo, limit: int = 4) -> list[dict]:
    """Sahne: tür + okunacak cümle + ekrandaki veri + kaynak. Olmayan veri için sahne kurulmaz."""
    t, out = time.localtime(), []
    hello = "Günaydın" if 5 <= t.tm_hour < 12 else "İyi günler" if t.tm_hour < 18 else "İyi akşamlar"
    head = f"{hello}. Bugün {t.tm_mday} {MONTHS[t.tm_mon - 1]} {DAYS[t.tm_wday]}."
    if w := live.now("hava"):
        d = w["days"][0] if w["days"] else None
        out.append({"type": "hava", "say": f"{head} {live.city} {w['temp']} derece, {w['sky']}." + (f" Gün içinde {d['min']} ile {d['max']} derece arasında, yağış ihtimali yüzde {d['rain']}." if d else ""), "data": {**w, "city": live.city}, "sources": ["Open-Meteo"]})
    else:
        out.append({"type": "baslik", "say": head, "data": {"title": head}, "sources": []})
    if fx := live.now("doviz"):
        h, now = fx["history"], fx["now"]
        say = "Merkez Bankası satış kuruna göre " + ", ".join(f"{CODES[k].lower()} {tr(now[k])} lira" for k in ("USD", "EUR") if k in now) + "."
        if len(h) >= 3 and h[0].get("USD"):
            p = 100 * (now["USD"] / h[0]["USD"] - 1)
            say += f" Dolar {len(h)} iş gününde yüzde {tr(abs(p), 1)} {'yükseldi' if p > 0 else 'geriledi'}." if abs(p) >= .05 else " Dolar bu sürede neredeyse değişmedi."
        out.append({"type": "grafik", "say": say, "data": {"series": h, "now": now}, "sources": ["TCMB"]})
    news = group(live.now("haber") or [])
    places = []
    for g in news[:limit]:
        src = [i["source"] for i in g["items"]]
        for p in geo.mentioned(" ".join(i["title"] for i in g["items"]), 2):
            places.append({"name": p["name"], "lat": p["lat"], "lon": p["lon"], "title": g["title"]})
        nums = list(dict.fromkeys(m.strip() for i in g["items"] for m in _NUM.findall(i["title"])))[:3]
        base = {"title": g["title"], "text": g["text"], "url": g["items"][0]["url"]}
        if len(src) > 1:                                       # aynı olay, farklı başlıklar
            out.append({"type": "karsilastirma", "say": f"{g['title']}. Bu haberi {len(src)} kaynak veriyor: {', '.join(src)}.", "data": {**base, "items": [{"source": i["source"], "title": i["title"], "url": i["url"]} for i in g["items"]], "numbers": nums}, "sources": src})
        else:
            out.append({"type": "sayi" if nums else "haber", "say": f"{src[0]}: {g['title']}.", "data": {**base, "numbers": nums}, "sources": src})
    if places:
        uniq = list({p["name"]: p for p in places}.values())[:6]
        out.append({"type": "harita", "say": f"Haberlerde adı geçen yerler: {', '.join(p['name'] for p in uniq)}.", "data": {"places": uniq}, "sources": []})
    if live.demo:
        for s in out:
            s["sources"] = ["örnek veri, gerçek değil"]
    return out


def register(app) -> None:
    async def build(d):
        live = app.live
        if not live.demo:
            if not live.allowed():
                await live.enable(True)
            await live.refresh()
        s = scenes(live, app.world.geo)
        if len(s) == 1 and s[0]["type"] == "baslik":
            raise ValueError("Şu an canlı veriye ulaşamadım: " + "; ".join(f"{k} {v}" for k, v in live.errors.items()) + ". Demo veriyle deneyebilirsin.")
        return {"scenes": s, "demo": live.demo, "stale": sorted(live.errors)}
    app.command("brief.build", build)

    def opened() -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "brifing"}, src="brifing")
        return "Aydınlatıyorum."
    app.tools.add(Tool("aydinlat", "Günün görsel ve sesli brifingini başlatır", opened, None, says=((r"(?:gamm[,\s]+)?(?:beni )?aydınlat(?: beni)?[.!?]*|(?:günlük )?brifing(?: ver| aç)?[.!?]*", lambda m: {}),), hint=r"brifing|aydinlat|ozet gec"))
