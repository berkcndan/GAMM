"""Ekran denemesi için bilinen sohbetlerden örnek ağaç: ani_verisi.py <veri klasörü>"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[2]), str(Path(__file__).parents[1] / "ornek")]
from gamm.core.text import fold  # noqa: E402
from gamm.memory import bag, karakter  # noqa: E402
from sohbetler import CHATS  # noqa: E402

SAY = {"Mert Aydın": ("Takılarak sever, zor günde ilk o gelir", [("ozellikler", "Şakayla sever", "Moralin bozukken takılıp evine çağırmış", 6), ("sevgi", "", "Taşınırken istemeden yardıma gelmiş", 3), ("ortak", "", "İkiniz de halı saha ve oyunu seviyorsunuz", 5)], ["Annesinin mantısı", "Yeni eve taşındığınız gün"]),
       "Selin Koç": ("Bir şeye ihtiyacı olunca yazıyor, sen isteyince müsait olmuyor", [("ozellikler", "İhtiyaç odaklı", "Hâl hatırdan sonra hemen bir istek geliyor", 7), ("baski", "suçlu hissettirme", "Hayır deyince seni arkadaşlığınla sınıyor", 5), ("mesafe", "", "Yardım istediğinde yoğun olduğunu söylemiş", 2)], ["Netflix şifresi istediği doğum günün"]),
       "Deniz": ("Seni düşünen, kırıldığını açıkça söyleyen biri", [("ozellikler", "Açık konuşur", "Kırılınca söylüyor, barışmayı biliyor", 3), ("sevgi", "", "Hastayken çorba yapıp ilacını takip etmiş", 6)], ["Göl kenarındaki bank"]), "Kemal Bey": ("Düzenli ve kibar bir iş arkadaşı", [("ozellikler", "Net ve düzenli", "Tarihi, işi ve beklentiyi açık yazıyor", 8)], []),
       "Can Yıldız": ("Eskiden yakındı, son aylarda kısa cevaplarla uzaklaşmış", [("ozellikler", "Kaçınır", "Plan sorunca bakarız deyip geçiyor", 5), ("mesafe", "", "Buluşma tekliflerini ertelemiş", 6)], ["Birlikte gittiğiniz konser"]), "Zeynep Abla": ("Seni kollayan, her işine yetişen abla", [("ozellikler", "Kollayıcı", "Yemeğini, montunu, doktorunu takip ediyor", 9), ("sevgi", "", "İşe girince herkesten çok sevinmiş", 3)], ["Lunapark günü"])}
cards = {}
for who, (summary, rows, mem) in SAY.items():
    m = CHATS[who]["msgs"]
    kept = [{"kind": k, "title": t, "text": x, "tur": "", "at": list(range(n))} if k != "baski" else {"kind": k, "title": "", "text": x, "tur": t, "at": list(range(n))} for k, t, x, n in rows]
    b = bag.build(who, m, kept, [{"text": x, "at": [i * 9]} for i, x in enumerate(mem)], summary, None)
    cards[f"whatsapp:{fold(who)}"] = {"name": who, "source": "whatsapp", "count": 60, "chars": 1800, "first": m[0].ts, "last": m[-1].ts, "hours": [0] * 24, "topics": {}, "places": {}, "reply": [], "note": "", "place": "",
                                      "character": {"traits": [{"title": x["title"], "text": x["text"], "n": len(x["at"])} for x in kept if x["kind"] == "ozellikler"], "tip": "Net ve kısa yaz", "stats": karakter.measure(who, m), "from": 60, "ts": time.time(), "by": "groq", "checked": True}, "bond": b}
kopya = json.loads(json.dumps(cards[f"whatsapp:{fold('Selin Koç')}"]))      # aynı kişinin Instagram hesabı: birleştirme denemesi
cards["instagram:selinkoc_"] = {**kopya, "name": "selinkoc_", "source": "instagram"}
cards["instagram:selinkoc_"]["bond"]["memories"] = [{"text": "Hikâyene ilk o yazmış", "ts": None}]
Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
Path(sys.argv[1], "people.json").write_text(json.dumps(cards, ensure_ascii=False), encoding="utf-8")
