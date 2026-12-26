"""Alışveriş: istenen parçaları mağazalarda arar, fiyatları karşılaştırır, seçtiğini o mağazanın sepetine koyar ve listeyi saklar.

Her şey GAMM'ın ayrı "Alışveriş" penceresinde olur; girişi orada sen yaparsın, sepet o oturumda durur. Yalnızca "Sepete ekle" düğmesine
basılır: satın alma, ödeme, adres ve kart adımlarına hiç dokunulmaz. Doğrulama ekranı çıkarsa pencere sana gösterilir, GAMM aşmaya çalışmaz.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from pathlib import Path
from urllib.parse import quote

from ..brain.brain import NoRoute, find_json
from ..brain.providers import ProviderError
from ..core import consent
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool
from .magazalar import GROUPS, SHOPS, parse, rank, shop_of, suggest

log = logging.getLogger("gamm.alisveris")
JS = Path(__file__).with_name("magaza.js").read_text(encoding="utf-8")
CLS = {"account", "query"}


class Shopping:
    def __init__(self, app):
        self.app, self.path = app, app.cfg.data / "alisveris.json"
        raw = read_json(self.path, {})
        raw = raw if isinstance(raw, dict) else {}
        self.lists = [x for x in raw.get("lists", []) if isinstance(x, dict) and {"id", "name", "items", "shops"} <= x.keys()]
        self.carts = {k: v for k, v in (raw.get("carts") or {}).items() if k in SHOPS and isinstance(v, str) and shop_of(v) == k}
        self.win, self.lock, self.status, self.task = None, asyncio.Lock(), {}, None
        self.pace, self.prepare, self.skip = 1.0, None, {}       # skip: bu oturumda bizi içeri almayan mağazalar

    def save(self) -> None:
        write_json(self.path, {"lists": self.lists[-60:], "carts": self.carts})
        self.tell()

    def tell(self, **status) -> None:
        self.status = status
        self.app.bus.publish("shop.changed", {"status": status}, src="alisveris")

    def view(self) -> dict:
        return {"lists": self.lists[::-1], "status": self.status, "busy": bool(self.task and not self.task.done()),
                "shops": [{"id": k, "label": s[0], "group": GROUPS[s[3]], "cart": bool(s[2]), "why": self.skip.get(k, "")} for k, s in SHOPS.items()]}

    def get(self, lid: str) -> dict:
        l = next((x for x in self.lists if x["id"] == lid), None)
        if not l:
            raise ValueError("Bu liste silinmiş.")
        return l

    # ---- pencere ----
    async def js(self, call: str):
        return await self.win.js(f"({JS}).{call}")

    async def _open(self, url: str) -> None:
        await consent.ask(self.app, "alisveris", CLS, "Alışveriş sitelerinde aransın mı?", "GAMM'ın ayrı Alışveriş penceresi seçtiğin mağazaları açar ve aradığın sözü yazar. Girişi istersen o pencerede sen yaparsın; şifreni GAMM görmez. "
                          "Bazı siteler otomatik gezinmeyi istemez: doğrulama sorabilir ya da geçici olarak engelleyebilir. Satın alma ve ödeme adımına dokunulmaz.", once=False)
        self.app.gate.check("alisveris", CLS, url, b"")
        if self.win is None:
            get = self.app.cfg.get
            self.win = await self.app.egress.window("alisveris", url, CLS, self.app.cfg.data / "hesaplar" / "alisveris", self._gone, path=get("GAMM_TARAYICI"), hidden=get("GAMM_TARAYICI_GIZLI") == "1", prepare=self.prepare, quiet=True)
        else:
            await self.win.go(url)

    def _gone(self) -> None:
        self.win = None

    async def close(self) -> None:
        w, self.win = self.win, None
        if w:
            try:
                await asyncio.wait_for(w.close(), 10)
            except Exception as e:
                log.info("alışveriş penceresi kapanırken: %r", e)

    async def visit(self, k: str, url: str, ready: str, wait: float = 9.0):
        """Sayfayı açar, ready doğru olana kadar bekler. Doğrulama ekranında pencereyi kullanıcıya gösterir."""
        try:
            await self._open(url)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        except ValueError:
            raise
        except Exception as e:
            log.info("%s açılamadı: %r", k, e)
            raise ValueError("sayfa açılamadı") from None
        end, asked, got = time.monotonic() + wait * self.pace, False, None
        while time.monotonic() < end:
            await asyncio.sleep(.6 * self.pace)
            try:
                if not await self.js("ready()"):
                    continue
                if wall := await self.js("wall()"):
                    if wall == "engel":
                        raise ValueError("site erişimi engelledi")
                    if not asked:
                        asked, end = True, time.monotonic() + 120 * self.pace
                        self.tell(text=f"{SHOPS[k][0]} doğrulama istiyor. Açılan pencerede sen geç, ben beklerim.", shop=k, wall=True)
                        await self.win.show()
                    continue
                if asked:
                    asked, end = False, time.monotonic() + wait * self.pace
                if got := await self.js(ready):
                    return got
            except ValueError:
                raise
            except Exception as e:                               # sayfa o an değişiyor
                log.debug("%s okunamadı: %r", k, e)
                if self.win is None:
                    raise ValueError("Alışveriş penceresi kapatıldı.") from None
        if asked:
            raise ValueError("doğrulama geçilmedi")
        return got

    # ---- ara ----
    async def find(self, lid: str, only: str | None = None) -> None:
        l = self.get(lid)
        async with self.lock:
            todo = [(i, k) for k in l["shops"] if k not in self.skip for i in l["items"] if (only is None or i["id"] == only)]
            fresh: dict[str, list] = {}
            for n, (i, k) in enumerate(todo):
                if l not in self.lists:
                    break
                if k in self.skip:
                    continue
                self.tell(text=f"{SHOPS[k][0]}: {i['q']}", shop=k, done=n, total=len(todo), list=lid)
                try:
                    got = await self.visit(k, SHOPS[k][1].format(quote(i["q"])), "list()") or []
                except ValueError as e:
                    self.skip[k] = str(e)
                    if "Açılmadı" in str(e):
                        raise
                    continue
                fresh.setdefault(i["id"], []).extend({"shop": k, "name": str(x["name"])[:200], "price": float(x["price"]), "url": x["url"], "image": x["image"] if str(x["image"]).startswith("https://") else "", "stock": x["stock"] is True}
                                                     for x in got[:40] if isinstance(x, dict) and shop_of(str(x.get("url"))) == k and x.get("price"))
                i["found"] = rank(i["q"], fresh[i["id"]])[:30]
                i["at"] = time.time()
                self.save()
            for i in l["items"]:
                if i["id"] in fresh:
                    i["best"] = await self._best(i)
            self.save()
            self.tell()

    async def _best(self, i: dict) -> str | None:
        """Aranan ürünün ta kendisi olan en ucuz seçenek. Model zaten izinliyse ona sordurulur, değilse sıralama yeter."""
        ok = [x for x in i["found"] if x["stock"] and SHOPS[x["shop"]][2]]
        if not ok:
            return None
        granted = any({"chat"} <= self.app.gate.granted(d) for d in ("groq", "gemini")) or any(p["id"] == "ollama" and not p["problem"] for p in self.app.brain.status()["providers"])
        if granted and len(ok) > 1:
            rows = "\n".join(f"{n}. {x['name']} — {x['price']:g} TL" for n, x in enumerate(ok[:20]))
            try:
                j = find_json(await self.app.brain.ask(f"Kullanıcı şunu almak istiyor: “{i['q']}”. Aşağıdakilerden hangileri tam olarak bu ürün? Aksesuarı, yedek parçayı, başka modeli ve seti (istenmediyse) alma. "
                                                       f"Yalnızca JSON: {{\"uygun\":[numaralar]}}\n{rows}", needs={"chat"}, only=True, max_tokens=300))
                fit = [ok[int(n)] for n in (j or {}).get("uygun", []) if str(n).isdigit() and int(n) < min(20, len(ok))]
                if fit:
                    return min(fit, key=lambda x: x["price"])["url"]
            except (NoRoute, ProviderError, ValueError, TypeError, AttributeError) as e:
                log.info("ürün seçimi modelsiz: %r", e)
        return next((x["url"] for x in ok if not x["side"]), ok[0]["url"])

    # ---- sepet ----
    async def add(self, lid: str, iid: str, url: str, price_ok: bool = False) -> dict:
        l = self.get(lid)
        i = next((x for x in l["items"] if x["id"] == iid), None)
        x = next((x for x in (i or {}).get("found", []) if x["url"] == url), None)
        if not x or not SHOPS[x["shop"]][2]:
            raise ValueError("Bu ürün sepete eklenemez; sayfasını açabilirsin.")
        k, label = x["shop"], SHOPS[x["shop"]][0]
        async with self.lock:
            try:
                self.tell(text=f"{label} sepetine ekleniyor: {x['name'][:60]}", shop=k, list=lid)
                p = await self.visit(k, url, "product()")
                if p and not p["button"]:
                    await asyncio.sleep(2 * self.pace)
                    p = await self.js("product()")
                if not p or not p["button"]:
                    await self.win.show()
                    raise ValueError(f"{label} sayfasında “Sepete ekle” düğmesini bulamadım; tükenmiş ya da önce seçenek seçmek gerekiyor olabilir. Pencereyi açtım.")
                if p["price"] and p["price"] > x["price"] * 1.02 and not price_ok:
                    x["price"] = p["price"]
                    self.save()
                    return {"ok": False, "price": p["price"], "why": f"Fiyat değişmiş: {p['price']:.2f} TL".replace(".", ",")}
                if await self.js("cookies() !== null"):
                    await self.win.click(f"({JS}).cookies()")
                    await asyncio.sleep(.5 * self.pace)
                if not await self.win.click(f"({JS}).button()"):
                    raise ValueError("Düğmeye basamadım.")
                seen = False
                for _ in range(12):
                    await asyncio.sleep(.5 * self.pace)
                    try:
                        if seen := await self.js("added()"):
                            break
                    except Exception:                            # sepete yönleniyor
                        pass
                words = [w for w in re.findall(r"\w+", p["name"] or x["name"]) if len(w) > 2][:7]
                sure = await self.visit(k, self.carts.get(k) or SHOPS[k][2], f"inCart({json.dumps(words)})", 8)
                i["added"] = [*(i.get("added") or []), {"shop": k, "name": x["name"], "price": p["price"] or x["price"], "url": url, "at": time.time(), "sure": bool(sure)}][-10:]
                self.save()
                if not sure and not seen:
                    await self.win.show()
                    return {"ok": True, "sure": False, "why": f"{label} sepetine eklemeyi denedim ama göremedim; pencereden bakar mısın?"}
                return {"ok": True, "sure": bool(sure), "why": f"{label} sepetine eklendi." + (f" {i['n']} adet için sepette sayıyı artır." if i["n"] > 1 else "")}
            finally:
                self.tell()

    async def cart(self, k: str) -> None:
        if k not in SHOPS or not SHOPS[k][2]:
            raise ValueError("Bu mağazanın sepeti yok.")
        try:
            await self._open(self.carts.get(k) or SHOPS[k][2])
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        await self.win.show()

    async def page(self, url: str) -> None:
        if not shop_of(url):
            raise ValueError("Bu adres listedeki mağazalardan değil.")
        try:
            await self._open(url)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        await self.win.show()


def register(app) -> None:
    s = app.shopping = Shopping(app)
    app.stops.append(s.close)

    async def on_privacy(ev):
        if s.win and not CLS <= app.gate.granted("alisveris"):
            await s.close()

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="alisveris")
    app.starts.append(boot)

    def create(items: list[dict], name: str = "", shops: list[str] | None = None) -> dict:
        if not items:
            raise ValueError("Ne lazım? Örneğin: arduino uno, hc-sr04, 2 tane servo motor.")
        l = {"id": uuid.uuid4().hex[:8], "name": (name or items[0]["q"] + (f" ve {len(items) - 1} parça daha" if len(items) > 1 else ""))[:80], "at": time.time(),
             "shops": [k for k in (shops or []) if k in SHOPS] or suggest([i["q"] for i in items]), "items": [{"id": uuid.uuid4().hex[:8], **i, "found": [], "best": None, "added": []} for i in items]}
        s.lists.append(l)
        s.save()
        return l

    async def run(lid: str, only: str | None = None) -> None:
        try:
            await s.find(lid, only)
        except ValueError as e:
            s.tell(text=str(e), error=True)
        except Exception as e:
            log.exception("alışveriş araması")
            s.tell(text=f"Arama yarıda kaldı ({type(e).__name__}).", error=True)

    def start(lid: str, only: str | None = None) -> None:
        if s.task and not s.task.done():
            raise ValueError("Önceki arama sürüyor; bitmesini bekle ya da durdur.")
        s.skip = {}
        s.task = app.spawn(run(lid, only))

    async def view(d):
        return s.view()

    async def new(d):
        l = create(parse(str(d.get("text", ""))[:3000]), str(d.get("name", "")), d.get("shops"))
        start(l["id"])
        return l["id"]

    async def again(d):
        l = s.get(str(d["id"]))
        if isinstance(d.get("shops"), list):
            l["shops"] = [k for k in d["shops"] if k in SHOPS] or l["shops"]
            s.save()
        start(l["id"], d.get("item"))

    async def halt(d):
        if s.task:
            s.task.cancel()
        s.tell()

    async def remove(d):
        l = s.get(str(d["id"]))
        if d.get("item"):
            l["items"] = [i for i in l["items"] if i["id"] != d["item"]]
        if not d.get("item") or not l["items"]:
            s.lists.remove(l)
        s.save()

    async def rename(d):
        s.get(str(d["id"]))["name"] = " ".join(str(d["name"]).split())[:80] or "Liste"
        s.save()

    async def add(d):
        if s.task and not s.task.done():
            raise ValueError("Arama bitince ekleyebilirim.")
        return await s.add(str(d["id"]), str(d["item"]), str(d["url"]), d.get("price_ok") is True)

    async def cart(d):
        await s.cart(str(d["shop"]))

    async def page(d):
        await s.page(str(d["url"]))
    for n, f in (("view", view), ("new", new), ("again", again), ("halt", halt), ("remove", remove), ("rename", rename), ("add", add), ("cart", cart), ("page", page)):
        app.command(f"shop.{n}", f)

    def show(arg=None) -> None:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "sepet", "arg": arg}, src="alisveris")

    def want(ne: str) -> str:
        items = parse(ne)
        l = create(items)
        start(l["id"])
        show({"id": l["id"]})
        return f"{len(items)} parçayı {len(l['shops'])} mağazada arıyorum; fiyatları ekrana diziyorum." if len(items) > 1 else f"“{items[0]['q']}” için {len(l['shops'])} mağazaya bakıyorum, en ucuzunu göstereceğim."

    def carts(magaza: str = "") -> str:
        k = next((k for k, v in SHOPS.items() if magaza and fold(v[0]).startswith(fold(magaza)[:5])), None)
        if k and SHOPS[k][2]:
            app.spawn(_quiet(s.cart(k)))
            return f"{SHOPS[k][0]} sepetini açıyorum."
        show()
        return "Alışveriş listelerini açtım."

    async def _quiet(c) -> None:
        try:
            await c
        except ValueError as e:
            app.assistant.say(str(e))
    end = r"(?:ar mısın|sana|ur musun)?[.!?]*"
    app.tools.add(
        Tool("alisveris_ara", "Kullanıcının almak istediği ürünleri Türk mağazalarında arar, fiyatlarını karşılaştırır ve listeyi saklar", want, "pc.app", {"ne": ("string", "Ürünler, virgülle ayrılmış; adet yazılabilir")}, ("ne",),
             ((r"(?:bana |benim için )?(?:internetten )?(.{3,300}?)(?:['’](?:y?[ıiuü]|n[ıiuü]))? (?:satın )?almak istiyorum(?:[,. ]+(?:en ucuz(?:unu|u)?(?: bul| hangisi)?|fiyat(?:ına|larına) bak|sepete ekle).*)?[.!?]*", lambda m: {"ne": m[1]} if not re.search(r"\b(?:randevu|bilgi|not|haber|cevap|nefes|izin|karar)\b", fold(m[1])) else None),
              (r"(.{3,300}?)(?:['’](?:n[ıiuü]n|[ıiuü]n))? en ucuz(?:unu|u) (?:bul|ara|hangisi|nerede)" + end, lambda m: {"ne": m[1]}),
              (r"(?:.{0,40}?proje(?:m|si|miz)? için |alışveriş listesi\s*[:,]?\s*)(?:şunlar lazım\s*[:,]?\s*)?(.{3,600}?)(?: lazım| gerekiyor| gerek| al)?[.!?]*", lambda m: {"ne": m[1]} if re.search(r"lazım|gerek|alışveriş listesi| al\b", m[0], re.I) else None),
              (r"(?:sepet oluştur|sepet hazırla|şunları al|alışveriş)\s*[:,]\s*(.+)", lambda m: {"ne": m[1]})), hint=r"satin al|almak istiyorum|en ucuz|sepet|fiyat karsilastir|alisveris"),
        Tool("sepetler", "Kayıtlı alışveriş listelerini ya da bir mağazanın sepetini açar", carts, "pc.app", {"magaza": ("string", "Mağaza adı; boşsa bütün listeler")}, (),
             ((r"(?:alışveriş listelerim(?:i)?|sepetlerim(?:i)?|sepetleri|sepeti|sepetimi)(?: aç| göster)?" + end, lambda m: {}), (r"(\w[\w .]{1,20}?) sepeti(?:mi|ni)? (?:aç|göster)" + end, lambda m: {"magaza": m[1]})), hint=r"sepet|alisveris listesi"))
