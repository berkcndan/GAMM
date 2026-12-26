"""Kişi kartları. Ham mesaj SAKLANMAZ: yalnızca sayılar (kaç mesaj, hangi saat), sık konular ve kullanıcının notu.

Her satır etiketlidir: veri (sayıldı) · cikarim (veriden tahmin) · kullanici (sen yazdın).
"""
from __future__ import annotations

import difflib
import re
import statistics
import time
from collections import Counter

from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import _STOP, fold
from ..core.tools import Tool, ToolError
from .bag import lines as bond_lines
from .karakter import lines

_COMMON = _STOP | set("""evet hayir tamam simdi sonra once kadar bence aynen peki belki olur oldu olsun olarak degil degilmi falan filan
    yani zaten iste biraz bugun yarin dun orada burada neden niye kim nerede nasilsin iyiyim selam merhaba tesekkur ederim gunaydin
    diye herkes hepsi bana sana onu bunu sunu bizim sizin seni sey seyi gelen giden gidiyor geliyor yapiyor ediyor https http www com
    medya dahil edilmedi mesaj silindi goruntu ses belge arama image omitted video audio sticker""".split())


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[^\W\d_]{4,}", text.replace("İ", "i").replace("I", "ı").lower()) if fold(w) not in _COMMON]


class People:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "people.json"
        raw = read_json(self._path, {})
        self.cards: dict[str, dict] = {k: c for k, c in raw.items() if isinstance(c, dict) and {"name", "count", "source"} <= c.keys()} if isinstance(raw, dict) else {}

    def add(self, source: str, uid: str, name: str, text: str, ts: float, *, save: bool = True) -> None:
        c = self.cards[self.ensure(source, uid, name, ts)]
        c["name"], c["count"], c["chars"] = name[:60], c["count"] + 1, c["chars"] + len(text)
        c["first"], c["last"] = min(c["first"], ts), max(c["last"], ts)
        c["hours"][time.localtime(ts).tm_hour] += 1
        t = Counter(c["topics"])
        t.update(set(words(text)))
        c["topics"] = dict(t.most_common(60))
        world = getattr(self.app, "world", None)
        for p in world.geo.mentioned(text, 3) if world else []:
            c["places"][p["name"]] = c["places"].get(p["name"], 0) + 1
        if save:
            self.save()

    def ensure(self, source: str, uid: str, name: str, ts: float | None = None) -> str:
        ts, key = ts or time.time(), f"{source}:{uid}"
        self.cards.setdefault(key, {"name": name[:60], "source": source, "count": 0, "chars": 0, "first": ts, "last": ts, "hours": [0] * 24,
                                    "topics": {}, "places": {}, "reply": [], "note": "", "place": ""})
        return key

    # ---- aynı kişinin ayrı hesapları ----
    def root(self, key: str) -> str:
        r = self.cards.get(key, {}).get("of")
        return r if r in self.cards else key

    def group(self, key: str) -> list[str]:
        """Aynı kişinin bütün hesapları, ana kart başta."""
        r = self.root(key)
        return [r, *(k for k, c in self.cards.items() if c.get("of") == r and k != r)]

    def merge(self, a: str, b: str) -> str:
        """İki kartı tek kişi sayar; hiçbiri silinmez, istenince ayrılır. Ana kart WhatsApp'taki (rehberde senin verdiğin ad), yoksa daha çok mesajı okunan."""
        if a not in self.cards or b not in self.cards:
            raise ValueError("Bu kişilerden biri artık yok.")
        ga, gb = self.group(a), self.group(b)
        if ga[0] == gb[0]:
            raise ValueError("Bunlar zaten tek kişi.")
        if len(ga) + len(gb) > 6:
            raise ValueError("Bir kişide en çok 6 hesap olabilir.")
        heft = lambda k: (self.cards[k]["source"] == "whatsapp" and bool(self.cards[k].get("character")), (self.cards[k].get("character") or {}).get("from", 0) + self.cards[k]["count"] / 1000)
        top = max((ga[0], gb[0]), key=heft)
        for k in (*ga, *gb):
            self._solo(k)
            self.cards[k].pop("of", None) if k == top else self.cards[k].update(of=top)
        self.save()
        return top

    def split(self, key: str) -> None:
        g = self.group(key)
        if len(g) < 2:
            raise ValueError("Bu kişinin tek hesabı var.")
        for k in g:
            self._solo(k)
        if key == g[0]:                                          # ana hesap ayrılıyor: kalanlar kendi aralarında birleşik kalır
            rest = g[1:]
            self.cards[rest[0]].pop("of", None)
            for k in rest[1:]:
                self.cards[k]["of"] = rest[0]
        self.cards[key].pop("of", None)
        self.save()

    def _solo(self, k: str) -> None:
        """Ortak değerlendirme geçersizleşince kartın kendi değerlendirmesi geri gelir."""
        c = self.cards[k]
        c.pop("joint", None)
        for f, v in (c.pop("solo", None) or {}).items():
            c[f] = v
            if v is None:
                c.pop(f)

    def alike(self) -> tuple[str, str] | None:
        """Adı birbirine çok benzeyen, ayrı uygulamalardaki iki kart: birleştirmeyi önermek için. Kendiliğinden birleştirilmez."""
        flat = lambda s: re.sub(r"[^a-z]", "", fold(s))
        ks = [k for k, c in self.cards.items() if self.root(k) == k and c.get("bond")]
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                x, y = self.cards[a], self.cards[b]
                if {x["source"], y["source"]} != {"whatsapp", "instagram"} or b in x.get("differ", []) or a in y.get("differ", []):
                    continue
                n, m = flat(x["name"]), flat(y["name"])
                parts = [p for p in re.findall(r"[a-z]{3,}", fold(x["name"]))], [p for p in re.findall(r"[a-z]{3,}", fold(y["name"]))]
                if min(len(n), len(m)) >= 4 and (n == m or any(len(p) >= 2 and all(w in o for w in p) for p, o in ((parts[0], m), (parts[1], n))) or difflib.SequenceMatcher(None, n, m).ratio() > .84):
                    return a, b
        return None

    def reply(self, key: str, seconds: float) -> None:
        if c := self.cards.get(key):
            c["reply"] = (c["reply"] + [round(seconds)])[-200:]

    def save(self) -> None:
        write_json(self._path, self.cards)
        self.app.bus.publish("people.changed", {}, src="people")

    def drop(self, key: str | None = None, source: str | None = None) -> int:
        mine = set(self.group(key)) if key in self.cards else set()      # birleştirilmiş kişi bütün hesaplarıyla silinir
        gone = [k for k, c in self.cards.items() if k in mine or (source and c["source"] == source)]
        for k in {self.root(k) for k in gone}:
            self._solo(k)
        for k in gone:
            del self.cards[k]
        for k, c in self.cards.items():                          # ana kartı giden hesaplar: ilki yeni ana olur
            if c.get("of") and c["of"] not in self.cards:
                old = c.pop("of")
                for o in self.cards.values():
                    if o.get("of") == old:
                        o["of"] = k
        self.save()
        self._path.with_suffix(".json.bak").unlink(missing_ok=True)      # silinen kişi yedekte kalmasın
        return len(gone)

    def edit(self, key: str, note: str | None, place: str | None) -> None:
        c = self.cards[key]
        if note is not None:
            c["note"] = note.strip()[:500]
        if place is not None:
            c["place"] = place.strip()[:60]
        self.save()

    @staticmethod
    def line(c: dict) -> str:
        if not c["count"]:
            return "sohbeti incelendi"
        return f"{c['count']} mesaj, son: {time.strftime('%d.%m.%Y', time.localtime(c['last']))}"

    def facts(self, c: dict) -> list[dict]:
        days = max(1.0, (c["last"] - c["first"]) / 86400)
        out = [] if not c["count"] else [{"tag": "veri", "text": f"{c['count']} mesaj, ortalama {c['chars'] / c['count']:.0f} karakter"},
               {"tag": "veri", "text": f"{time.strftime('%d.%m.%Y', time.localtime(c['first']))} – {time.strftime('%d.%m.%Y', time.localtime(c['last']))}"}]
        if len(c["reply"]) >= 5:
            m = statistics.median(c["reply"]) / 60
            out.append({"tag": "veri", "text": f"Sana ortanca {m:.0f} dakikada dönmüş ({len(c['reply'])} cevap)" if m < 120 else f"Sana ortanca {m / 60:.1f} saatte dönmüş ({len(c['reply'])} cevap)".replace(".", ",", 1)})
        top = [w for w, n in sorted(c["topics"].items(), key=lambda x: -x[1]) if n >= 3][:6]
        if top:
            out.append({"tag": "veri", "text": "Sık geçen kelimeler: " + ", ".join(top)})
        if c["count"] >= 20:                                              # az veriden alışkanlık çıkarma
            parts = {"gece": range(0, 6), "sabah": range(6, 12), "öğleden sonra": range(12, 18), "akşam": range(18, 24)}
            best, share = max(((k, sum(c["hours"][h] for h in r) / c["count"]) for k, r in parts.items()), key=lambda x: x[1])
            if share >= .45:
                out.append({"tag": "cikarim", "text": f"Daha çok {best} yazıyor (%{share * 100:.0f})"})
            if days > 14 and time.time() - c["last"] > 5 * max(86400, days * 86400 / c["count"]):
                out.append({"tag": "cikarim", "text": "Her zamankinden uzun süredir yazmamış olabilir"})
        if c["places"]:
            out.append({"tag": "cikarim", "text": "Andığı yerler: " + ", ".join(sorted(c["places"], key=lambda p: -c["places"][p])[:4])})
        if c.get("character"):
            out += lines(c["character"])
        if c.get("bond"):
            out += bond_lines(c["bond"])
        if c["place"]:
            out.append({"tag": "kullanici", "text": f"Yeri: {c['place']}"})
        if c["note"]:
            out.append({"tag": "kullanici", "text": c["note"]})
        return out

    def view(self) -> list[dict]:
        def one(k: str, c: dict) -> dict:
            also = [self.cards[x] for x in self.group(k)[1:]]
            facts = self.facts(c) + [{**f, "text": f"{x['name']}: {f['text']}"} for x in also for f in self.facts({**x, "character": None, "bond": None} if c.get("joint") else x)]
            return {"key": k, "name": c["name"], "source": c["source"], "also": [{"name": x["name"], "source": x["source"]} for x in also], "note": c["note"], "place": c["place"], "last": max(x["last"] for x in (c, *also)), "facts": facts}
        return [one(k, c) for k, c in sorted(self.cards.items(), key=lambda x: -x[1]["last"]) if self.root(k) == k]

    def match(self, text: str) -> list[dict]:
        t = f" {fold(text)} "
        hit = [k for k, c in self.cards.items() if len(c["name"]) > 2 and re.search(rf"\b{re.escape(fold(c['name']))}", t)]
        return [self.cards[k] for k in dict.fromkeys(self.root(k) for k in hit)]

    def located(self, geo) -> list[dict]:
        """Haritaya yalnızca kullanıcının YAZDIĞI yer konur; anılan yerden konum uydurulmaz."""
        out = []
        for k, c in self.cards.items():
            if c["place"] and (p := geo.find(c["place"])):
                out.append({"id": f"kisi:{k}", "name": c["name"], "lat": p["lat"], "lon": p["lon"], "layer": "kisi", "detail": self.line(c)})
        return out


