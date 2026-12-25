"""Dünya + Tanrı'nın Gözü: tek haritada işaretler, kişilerin yerleri, canlı olaylar ve bölge taraması.

Yer adları pakettedir (Natural Earth); aramak için internet gerekmez. Canlı akışlar yalnızca kullanıcı isteyince ve onayla çekilir.
"""
from __future__ import annotations

import json
import math
import re
import time
import uuid
from pathlib import Path

import httpx

from ..core import consent
from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError

FEEDS = {
    "usgs": ("Depremler", "deprem", "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson", "ABD Jeoloji Kurumu (USGS), son 24 saat, 2,5 ve üzeri"),
    "eonet": ("Doğa olayları", "olay", "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=200", "NASA EONET, süren yangın, fırtına, yanardağ"),
}
FRESH = 600


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Büyük daire uzaklığı."""
    p, q = math.radians(a[0]), math.radians(b[0])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def valid(lat: float, lon: float) -> tuple[float, float]:
    lat, lon = float(lat), float(lon)
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("geçersiz konum")
    return round(lat, 4), round(lon, 4)


class Gazetteer:
    def __init__(self, path: Path):
        d = json.loads(path.read_text(encoding="utf-8"))
        self.places = [{"name": n, "country": c, "lat": la, "lon": lo, "pop": p} for n, _, c, la, lo, p in d["places"]]
        self._by: dict[str, dict] = {}
        for p, raw in zip(self.places, d["places"]):               # nüfusa göre sıralı: aynı adın büyüğü kazanır
            for k in {fold(raw[0]), fold(raw[1])}:
                self._by.setdefault(k, p)
        for n, la, lo in d["countries"]:
            self._by.setdefault(fold(n), {"name": n, "country": n, "lat": la, "lon": lo, "pop": 0})

    def find(self, text: str) -> dict | None:
        """'İzmir'de', 'izmire', 'Ankara çevresi' -> yer. Ek atarken en çok 4 harf kısaltır."""
        t = re.sub(r"['’]\w+", "", text.strip())
        t = re.sub(r"\s+", " ", fold(t)).strip(" .,!?")
        for cut in range(5):
            w = t[: len(t) - cut]
            if len(w) < 3:
                break
            if w in self._by:
                return self._by[w]
        return None

    def mentioned(self, text: str, limit: int = 8) -> list[dict]:
        """Metinde büyük harfle geçen yer adları."""
        out: dict[str, dict] = {}
        for m in re.finditer(r"\b[A-ZÇĞİÖŞÜ][\wçğıöşü]+(?: [A-ZÇĞİÖŞÜ][\wçğıöşü]+)?", text):
            for w in ([m[0]] if fold(m[0]) in self._by else m[0].split()):      # "New York" tek yer, "İzmir Ankara" iki yer
                if (p := self._by.get(fold(w))) and len(w) > 3:
                    out[p["name"]] = p
        return list(out.values())[:limit]

    def near(self, lat: float, lon: float) -> dict:
        p = min(self.places, key=lambda p: km((lat, lon), (p["lat"], p["lon"])))
        return {**p, "km": round(km((lat, lon), (p["lat"], p["lon"])))}


def parse(source: str, d: dict) -> list[dict]:
    """Dış veri: yalnızca beklenen alanlar, beklenen türlerde alınır."""
    out = []
    for f in d.get("features" if source == "usgs" else "events", [])[:1000]:
        try:
            if source == "usgs":
                lon, lat, depth = (f["geometry"]["coordinates"] + [0])[:3]
                p = f["properties"]
                item = {"name": str(p.get("place") or "Deprem")[:120], "mag": round(float(p["mag"]), 1), "ts": p["time"] / 1000,
                        "detail": f"büyüklük {float(p['mag']):.1f}, derinlik {float(depth):.0f} km"}
            else:
                g = f["geometry"][-1]
                lon, lat = g["coordinates"] if g["type"] == "Point" else g["coordinates"][0][0]
                item = {"name": str(f["title"])[:120], "ts": None, "detail": ", ".join(str(c.get("title", "")) for c in f.get("categories", []))[:80] + " · " + str(g.get("date", ""))[:10]}
            lat, lon = valid(lat, lon)
            out.append({"id": f"{source}:{f['id']}", "lat": lat, "lon": lon, "layer": FEEDS[source][1], **item})
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return out


