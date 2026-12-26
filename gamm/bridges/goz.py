"""Analiz modu ve telefonun kamerası: GAMM görüşme sırasında etrafı görür, analiz kipinde nesneleri kutucukla gösterir.

Kutucuklar bilgisayardaki modelden gelir, görüntü başka yere gitmez. Nesnenin tam adı, ne işe yaradığı ya da "bu ne" sorusu için tek kare,
yalnızca "kamera karen" izni verdiğin modele gider. Kare diske yazılmaz. İnsanlar yalnızca "insan" diye işaretlenir, tanınmaya çalışılmaz.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import time

from ..brain.brain import NoRoute, find_json
from ..brain.providers import ProviderError
from ..core.text import fold
from ..core.tools import Tool, ToolError

log = logging.getLogger("gamm.goz")
AGIR = 7.0                                                       # sn: ayrıntı bundan uzun sürüyorsa bu bilgisayara ağırdır, kendiliğinden sorulmaz
NAME = """Bu, kullanıcının telefon kamerasından bir kare. Aşağıdaki kutularda (0-1 arası x,y,genişlik,yükseklik) nesneler var; her birinin ne olduğunu daha tam söyle.
Yalnızca JSON döndür: {"kutular":[{"i":numara,"ad":"kısa ve tam ad, okunuyorsa marka/model","bilgi":[["başlık","değer"]]}],"ayrica":["kutusu olmayan, belirgin en çok 5 nesne"]}
bilgi: o nesne için işe yarayan 2-4 kısa çift; başlık 1-2 kelime (Tür, Malzeme, İşlevi, Fiyatı, Dikkat, Bakım gibi), değer en çok 6 kelime. Fiyat Türkiye için kaba tahminse “yaklaşık” ile başlasın. Görmediğin ya da bilmediğin şeyi yazma.
Türkçe yaz. İnsanları tanımaya, yaşını, kimliğini, görünüşünü anlatmaya çalışma: ad "İnsan", bilgi [] olsun. Emin değilsen genel ad ver, uydurma.
"""
LOOK = """Bu, kullanıcının telefon kamerasından bir kare; şu an seninle sesli konuşuyor. Sorusu: “%s”
En çok 3 kısa cümleyle, konuşur gibi Türkçe cevap ver; liste ve simge kullanma. Yalnızca gördüğünü söyle, emin değilsen belirt. Fiyat sorulursa Türkiye için kaba tahmin ver ve tahmin olduğunu söyle. İnsanların kim olduğunu tahmin etme."""


def jpeg(d: dict) -> str:
    img = str(d.get("image", ""))
    if not img or len(img) > 3_000_000 or not base64.b64decode(img, validate=True).startswith(b"\xff\xd8"):
        raise ValueError("Görüntü okunamadı.")
    return img


def register(app) -> None:
    st = app.goz = {"cam": False, "pc": False, "scan": False, "job": None}

    def rest() -> None:
        """Kendiliğinden sorulan ayrıntıyı bırakır: kullanıcının sözü ve kapanan kamera onu beklemez."""
        if st["job"] and not st["job"].done():
            st["job"].cancel()
    calling = lambda: getattr(app, "webcall", None) is not None and app.webcall.state == "gorusme"
    tell = lambda **k: app.bus.publish("ui.command", k, src="goz")

    async def ready() -> None:
        """Nesne modeli yoksa bir kez sorar (telefonda da onaylanır), kurar ve bekler."""
        f = app.cfg.data / "models" / "nesne" / "nesne.tflite"
        if f.exists():
            return
        ans = await app.approvals.ask("Nesne tanıma indirilsin mi?", "Analiz için yaklaşık 20 MB'lık bir model bilgisayarına bir kez iner, sonra internetsiz çalışır. Hiçbir verin gitmez.", [("yes", "İndir"), ("deny", "Vazgeç")])
        if ans.choice != "yes":
            raise ValueError("Analiz için nesne tanıma gerekiyor; istersen sonra Panel > GAMM'dan kurabilirsin.")
        sub = app.bus.open("setup.progress", name="goz")
        try:
            await app.commands["setup.install"]({"part": "nesne"})
            while (ev := await asyncio.wait_for(sub.get(), 240)) and not (ev.data["part"] == "nesne" and ev.data["state"] in ("done", "error")):
                pass
        except asyncio.TimeoutError:
            pass
        finally:
            sub.close()
        if not f.exists():
            raise ValueError("Nesne tanımayı indiremedim, interneti denetler misin?")

    async def state(d):
        on = d.get("cam") is True
        if not on:
            rest()
        if d.get("yer") == "pc":
            st["pc"] = on
            return
        st["cam"] = on
        st["scan"] = st["scan"] and on

    async def scan(d):
        on = d.get("on") is True
        if on:
            await ready()
        else:
            rest()
        if d.get("yer") == "pc":
            tell(name="pc.scan", on=on)
            return
        st["scan"] = on
        tell(name="phone.scan", on=on)

    async def name(d):
        img = jpeg(d)
        boxes = [{"i": int(b["i"]), "ad": str(b["ad"])[:40], **{k: round(min(1.0, max(0.0, float(b[k]))), 3) for k in "xywh"}} for b in list(d.get("boxes") or [])[:8]]
        rows = "\n".join(f"{b['i']}: {b['ad']} ({b['x']},{b['y']},{b['w']},{b['h']})" for b in boxes)
        if st["job"] and not st["job"].done():                   # biri sürerken ikincisi sıraya girmez
            return {"names": {}, "also": [], "again": True}
        info: dict = {}
        job = st["job"] = asyncio.ensure_future(app.brain.ask(f"{NAME}\nKutular:\n{rows}", needs={"camera"}, only=True, images=[img], max_tokens=1400, info=info))
        started = time.monotonic()
        try:
            await asyncio.wait({job}, timeout=60)
            if not job.done() or (job.cancelled() and time.monotonic() - started > AGIR):
                job.cancel()
                return {"names": {}, "also": [], "heavy": True}
            if job.cancelled():
                return {"names": {}, "also": [], "again": True}
            j = find_json(job.result())
        except NoRoute as e:
            raise ValueError("Ayrıntı verecek model yok: " + "; ".join(t["why"] for t in e.trace)) from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        j, ids, out = j if isinstance(j, dict) else {}, {b["i"]: b["ad"] for b in boxes}, {}
        clip = lambda v, n: " ".join(str(v or "").split())[:n]
        for b in j.get("kutular") if isinstance(j.get("kutular"), list) else []:
            if isinstance(b, dict) and str(b.get("i", "")).isdigit() and int(b["i"]) in ids and clip(b.get("ad"), 44):
                human = fold(ids[int(b["i"])]) == "insan"        # modelden ne gelirse gelsin insan yalnızca "İnsan"dır
                rows = [] if human else [[k, v] for p in (b.get("bilgi") if isinstance(b.get("bilgi"), list) else [])[:4]
                                         if isinstance(p, list) and len(p) == 2 and (k := clip(p[0], 18)) and (v := clip(p[1], 60))]
                # "not": bir önceki telefon uygulaması tek satır gösterir
                out[int(b["i"])] = {"ad": "İnsan" if human else clip(b["ad"], 44), "bilgi": rows, "not": next((v for k, v in rows if "fiyat" in fold(k)), rows[0][1] if rows else "")}
        return {"names": out, "also": [t for x in (j.get("ayrica") if isinstance(j.get("ayrica"), list) else [])[:5] if (t := clip(x, 30))], "heavy": info.get("provider") == "ollama" and time.monotonic() - started > AGIR}

    async def look(d):
        rest()
        q = " ".join(str(d.get("q") or "").split())[:300] or "Ne görüyorsun?"
        try:
            text = await app.brain.ask(LOOK % q, needs={"camera", "chat"}, only=True, images=[jpeg(d)], max_tokens=300)
        except NoRoute as e:
            text = "Görüntüye bakabilecek bir model bulamadım: " + "; ".join(t["why"] for t in e.trace)
        except ProviderError as e:
            text = f"Cevabım yarıda kaldı: {e}"
        app.assistant.say(" ".join(re.sub(r"[*_#`]+", "", text).split()) or "Seçemedim, biraz yaklaştırır mısınız?", classes={"camera", "chat"}, aloud=True)
        return True
    for n, f in (("state", state), ("scan", scan), ("name", name), ("look", look)):
        app.command(f"eye.{n}", f)

    async def on_user(ev):
        rest()

    async def on_state(ev):
        if not ev.data["on"]:
            st.update(cam=False, scan=False)

    async def boot():
        app.bus.on("call.state", handler=on_state, name="goz")
        app.bus.on("chat.user", handler=on_user, name="goz-soz")
    app.starts.append(boot)

    def need() -> None:
        if not calling():
            raise ToolError("bunun için telefondan görüşüyor olmamız gerekiyor. Telefonundaki uygulamadan beni ara")

    def camera(ac: bool) -> str:
        need()
        tell(name="phone.camera", on=ac)
        return "Kamerayı açıyorum." if ac else "Kamerayı kapattım."

    async def analyse(ac: bool) -> str:
        pc = not calling()                                       # telefonda konuşuyorsak telefonun, değilsek bu bilgisayarın kamerası
        if pc and ac and not await app.commands["camera.request"]({}):
            raise ToolError("kamera izni kapalı. Gizlilik panelinden açabilirsin")
        try:
            await scan({"on": ac, "yer": "pc" if pc else "tel"})
        except ValueError as e:
            raise ToolError(str(e)) from None
        return "Sistemler yükleniyor efendim." if ac else "Analiz modunu kapattım."

    def see(soru: str = "") -> str:
        if st["pc"] and not calling():
            tell(name="pc.look", q=soru)
            return "Bakıyorum."
        need()
        if not st["cam"]:
            raise ToolError("telefonunun kamerası kapalı. “Kamerayı aç” de ya da telefondaki Kamera düğmesine bas")
        tell(name="phone.look", q=soru)
        return "Bakıyorum."
    only = lambda fn: lambda m: fn(m) if calling() else None
    sees = lambda: st["cam"] if calling() else st["pc"]
    end = r"(?:ar mısın|sana|ır mısın|abilir misin)?[.!?]*"
    app.tools.add(
        Tool("telefon_kamerasi", "", camera, None, {"ac": ("boolean", "")}, ("ac",),
             ((rf"(?:telefon(?:un|umun|daki)? )?kamera(?:yı|mı|sını|nı)? (?:aç|başlat){end}", only(lambda m: {"ac": True})), (rf"(?:telefon(?:un|umun|daki)? )?kamera(?:yı|mı|sını|nı)? kapat{end}", only(lambda m: {"ac": False}))), model=False),
        Tool("analiz_modu", "", analyse, None, {"ac": ("boolean", "")}, ("ac",),
             ((rf"analiz(?: mod(?:u|unu)| kipi(?:ni)?|i)? (?:aç|başlat){end}", lambda m: {"ac": True}), (rf"(?:etraf(?:ı|ımı)|çevre(?:yi|mi)) (?:analiz et|tara){end}", only(lambda m: {"ac": True})), (rf"analiz(?: mod(?:u|unu)| kipi(?:ni)?|i)? (?:kapat|durdur){end}", lambda m: {"ac": False})), model=False),
        Tool("telefonda_ne_var", "Analiz modunda ya da telefon görüşmesinde kameranın gördüğüne bakıp soruyu cevaplar", see, None, {"soru": ("string", "Kullanıcının sorusu")}, (),
             ((r"(?:şu an |şimdi )?(?:ne|neler) görüyorsun[.!?]*|(?:bana )?etrafı(?:mı)? anlat[.!?]*|etrafımda (?:ne|neler) var[.!?]*", lambda m: {"soru": m[0]} if calling() or st["pc"] else None),
              (r"(?:bu|şu|bunlar|şunlar|bunun|şunun|buna|şuna|bunu|şunu|burada|şurada|elimde(?:ki)?)\b.{0,200}", lambda m: {"soru": m[0]} if sees() else None)), hint=r"goruyor|kamera|\bbak\b"))
    first = {"telefon_kamerasi", "analiz_modu", "telefonda_ne_var"}      # görüşmede "kamerayı aç" telefonun kamerasıdır
    app.tools._says.sort(key=lambda x: x[2].name not in first)