def register(app) -> None:
    p = app.people = People(app)

    async def card(ad: str) -> str:
        find = lambda: p.match(ad) or [x for x in p.cards.values() if fold(ad.strip()) in fold(x["name"])]
        c = find()
        if not any(x.get("character") for x in c) and getattr(app, "accounts", None) and "hazir" in app.accounts.state.values():
            try:                                                 # kart yoksa bağlı hesaptaki sohbetten çıkar
                r = await app.accounts.look(ad)
                c = [p.cards[r["key"]]] if r.get("key") else c
            except (ValueError, PrivacyBlocked) as e:
                if not c:
                    raise ToolError(str(e)) from None
        if not c:
            raise ToolError(f"“{ad}” için kartım yok. Önce Panel > Köprüler'den WhatsApp'ı bağla, sonra yeniden sor")
        tag = {"veri": "veri", "cikarim": "tahmin", "kullanici": "senin notun"}
        return "\n\n".join(f"**{x['name']}**\n" + "\n".join(f"- {f['text']} ({tag[f['tag']]})" for f in p.facts(x)) for x in c[:3])

    app.tools.add(Tool("kisi_karti", "Bir kişinin iletişim kartını (sayılar ve kullanıcının notu) getirir", card, None, {"ad": ("string", "Kişinin adı")}, ("ad",),
                       ((r"(.+?) (?:kişisinin )?kartını (?:aç|göster|getir)[.!?]*", lambda m: {"ad": re.sub(r"['’]\w+$", "", m[1])}),
                        (r"(?!whatsapp|instagram)(.+?) nasıl (?:biri|birisi|bir insan|bir tip)[.!?]*", lambda m: {"ad": re.sub(r"['’]\w+$", "", m[1])})),
                       hint=r"kisi|kim\b|arkadas|mesaj|yazmis|kart", yields=frozenset({"contact"})))

    async def view(d):
        return p.view()

    async def edit(d):
        p.edit(str(d["key"]), d.get("note"), d.get("place"))

    async def drop(d):
        if await app.perms.allow("memory.delete", "user", f"Kişi kartı silinecek: {str(d.get('name', ''))[:60]}"):
            return p.drop(str(d["key"]))
    for n, f in (("view", view), ("edit", edit), ("delete", drop)):
        app.command(f"people.{n}", f)
