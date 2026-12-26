"""Canlı veri: hava (Open-Meteo), döviz (TCMB), manşetler (RSS). Hiçbiri anahtar istemez.

Kullanıcı bir kez açar; istekte yalnızca seçtiği şehrin yaklaşık konumu gider. Çekilemezse son bilinen veri "güncellenemedi"
işaretiyle gösterilir. Demo verisi pakettedir, internete çıkmaz ve her yerde DEMO diye etiketlidir.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree as ET

import httpx

from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import shared, stems
from ..core.tools import Tool, ToolError

DESTS = {"openmeteo": {"query", "place"}, "tcmb": {"query"}, "haber": {"query"}}
FEEDS = [("AA", "https://www.aa.com.tr/tr/rss/default?cat=guncel"), ("TRT Haber", "https://www.trthaber.com/manset_articles.rss"),
         ("NTV", "https://www.ntv.com.tr/turkiye.rss"), ("Hürriyet", "https://www.hurriyet.com.tr/rss/gundem"),
         ("Sözcü", "https://www.sozcu.com.tr/feeds-rss-category-gundem"), ("CNN Türk", "https://www.cnnturk.com/feed/rss/all/news")]
FRESH = {"hava": 1800, "doviz": 3600, "haber": 600}
SKY = {0: "açık", 1: "az bulutlu", 2: "parçalı bulutlu", 3: "bulutlu", 45: "sisli", 48: "kırağılı sis", 51: "hafif çisenti", 53: "çisenti", 55: "yoğun çisenti", 61: "hafif yağmurlu", 63: "yağmurlu",
       65: "kuvvetli yağmurlu", 66: "donan yağmur", 67: "donan yağmur", 71: "hafif karlı", 73: "karlı", 75: "yoğun karlı", 77: "kar taneli", 80: "sağanak", 81: "sağanak", 82: "şiddetli sağanak",
       85: "kar sağanağı", 86: "kar sağanağı", 95: "gök gürültülü", 96: "dolulu fırtına", 99: "dolulu fırtına"}
CODES = {"USD": "Dolar", "EUR": "Euro", "GBP": "Sterlin"}


def tr(x: float, n: int = 2) -> str:
    return f"{x:,.{n}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def xml(raw: bytes) -> ET.Element:
    if b"<!DOCTYPE" in raw[:2000].upper() or b"<!ENTITY" in raw.upper():      # şişirme/dış varlık saldırıları
        raise ValueError("beklenmeyen XML")
    return ET.fromstring(raw)


def parse_weather(d: dict) -> dict:
    c, day = d["current"], d["daily"]
    return {"temp": round(float(c["temperature_2m"])), "feels": round(float(c["apparent_temperature"])), "wind": round(float(c["wind_speed_10m"])), "sky": SKY.get(int(c["weather_code"]), "değişken"),
            "days": [{"date": str(t)[:10], "min": round(float(a)), "max": round(float(b)), "sky": SKY.get(int(w), "değişken"), "rain": int(p or 0)}
                     for t, a, b, w, p in zip(day["time"], day["temperature_2m_min"], day["temperature_2m_max"], day["weather_code"], day["precipitation_probability_max"])][:4]}


def parse_rates(raw: bytes) -> dict:
    out = {}
    for c in xml(raw).iter("Currency"):
        k, v = c.get("CurrencyCode") or c.get("Kod"), c.findtext("ForexSelling")
        if k in CODES and v:
            out[k] = round(float(v) / float(c.findtext("Unit") or 1), 4)
    if "USD" not in out:
        raise ValueError("kur bulunamadı")
    return out


def parse_feed(source: str, raw: bytes, limit: int = 15) -> list[dict]:
    """RSS ve Atom. Metin düz yazıya indirilir; bağlantı yalnızca http(s) ise alınır."""
    plain = lambda s: " ".join(re.sub(r"<[^>]+>", " ", unescape(unescape(s or ""))).split())
    out = []
    for it in xml(raw).iter():
        if it.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        f = {ch.tag.rsplit("}", 1)[-1]: ch for ch in it}
        get = lambda *k: next((f[x].text or "" for x in k if x in f and (f[x].text or "").strip()), "")
        title, link = plain(get("title"))[:200], get("link").strip() or (f["link"].get("href", "") if "link" in f else "")
        when = get("pubDate", "published", "updated").strip()
        try:
            ts = parsedate_to_datetime(when).timestamp()
        except (TypeError, ValueError):
            try:
                ts = datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()
            except ValueError:
                ts = None
        if title:
            out.append({"source": source, "title": title, "text": plain(get("description", "summary"))[:300], "url": link if re.match(r"https?://", link) else "", "ts": ts})
    return out[:limit]


def group(items: list[dict]) -> list[dict]:
    """Aynı olayı anlatan başlıkları birleştirir; çok kaynaklı ve yeni olan öne çıkar."""
    groups: list[dict] = []
    for i in sorted(items, key=lambda x: -(x["ts"] or 0)):
        s = stems(i["title"])
        for g in groups:
            n = min(shared(s, g["stems"]), shared(g["stems"], s))
            if n >= 3 and n / max(1, min(len(s), len(g["stems"]))) >= .5:
                if i["source"] not in {x["source"] for x in g["items"]}:
                    g["items"].append(i)
                break
        else:
            groups.append({"stems": s, "items": [i]})
    groups.sort(key=lambda g: (-len(g["items"]), -(g["items"][0]["ts"] or 0)))
    return [{"title": g["items"][0]["title"], "text": g["items"][0]["text"], "ts": g["items"][0]["ts"], "items": g["items"]} for g in groups]


def demo() -> dict:
    now, today = time.time(), date.today()
    n = lambda s, t, x="": {"source": s, "title": t, "text": x, "url": "", "ts": now - 3600}
    return {"hava": {"temp": 14, "feels": 12, "wind": 18, "sky": "parçalı bulutlu", "days": [{"date": str(today + timedelta(i)), "min": 8 + i, "max": 15 + i, "sky": "az bulutlu", "rain": 10 * i} for i in range(4)]},
            "doviz": {"now": {"USD": 40.0, "EUR": 43.98, "GBP": 52.0}, "date": str(today), "history": [{"date": str(today - timedelta(6 - i)), "USD": 39.4 + i * .1, "EUR": 43.2 + i * .13} for i in range(7)]},
            "haber": [n("Örnek Ajans", "Ankara ile İzmir arasında hızlı tren seferleri %20 artırıldı", "Örnek haber metni."), n("Örnek Gazete", "Hızlı tren Ankara İzmir hattında seferler artırıldı: günde 12 sefer"),
                      n("Örnek Ajans", "Trabzon'da bilim şenliğine 15 bin öğrenci katıldı"), n("Örnek Gazete", "Van Gölü'nde su seviyesi ölçümleri başladı")]}


class Live:
    def __init__(self, app):
        self.app, self._set, self._cache = app, app.cfg.data / "canli_ayar.json", app.cfg.data / "canli.json"
        s, c = read_json(self._set, {}), read_json(self._cache, {})
        s = s if isinstance(s, dict) else {}
        self.on, self.demo, self.city = s.get("on") is True, s.get("demo") is True, str(s.get("city") or "İstanbul")
        self.data: dict[str, dict] = {k: v for k, v in c.items() if k in FRESH and isinstance(v, dict) and "ts" in v and "data" in v} if isinstance(c, dict) else {}
        self.errors: dict[str, str] = {}
        self._busy = asyncio.Lock()

    def save(self) -> None:
        write_json(self._set, {"on": self.on, "demo": self.demo, "city": self.city})

    def allowed(self) -> bool:
        return self.on and all(c <= self.app.gate.granted(d) for d, c in DESTS.items())

    async def enable(self, on: bool) -> None:
        if on:
            if self.app.gate.lock:
                raise ValueError("Dışarıya kapalısın. Önce Gizlilik panelinden aç.")
            if not all(c <= self.app.gate.granted(d) for d, c in DESTS.items()):
                a = await self.app.approvals.ask("Canlı veri açılsın mı?", f"Hava Open-Meteo'dan, kurlar TCMB'den, manşetler {', '.join(s for s, _ in FEEDS)} RSS'inden çekilir. "
                                                 f"Giden tek bilgi seçtiğin şehrin ({self.city}) yaklaşık konumu; siteler IP adresini görür.", [("session", "Bu oturum"), ("always", "Her zaman"), ("deny", "Hayır")], kind="privacy")
                if a.choice == "deny":
                    raise ValueError("Canlı veri kapalı kaldı.")
                for d, c in DESTS.items():
                    self.app.gate.grant(d, c, a.choice)
            self.demo = False
        self.on = on
        self.save()

    async def get(self, dest: str, url: str) -> bytes:
        try:
            async with self.app.egress.open(Request(dest, url, method="GET", headers={"User-Agent": "Mozilla/5.0 (GAMM)"}), DESTS[dest], timeout=12) as r:
                if r.status_code != 200:
                    raise ValueError(f"HTTP {r.status_code}")
                out = bytearray()
                async for b in r.aiter_bytes():
                    out += b
                    if len(out) > 4_000_000:
                        raise ValueError("yanıt çok büyük")
                return bytes(out)
        except httpx.HTTPError as e:
            raise ValueError(f"ulaşılamadı ({type(e).__name__})") from None

    async def _hava(self):
        p = self.app.world.geo.find(self.city)
        if not p:
            raise ValueError("şehir bulunamadı")
        return parse_weather(json.loads(await self.get("openmeteo", f"https://api.open-meteo.com/v1/forecast?latitude={p['lat']:.1f}&longitude={p['lon']:.1f}&timezone=auto&forecast_days=4"
                             "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max")))

    async def _doviz(self):
        now = parse_rates(await self.get("tcmb", "https://www.tcmb.gov.tr/kurlar/today.xml"))
        old = {h["date"]: h for h in (self.data.get("doviz", {}).get("data", {}).get("history") or [])}

        async def day(d: date):
            if str(d) in old:
                return old[str(d)]
            try:
                r = parse_rates(await self.get("tcmb", f"https://www.tcmb.gov.tr/kurlar/{d:%Y%m}/{d:%d%m%Y}.xml"))
                return {"date": str(d), "USD": r["USD"], "EUR": r.get("EUR")}
            except (ValueError, ET.ParseError):                       # tatil günü: kur yayımlanmaz
                return None
        days = [d for d in (date.today() - timedelta(i) for i in range(10, 0, -1)) if d.weekday() < 5]
        hist = [h for h in await asyncio.gather(*map(day, days)) if h]
        return {"now": now, "date": str(date.today()), "history": hist + [{"date": str(date.today()), "USD": now["USD"], "EUR": now.get("EUR")}]}

    async def _haber(self):
        got = await asyncio.gather(*(self.get("haber", u) for _, u in FEEDS), return_exceptions=True)
        out = []
        for (s, _), raw in zip(FEEDS, got):
            if isinstance(raw, bytes):
                try:
                    out += parse_feed(s, raw)
                except (ValueError, ET.ParseError):
                    continue
        if not out:
            raise ValueError("hiçbir haber kaynağına ulaşılamadı")
        return out

    async def refresh(self, force: bool = False, kinds=tuple(FRESH)) -> None:
        if not self.allowed():
            return
        async with self._busy:
            async def one(k: str) -> None:
                c = self.data.get(k)
                if not force and c and time.time() - c["ts"] < FRESH[k] and k not in self.errors and (k != "hava" or c.get("city") == self.city):
                    return
                try:
                    self.data[k] = {"ts": time.time(), "data": await getattr(self, "_" + k)(), "city": self.city}
                    self.errors.pop(k, None)
                except (ValueError, KeyError, TypeError, ET.ParseError, PrivacyBlocked) as e:
                    self.errors[k] = str(e)[:120] or "okunamadı"
                    if k == "hava" and c and c.get("city") != self.city:       # başka şehrin havası gösterilmez
                        self.data.pop(k, None)
            await asyncio.gather(*map(one, kinds))
            write_json(self._cache, self.data)
        self.app.bus.publish("live.changed", {}, src="canli")

    def now(self, k: str):
        return demo()[k] if self.demo else (self.data.get(k) or {}).get("data")

    def view(self) -> dict:
        card = lambda k: {"data": self.now(k), "ts": None if self.demo else (self.data.get(k) or {}).get("ts"), "error": None if self.demo else self.errors.get(k) or (None if self.allowed() or not self.data.get(k) else "canlı veri kapalı")}
        news = group(self.now("haber") or [])[:5]
        return {"on": self.allowed(), "demo": self.demo, "city": self.city, "hava": card("hava"), "doviz": card("doviz"),
                "haber": {**card("haber"), "data": [{"title": g["title"], "url": g["items"][0]["url"], "sources": [i["source"] for i in g["items"]]} for g in news]},
                "notes": [{"text": n["text"][:120], "kind": n["kind"]} for n in self.app.archive.notes(20) if n["kind"] != "faded"][:3]}

    async def need(self, k: str):
        if not self.demo:
            if not self.allowed():
                await self.enable(True)
            await self.refresh(kinds=(k,))
        d = self.now(k)
        if not d:
            raise ValueError(f"Güncellenemedi: {self.errors.get(k, 'veri yok')}.")
        tail = " (DEMO veri)" if self.demo else f" (güncellenemedi; {time.strftime('%d.%m %H:%M', time.localtime(self.data[k]['ts']))} verisi)" if k in self.errors else ""
        return d, tail


def register(app) -> None:
    live = app.live = Live(app)

    def safe(fn):
        async def run(*a, **k):
            try:
                return await fn(*a, **k)
            except ValueError as e:
                raise ToolError(str(e)) from None
        return run

    @safe
    async def weather(sehir: str = "") -> str:
        if sehir:
            await set_city(sehir)
        d, tail = await live.need("hava")
        t = d["days"][0] if d["days"] else {}
        return f"{live.city}: {d['temp']} derece, {d['sky']}, hissedilen {d['feels']}." + (f" Bugün {t['min']} ile {t['max']} arası, yağış ihtimali %{t['rain']}." if t else "") + "".join(f" {n}: {x['sky']}, {x['min']}-{x['max']} derece, yağış %{x['rain']}." for n, x in zip(("Yarın", "Öbür gün"), d["days"][1:3])) + tail

    @safe
    async def rates() -> str:
        d, tail = await live.need("doviz")
        return "TCMB satış kuru: " + ", ".join(f"{CODES[k]} {tr(v)} TL" for k, v in d["now"].items()) + "." + tail

    @safe
    async def news() -> str:
        d, tail = await live.need("haber")
        return "Öne çıkanlar:" + "".join(f"\n- {g['title']} ({', '.join(i['source'] for i in g['items'])})" for g in group(d)[:6]) + tail

    async def set_city(name: str) -> None:
        p = app.world.geo.find(name)
        if not p:
            raise ValueError(f"“{name}” haritamda yok")
        live.city = p["name"]
        live.save()
    app.tools.add(
        Tool("hava_durumu", "Hava, yağmur, kar ve sıcaklık: kullanıcının şehrinde şu an ve önümüzdeki günler. Hava sorularında bunu kullan", weather, None, {"sehir": ("string", "Şehir; boşsa varsayılan")}, (),
             ((r"hava (?:nasıl|durumu)[.!?]*", lambda m: {}), (r"(?!(?:peki|ya|e|acaba|bugün|yarın|şimdi|orada|orda|burada|dışarıda|sence|bu)\b)(.+?)(?:['’]\w+)? hava (?:nasıl|durumu)[.!?]*", lambda m: {"sehir": m[1]})), hint=r"\bhava\b|\bhava(?:lar|si|yi)|yagmur|yagis|\bkar\b|sicaklik|semsiye|kac derece|firtina"),
        Tool("doviz_kuru", "TCMB dolar, euro ve sterlin kuru", rates, None, says=((r"(?:dolar|euro|döviz|kur)(?:lar)? (?:kaç|ne kadar|kuru|nasıl)(?: tl| lira)?[.!?]*", lambda m: {}),), hint=r"dolar|euro|doviz|\bkur|sterlin"),
        Tool("mansetler", "Günün manşetleri (birden çok kaynak)", news, None, says=((r"(?:gündemde ne var|manşetler|haberler|haberler ne)[.!?]*", lambda m: {}),), hint=r"haber|gundem|manset"))

    async def view(d):
        if live.allowed():
            app.spawn(live.refresh())
        return live.view()

    async def set_(d):
        if "city" in d:
            await set_city(str(d["city"]))
        if "demo" in d:
            live.demo = bool(d["demo"])
            live.save()
        if "on" in d:
            await live.enable(bool(d["on"]))
        await live.refresh(force=bool(d.get("force")) or "on" in d)
        return live.view()
    app.command("live.view", view)
    app.command("live.set", set_)
