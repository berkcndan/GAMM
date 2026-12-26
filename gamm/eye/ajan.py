"""Zamanlı ve sürekli ajanlar.

gunluk_ozet (morning_digest): her gün seçilen saatte; uygulama o saatte kapalıysa açılınca bir kez.
izleme (monitor_operative): kur eşiği, haber konusu ya da deprem. Yalnızca YENİ bir şey olunca haber verir; gördüklerini kalıcı tutar.
Arka planda asla onay penceresi açmaz: izni olmayan veri için çalışmaz ve nedenini yazar.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from datetime import datetime

from ..core.store import read_json, write_json
from ..core.text import fold, shared, stems
from ..core.tools import Tool, ToolError

log = logging.getLogger("gamm.ajan")
KINDS = {"ozet": "Günlük özet", "kur": "Kur eşiği", "haber": "Haber izleme", "deprem": "Deprem izleme"}
CUR = {"USD": "Dolar", "EUR": "Euro", "GBP": "Sterlin"}


def due(j: dict, now: float) -> bool:
    if not j["on"]:
        return False
    if j.get("now"):                                             # "Şimdi çalıştır": saat beklenmez
        return True
    if j["kind"] == "ozet":
        t = datetime.fromtimestamp(now)
        h, m = map(int, j["goal"]["at"].split(":"))
        at = t.replace(hour=h, minute=m, second=0, microsecond=0).timestamp()
        return now >= at > (j.get("last") or 0)                  # sabah erken elle çalıştırmak o günün özetini iptal etmez
    return now - (j.get("last") or 0) >= j["every"] * 60


class Agents:
    def __init__(self, app, clock=time.time):
        self.app, self.clock, self._path = app, clock, app.cfg.data / "ajanlar.json"
        raw = read_json(self._path, [])
        self.jobs: list[dict] = [j for j in raw if isinstance(j, dict) and j.get("kind") in KINDS and {"id", "goal", "on"} <= j.keys()] if isinstance(raw, list) else []

    def save(self) -> None:
        write_json(self._path, self.jobs)
        self.app.bus.publish("agent.changed", {}, src="ajan")

    def title(self, j: dict) -> str:
        g = j["goal"]
        return {"ozet": lambda: f"Her gün {g['at']} özeti", "kur": lambda: f"{CUR[g['code']]} {g['value']:g} TL'{'yi aşınca' if g['op'] == '>' else 'nin altına inince'}".replace(".", ","),
                "haber": lambda: f"“{g['topic']}” haberleri", "deprem": lambda: f"{g['place']} çevresi {g['km']} km, {g['mag']:g}+".replace(".", ",")}[j["kind"]]()

    def add(self, kind: str, goal: dict, every: int = 30) -> dict:
        if kind not in KINDS or len(self.jobs) >= 20:
            raise ValueError("geçersiz ajan ya da çok fazla ajan")
        if kind == "ozet":
            m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", str(goal.get("at", "")).strip())
            if not m or int(m[1]) > 23 or int(m[2]) > 59:
                raise ValueError("Saat 08:30 gibi olmalı.")
            goal = {"at": f"{int(m[1]):02d}:{m[2]}"}
        elif kind == "kur":
            if goal.get("code") not in CUR or goal.get("op") not in ("<", ">") or not 0 < float(goal["value"]) < 1e5:
                raise ValueError("kur ya da eşik geçersiz")
            goal = {"code": goal["code"], "op": goal["op"], "value": float(goal["value"])}
        elif kind == "haber":
            t = " ".join(str(goal.get("topic", "")).split())[:80]
            if not stems(t):
                raise ValueError("Neyi izleyeyim?")
            goal = {"topic": t}
        else:
            p = self.app.world.geo.find(str(goal.get("place", "")))
            if not p:
                raise ValueError("Yeri haritamda bulamadım.")
            goal = {"place": p["name"], "lat": p["lat"], "lon": p["lon"], "km": max(20, min(2000, int(goal.get("km") or 300))), "mag": max(2.5, min(9, float(goal.get("mag") or 4)))}
        j = {"id": uuid.uuid4().hex[:8], "kind": kind, "goal": goal, "every": max(10, min(1440, int(every))), "on": True, "last": None, "note": "", "seen": [], "findings": []}
        if kind == "ozet":                                       # bugünün saati geçtiyse yarın başlasın
            j["last"] = self.clock() if due(j, self.clock()) else None
        self.jobs.append(j)
        self.save()
        return j

    async def run(self, j: dict) -> str | None:
        """Bir tur. Haber verilecek metni ya da None döndürür. Bulgu ve görülenler bir sonraki tura taşınır."""
        live, g = self.app.live, j["goal"]
        if j["kind"] in ("ozet", "kur", "haber") and not live.demo and not live.allowed():
            raise ValueError("canlı veri kapalı; menüdeki bilgi kutusundan aç")
        if j["kind"] == "ozet":
            from .brifing import scenes
            await live.refresh()
            parts = [s["say"] for s in scenes(live, self.app.world.geo, 5) if s["type"] != "harita"]
            notes = [n["text"][:120] for n in self.app.archive.notes(30) if n["kind"] != "faded" and self.clock() - n["ts"] < 86400][:4]
            if notes:
                parts.append("Son 24 saatte aldığın notlar: " + "; ".join(notes) + ".")
            return "\n\n".join(parts) + ("\n\n(DEMO veri)" if live.demo else "\n\n(Bazı veriler güncellenemedi)" if live.errors else "")
        if j["kind"] == "kur":
            await live.refresh(kinds=("doviz",))
            if "doviz" in live.errors:
                raise ValueError("kur alınamadı: " + live.errors["doviz"])
            v = live.now("doviz")["now"].get(g["code"])
            hit = v is not None and (v > g["value"] if g["op"] == ">" else v < g["value"])
            was, j["seen"] = bool(j["seen"]), [1] if hit else []
            return f"{CUR[g['code']]} {v:.2f} lira oldu; {'üst' if g['op'] == '>' else 'alt'} eşiğin {g['value']:g} liraydı.".replace(".", ",", 1) if hit and not was else None
        if j["kind"] == "haber":
            await live.refresh(kinds=("haber",))
            if "haber" in live.errors:
                raise ValueError("haberler alınamadı")
            q = stems(g["topic"])
            hits = [h for h in live.now("haber") or [] if shared(q, stems(f"{h['title']} {h['text']}")) == len(q)]
            new = [h for h in hits if fold(h["title"]) not in j["seen"]]
            j["seen"] = (j["seen"] + [fold(h["title"]) for h in new])[-200:]
            j["findings"] = (j["findings"] + [f"{time.strftime('%d.%m %H:%M')} {h['title']} ({h['source']})" for h in new])[-30:]
            return f"“{g['topic']}” hakkında {len(new)} yeni haber:\n" + "\n".join(f"- {h['title']} ({h['source']})" for h in new[:5]) if new else None
        if not {"query"} <= self.app.gate.granted("usgs"):
            raise ValueError("deprem akışına izin yok; Dünya ekranında Depremler katmanını yükle ve “Her zaman” de")
        w = self.app.world
        await w.feed("usgs")
        from .world import km
        new = [i for i in w.feeds["usgs"][1] if i["id"] not in j["seen"] and i["mag"] >= g["mag"] and km((g["lat"], g["lon"]), (i["lat"], i["lon"])) <= g["km"]]
        j["seen"] = (j["seen"] + [i["id"] for i in new])[-200:]
        j["findings"] = (j["findings"] + [f"{i['mag']} {i['name']}" for i in new])[-30:]
        return f"{g['place']} çevresinde {len(new)} yeni deprem (USGS):\n" + "\n".join(f"- {i['name']}, {i['detail']}" for i in new[:5]) if new else None

    async def tick(self) -> None:
        for j in [x for x in self.jobs if due(x, self.clock())]:
            j["last"] = self.clock()
            j.pop("now", None)
            try:
                text, j["note"] = await self.run(j), ""
            except ValueError as e:
                text, j["note"] = None, str(e)[:200]
            except Exception as e:
                log.exception("ajan %s", j["kind"])
                text, j["note"] = None, f"hata: {type(e).__name__}"
            if text and j in self.jobs:
                await self.app.assistant.wait()                   # süren cevabın üstüne konuşma
                self.app.assistant.say(text)
                self.app.bus.publish("agent.report", {"title": self.title(j), "text": text[:200]}, src="ajan")
            self.save()

    async def loop(self) -> None:
        await asyncio.sleep(8)
        while True:
            await self.tick()
            await asyncio.sleep(20)


def register(app) -> None:
    a = app.agents = Agents(app)

    async def boot():
        app.spawn(a.loop())
    app.starts.append(boot)
    num = lambda s: float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)

    def make(tur: str, konu: str = "", deger: float = 0, yon: str = ">") -> str:
        try:
            j = a.add(tur, {"ozet": {"at": konu}, "kur": {"code": konu, "op": yon, "value": deger}, "haber": {"topic": konu}, "deprem": {"place": konu, "mag": deger or 4}}.get(tur, {}))
        except (ValueError, KeyError) as e:
            raise ToolError(str(e)) from None
        return f"Tamam, izliyorum: {a.title(j)}. Beceriler ve ajanlar ekranından durdurabilirsin."
    code = {"dolar": "USD", "euro": "EUR", "sterlin": "GBP"}
    app.tools.add(Tool("ajan_kur", "Zamanlı özet ya da sürekli izleme kurar", make, "agent.write",
                       {"tur": ("string", "ozet, kur, haber ya da deprem"), "konu": ("string", "ozet: saat 08:30; kur: USD/EUR/GBP; haber: konu; deprem: şehir"), "deger": ("number", "kur eşiği ya da en küçük büyüklük"), "yon": ("string", "> ya da <")}, ("tur",),
                       ((r"her (?:sabah|gün|akşam) (?:saat )?(\d{1,2})(?:[:.](\d{2}))?(?:['’]?\w+)? (?:beni aydınlat|özet (?:ver|geç)|brifing ver)[.!?]*", lambda m: {"tur": "ozet", "konu": f"{m[1]}:{m[2] or '00'}"}),
                        (r"(dolar|euro|sterlin) (\d+(?:[.,]\d+)?)(?:\s?(?:tl|lira))?(?:['’]?\w+)? (geçince|aşınca|altına inince|altına düşünce) (?:haber ver|söyle|uyar)[.!?]*", lambda m: {"tur": "kur", "konu": code[m[1].lower()], "deger": num(m[2]), "yon": ">" if m[3].lower().startswith(("geç", "aş")) else "<"}),
                        (r"(.+?)(?:['’]\w+)? (?:çevresindeki )?depremleri(?:ni)? izle[.!?]*", lambda m: {"tur": "deprem", "konu": m[1]}), (r"(.+?) (?:haberlerini|gündemini) (?:izle|takip et)[.!?]*", lambda m: {"tur": "haber", "konu": m[1]})),
                       hint=r"haber ver|izle|takip et|her sabah|her gun|uyar"))

    async def view(d):
        return [{**{k: j.get(k) for k in ("id", "kind", "on", "last", "note", "findings", "every")}, "title": a.title(j)} for j in a.jobs]

    async def add(d):
        return a.add(str(d["kind"]), dict(d["goal"]), int(d.get("every", 30)))["id"]

    async def set_(d):
        for j in a.jobs:
            if j["id"] == d["id"]:
                if d.get("delete"):
                    a.jobs.remove(j)
                elif d.get("now"):
                    j.update(now=True, on=True)
                    await a.tick()
                else:
                    j["on"] = bool(d["on"])
                return a.save()
    for n, f in (("view", view), ("add", add), ("set", set_)):
        app.command(f"agent.{n}", f)