class World:
    def __init__(self, app):
        self.app, self.geo = app, Gazetteer(Path(__file__).resolve().parents[1] / "ui" / "data" / "world.json")
        self._path = app.cfg.data / "world.json"
        raw = read_json(self._path, {})
        self.marks: list[dict] = [m for m in (raw.get("marks", []) if isinstance(raw, dict) else [])
                                  if isinstance(m, dict) and {"id", "name", "lat", "lon", "layer"} <= m.keys()]
        self.feeds: dict[str, tuple[float, list[dict]]] = {}

    def view(self) -> dict:
        people = getattr(self.app, "people", None)
        return {"marks": self.marks, "people": people.located(self.geo) if people else [],
                "feeds": {k: {"label": v[0], "layer": v[1], "about": v[3], "ts": self.feeds.get(k, (None,))[0], "items": self.feeds.get(k, (0, []))[1]} for k, v in FEEDS.items()}}

    def all(self) -> list[dict]:
        v = self.view()
        return v["marks"] + v["people"] + [i for f in v["feeds"].values() for i in f["items"]]

    def add(self, name: str, lat: float, lon: float, note: str = "", layer: str = "isaret") -> dict:
        lat, lon = valid(lat, lon)
        m = {"id": uuid.uuid4().hex[:10], "name": name.strip()[:80] or "İşaret", "lat": lat, "lon": lon, "note": note[:500], "layer": layer, "ts": time.time()}
        self.marks.append(m)
        self._save()
        return m

    def remove(self, mid: str) -> None:
        self.marks = [m for m in self.marks if m["id"] != mid]
        self._save()

    def _save(self) -> None:
        write_json(self._path, {"marks": self.marks})
        self.app.bus.publish("world.changed", {"what": "marks"}, src="world")

    def scan(self, lat: float, lon: float, radius: float) -> dict:
        """Bölgede bildiğimiz her şey, yakından uzağa. Bilinmeyeni uydurmaz: hangi katmanların boş olduğunu söyler."""
        at, r = valid(lat, lon), max(5, min(20000, float(radius)))
        hits = sorted(({**i, "km": round(km(at, (i["lat"], i["lon"])))} for i in self.all()), key=lambda i: i["km"])
        hits = [h for h in hits if h["km"] <= r]
        cities = sorted((p for p in self.geo.places if km(at, (p["lat"], p["lon"])) <= r), key=lambda p: -p["pop"])[:5]
        return {"lat": at[0], "lon": at[1], "radius": r, "near": self.geo.near(*at), "hits": hits[:100], "cities": cities,
                "missing": [FEEDS[k][0] for k in FEEDS if k not in self.feeds]}

    async def feed(self, source: str) -> dict:
        label, _, url, about = FEEDS[source]
        if source in self.feeds and time.time() - self.feeds[source][0] < FRESH:
            return self.view()
        ticket = await consent.ask(self.app, source, {"query"}, f"{label} yüklensin mi?", f"{about}.")
        try:
            async with self.app.egress.open(Request(source, url, method="GET"), {"query"}, timeout=15, ticket=ticket) as r:
                if r.status_code != 200:
                    raise ValueError(f"{label} alınamadı (HTTP {r.status_code})")
                self.feeds[source] = (time.time(), parse(source, json.loads(await r.aread())))
        except httpx.HTTPError as e:
            raise ValueError(f"{label} alınamadı ({type(e).__name__})") from None
        self.app.bus.publish("world.changed", {"what": source}, src="world")
        return self.view()


def register(app) -> None:
    w = app.world = World(app)

    def place(yer: str) -> dict:
        if not (p := w.geo.find(yer)):
            raise ToolError(f"“{yer}” haritamda yok")
        return p

    def show(yer: str = "") -> str:
        p = place(yer) if yer else None
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "dunya", "arg": p}, src="world")
        return f"{p['name']}, {p['country']} haritada." if p else "Haritayı açtım."

    def mark(yer: str, not_: str = "") -> str:
        p = place(yer)
        w.add(p["name"], p["lat"], p["lon"], not_)
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "dunya", "arg": p}, src="world")
        return f"{p['name']} işaretlendi."

    def scan(yer: str, km_: float = 300) -> str:
        p = place(yer)
        s = w.scan(p["lat"], p["lon"], km_)
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "dunya", "arg": {**p, "scan": s["radius"]}}, src="world")
        lines = [f"- {h['name']}, {h['km']} km" + (f" ({h['detail']})" if h.get("detail") else "") for h in s["hits"][:8]]
        out = f"{p['name']} çevresinde {s['radius']:.0f} km içinde {len(s['hits'])} kayıt var." + ("\n" + "\n".join(lines) if lines else "")
        return out + (f"\nYüklenmemiş katmanlar: {', '.join(s['missing'])}." if s["missing"] else "")

    yer = {"yer": ("string", "Şehir ya da ülke adı")}
    app.tools.add(
        Tool("haritada_goster", "Dünya haritasında bir yeri gösterir", show, None, yer, (),
             ((r"(?:dünyayı|haritayı|dünya haritasını) (?:aç|göster)[.!?]*", lambda m: {}),
              (r"(?:haritada|dünyada) (.+?)(?:['’]\w+)? (?:göster|bul)[.!?]*", lambda m: {"yer": m[1]})), hint=r"harita|dunya|nerede|konum"),
        Tool("isaret_koy", "Haritaya kalıcı işaret koyar", mark, "world.write", {**yer, "not_": ("string", "Kısa not")}, ("yer",),
             ((r"(.+?)(?:['’]\w+) işaret koy\s*(?:[:,]\s*(.+))?", lambda m: {"yer": m[1], "not_": m[2] or ""}),), hint=r"isaret|harita"),
        Tool("bolge_tara", "Bir yerin çevresindeki işaret, kişi ve olayları listeler", scan, None, {**yer, "km_": ("number", "Yarıçap (km)")}, ("yer",),
             ((r"(.+?)(?:['’]\w+)? (?:çevresini|etrafını|bölgesini) tara[.!?]*", lambda m: {"yer": m[1]}),), hint=r"tara|cevre|deprem|yangin|olay",
             yields=frozenset({"chat", "archive", "contact"})))

    async def view(d):
        return w.view()

    async def add(d):
        return w.add(str(d.get("name", "")), d["lat"], d["lon"], str(d.get("note", "")))

    async def remove(d):
        if await app.perms.allow("memory.delete", "user", f"İşaret silinecek: {str(d.get('name', ''))[:80]}"):
            w.remove(str(d["id"]))

    async def find(d):
        return w.geo.find(str(d["q"]))

    async def do_scan(d):
        return w.scan(d["lat"], d["lon"], d.get("km", 300))

    async def feed(d):
        if d["source"] not in FEEDS:
            raise ValueError("bilinmeyen akış")
        try:
            return await w.feed(d["source"])
        except PrivacyBlocked as e:
            raise ValueError(f"Yüklenmedi: {e.reason}") from None
    for n, f in (("view", view), ("add", add), ("remove", remove), ("find", find), ("scan", do_scan), ("feed", feed)):
        app.command(f"world.{n}", f)
