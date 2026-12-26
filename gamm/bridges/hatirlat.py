"""Hatırlatıcı, alarm ve “beni ara”.

Arama: önce bilgisayarda çalan arama ekranı; açılmazsa ve kullanıcı kurduysa telefona ntfy bildirimi (gerçek telefon araması DEĞİLDİR).
ntfy'a varsayılan olarak yalnızca “GAMM seni arıyor” gider; konu ancak kullanıcı açarsa eklenir.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta

import httpx

from ..core import consent
from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError

log = logging.getLogger("gamm.hatirlat")
DAYS = ["pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar"]
NUM = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10, "on bir": 11, "on iki": 12, "on bes": 15, "yirmi": 20, "otuz": 30, "kirk bes": 45, "yarim": .5}
_N = r"\d+(?:[.,]\d+)?|" + "|".join(sorted(NUM, key=len, reverse=True))
_IN = re.compile(rf"\b({_N})\s*(saniye|dakika|dk|saat|gun)(?:\s+(bucuk))?\s*(?:sonra|icinde)\b")
_AT = re.compile(rf"\b(?:saat\s+)?(\d{{1,2}})[:.](\d{{2}})(?:'?\w{{1,3}})?\b|\b(?:saat\s+)?(\d{{1,2}}|{'|'.join(sorted((k for k in NUM if k != 'yarim'), key=len, reverse=True))})(\s+bucuk)?'?(?:da|de|ta|te|ya|ye|e|a)\b")
_DAY = re.compile(r"\b(bugun|yarin|obur gun|" + "|".join(DAYS) + r")\b(?:\s+gunu)?")
_PART = re.compile(r"\b(sabah|ogleden sonra|ogle|oglen|aksam|gece)(?:leyin|i|a)?\b")


def when(text: str, now: float) -> tuple[float, str, str] | None:
    """Türkçe zaman ifadesi -> (an, tekrar: '' | 'gun', kalan metin). Belirsizse gelecekteki İLK uygun an seçilir."""
    f, n = fold(text).replace("’", "'"), datetime.fromtimestamp(now)
    if len(f) != len(text):                                      # konumlar kaymasın
        return None
    cut: list[tuple[int, int]] = []
    if m := _IN.search(f):
        x = NUM.get(m[1]) if m[1] in NUM else float(m[1].replace(",", "."))
        x += .5 if m[3] else 0
        t, rep = now + x * {"saniye": 1, "dakika": 60, "dk": 60, "saat": 3600, "gun": 86400}[m[2]], ""
        cut.append(m.span())
    else:
        a, d, p = _AT.search(f), _DAY.search(f), _PART.search(f)
        daily = re.search(r"\bher (?:gun|sabah|aksam|gece)\b", f)
        if not a:
            return None
        h, mi = (int(a[1]), int(a[2])) if a[1] else (int(a[3]) if a[3].isdigit() else NUM[a[3]], 30 if a[4] else 0)
        if h > 23 or mi > 59:
            return None
        part = p[1] if p else ""
        if h < 12 and part in ("ogleden sonra", "ogle", "oglen", "aksam") and not (part.startswith("ogl") and h == 11) or (part == "gece" and 8 <= h < 12):
            h += 12
        day = n.replace(hour=h, minute=mi, second=0, microsecond=0)
        if d and d[1] in DAYS:
            day += timedelta((DAYS.index(d[1]) - n.weekday()) % 7)
            day += timedelta(7) if day <= n else timedelta(0)
        elif d and d[1] != "bugun":
            day += timedelta(1 if d[1] == "yarin" else 2)
        elif day <= n:                                           # "9'da" ve saat 14:00 ise akşam 9; o da geçtiyse yarın
            if h < 12 and not part and not a[1] and day + timedelta(hours=12) > n:
                day += timedelta(hours=12)
            elif d:
                return None
            else:
                day += timedelta(1)
        t, rep = day.timestamp(), "gun" if daily else ""
        cut += [m.span() for m in (a, d, p, daily) if m]
    keep = [c for i, c in enumerate(text) if not any(s <= i < e for s, e in cut)]
    rest = re.sub(r"\b(?:bana|beni|bunu|şunu|lütfen|hatırlat\w*|uyandır|uyar|tekrar|ara|alarm|kur|çaldır|diye|saat|için|olduğunu|haber ver)\b", " ", "".join(keep), flags=re.I)
    return t, rep, " ".join(rest.strip(" ,.:;!?-'’").split())


class Reminders:
    def __init__(self, app, clock=time.time):
        self.app, self.clock, self._path = app, clock, app.cfg.data / "hatirlat.json"
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        self.items = [i for i in raw.get("items", []) if isinstance(i, dict) and {"id", "at", "text"} <= i.keys()]
        c = raw.get("call") if isinstance(raw.get("call"), dict) else {}
        self.call = {"topic": str(c.get("topic") or ""), "details": c.get("details") is True, "people": [str(x) for x in c.get("people", [])][:30], "quiet": c.get("quiet", True) is True, "wait": 25}
        self.ringing: dict[str, dict] = {}
        self.talk: str | None = None                          # süren görüşmenin kimliği

    def save(self) -> None:
        write_json(self._path, {"items": self.items, "call": self.call})
        self.app.bus.publish("remind.changed", {}, src="hatirlat")

    def add(self, at: float, text: str, repeat: str = "", call: bool = False) -> dict:
        if at <= self.clock() or at > self.clock() + 400 * 86400 or len(self.items) > 200:
            raise ValueError("Zaman geçmişte ya da çok uzak.")
        i = {"id": uuid.uuid4().hex[:8], "at": at, "text": text[:200] or "Hatırlatma", "repeat": repeat, "call": call}
        self.items = sorted([*self.items, i], key=lambda x: x["at"])
        self.save()
        return i

    async def tick(self) -> None:
        now = self.clock()
        for i in [x for x in self.items if x["at"] <= now]:
            late = now - i["at"]
            if i["repeat"]:
                while i["at"] <= now:
                    i["at"] = (datetime.fromtimestamp(i["at"]) + timedelta(1)).timestamp()
            else:
                self.items.remove(i)
            self.save()
            if i["repeat"] and late > 3600:                      # dün kapalıyken kaçan günlük alarm sabah sabah çalmasın
                continue
            text = i["text"] + (f" (kaçırdığın hatırlatma, {datetime.fromtimestamp(now - late):%d.%m %H:%M})" if late > 300 else "")
            self.app.spawn(self.ring(text, force=True)) if i["call"] else self.alert(text)

    def alert(self, text: str) -> None:
        self.app.bus.publish("remind.due", {"id": uuid.uuid4().hex[:8], "text": text, "kind": "hatirlatma"}, src="hatirlat")
        self.app.assistant.say(f"Hatırlatıyorum: {text}", aloud=True)
        if getattr(self.app, "away", None):
            self.app.spawn(self.app.away.tell("Hatırlatma", text))

    def night(self) -> bool:
        return self.call["quiet"] and datetime.fromtimestamp(self.clock()).hour < 8

    async def ring(self, text: str, force: bool = False, classes: set[str] = frozenset({"chat"})) -> str:
        """Bilgisayarda çaldır; açılmazsa telefona bildir. -> acildi | reddedildi | telefon | cevapsiz"""
        if self.night() and not force:
            self.app.assistant.say(f"Gece olduğu için aramadım: {text}", classes=set(classes))
            return "gece"
        away = getattr(self.app, "away", None)
        wait = min(3, self.call["wait"]) if away and away.away and not self.app.webcall.problem() else self.call["wait"]      # dışarıdaysan bilgisayarı uzun uzun çaldırma
        rid = uuid.uuid4().hex[:8]
        ev = self.ringing[rid] = {"done": asyncio.Event(), "how": ""}
        self.app.bus.publish("remind.due", {"id": rid, "text": text, "kind": "arama", "wait": wait}, src="hatirlat")
        try:
            await asyncio.wait_for(ev["done"].wait(), wait)
        except asyncio.TimeoutError:
            pass
        self.ringing.pop(rid, None)
        self.app.bus.publish("remind.closed", {"id": rid}, src="hatirlat")
        if ev["how"] == "ac":
            self.begin(rid)
            self.app.assistant.say(f"Merhaba efendim. {text.rstrip('.')}." + ("" if text.endswith("?") else " Sizi dinliyorum."), classes=set(classes), aloud=True)
            return "acildi"
        if ev["how"] != "reddet":
            self.app.assistant.say(f"Aradım, açmadın: {text}", classes=set(classes))
        if ev["how"] == "reddet":
            return "reddedildi"
        if getattr(self.app, "webcall", None) and not self.app.webcall.problem():
            try:
                return await self.app.webcall.ring(text, set(classes))
            except (ValueError, PrivacyBlocked) as e:
                log.info("telefon hattı: %s", e)
        if getattr(self.app, "phone", None) and self.app.phone.ready():
            try:
                return await self.app.phone.ring(text, set(classes))
            except (ValueError, PrivacyBlocked) as e:
                log.info("telefon aranamadı: %s", e)
        try:
            await self.push(text if self.call["details"] and classes <= {"chat"} else "")
            return "telefon"
        except (ValueError, PrivacyBlocked) as e:
            log.info("telefona bildirilemedi: %s", e)
            return "cevapsiz"

    # ---- görüşme: açılınca mikrofon da açılır, iki taraf sırayla değil doğal konuşur ----
    def begin(self, rid: str, phone: bool | str = False) -> None:
        self.talk, w = rid, self.app.wake
        w.hold = True
        w.touch()
        self.app.bus.publish("call.state", {"id": rid, "on": True, "phone": phone}, src="hatirlat")

    def end(self) -> bool:
        if not self.talk:
            return False
        rid, self.talk = self.talk, None
        self.app.wake.hold = False
        self.app.wake.sleep()
        self.app.bus.publish("call.state", {"id": rid, "on": False}, src="hatirlat")
        return True

    async def push(self, text: str = "", click: str = "", sealed: tuple | None = None) -> None:
        if not self.call["topic"]:
            raise ValueError("Telefon bildirimi kurulmamış.")
        cls = {"query"} if sealed and sealed[2:] else {"query", "chat", "contact"} if sealed else {"query", "chat"} if text else {"query"}
        if not cls <= self.app.gate.granted("ntfy"):
            raise ValueError("Telefona bildirim izni yok.")
        body = json.dumps({"topic": self.call["topic"], "title": "GAMM seni arıyor", "message": text or "Bilgisayarındaki GAMM sana ulaşmaya çalışıyor.", "priority": 5, "tags": ["telephone_receiver"],
                           **({"message": "Konuşmak için dokun.", "click": click, "actions": [{"action": "view", "label": "Aç ve konuş", "url": click, "clear": True}]} if click else {})}, ensure_ascii=False).encode()
        if sealed:                                               # içerik mühürlü; sunucuda yalnızca "haber var" okunur
            from .web_ara import PAGE
            body = json.dumps({"topic": self.call["topic"], "title": "GAMM", "message": "GAMM'dan haber var, görmek için dokun.", "priority": 4, "click": f"{PAGE}#m={sealed[0]}&i={sealed[1]}"}, ensure_ascii=False).encode()
        try:
            async with self.app.egress.open(Request("ntfy", "https://ntfy.sh/", body, {"Content-Type": "application/json"}), cls, timeout=12) as r:
                if r.status_code != 200:
                    raise ValueError(f"ntfy hatası: HTTP {r.status_code}")
        except httpx.HTTPError as e:
            raise ValueError(f"ntfy'a ulaşılamadı ({type(e).__name__})") from None

    async def loop(self) -> None:
        while True:
            try:
                await self.tick()
                if self.talk and self.app.wake.clock() > self.app.wake.until + 60:       # iki dakikadır ses yok
                    self.end()
            except Exception:
                log.exception("hatırlatıcı")
            await asyncio.sleep(1)


def spoken(t: float, now: float) -> str:
    d, n = datetime.fromtimestamp(t), datetime.fromtimestamp(now)
    if t - now < 3600:
        m = round((t - now) / 60)
        return f"{m} dakika sonra" if m else f"{round(t - now)} saniye sonra"
    k = (d.date() - n.date()).days
    return ("bugün" if not k else "yarın" if k == 1 else f"{d:%d.%m.%Y}") + f" {d:%H:%M}"


def register(app) -> None:
    r = app.reminders = Reminders(app)

    async def on_message(ev):                                    # seçilen kişi yazınca ara
        if ev.data["who"] and fold(ev.data["who"]) in {fold(p) for p in r.call["people"]}:
            app.spawn(r.ring(f"{ev.data['who']} sana yazdı ({ev.data['where']}).", classes={"contact"}))

    app.wake.on_bye = r.end
    app.approvals.remote = lambda: bool(r.talk)
    app.assistant.style = lambda: " Şu an kullanıcıyla sesli telefon görüşmesindesin: en çok iki kısa cümleyle, doğal konuş; liste, başlık ve simge kullanma. Gerekirse tek bir soru sor." if r.talk else ""

    async def boot():
        app.spawn(r.loop())
        app.bus.on("bridge.message", handler=on_message, name="arama")
    app.starts.append(boot)

    def remind(cumle: str, ara: bool = False) -> str:
        w = when(cumle, r.clock())
        if not w:
            raise ToolError("zamanı anlayamadım. “20 dakika sonra ocağı hatırlat” ya da “yarın 9:30'da toplantıyı hatırlat” gibi yaz")
        i = r.add(w[0], w[2] or ("Aramamı istemiştiniz" if ara else ""), w[1], ara)
        return f"Tamam, {'her gün ' + datetime.fromtimestamp(w[0]).strftime('%H:%M') if w[1] else spoken(w[0], r.clock())} {'arayacağım' if ara else 'hatırlatacağım'}: {i['text']}."

    def person(ad: str) -> str:
        ad = ad.strip()
        if fold(ad) not in {fold(p) for p in r.call["people"]}:
            r.call["people"].append(ad[:60])
            r.save()
        return f"Tamam, {ad} yazınca arayacağım. WhatsApp ya da Discord bağlı olmalı."

    def now() -> str:
        if r.talk or r.ringing:
            return "Zaten görüşüyoruz efendim."
        app.spawn(r.ring("Beni istediğiniz için aradım", force=True))
        return "Arıyorum."

    t = r"(?:\d|yarın|bugün|öbür|her |saat|bir |iki |üç |dört |beş |altı |yedi |sekiz |dokuz |on |yirmi |otuz |yarım |pazartesi|salı|çarşamba|perşembe|cuma|cumartesi|pazar|sabah|akşam|gece|öğle)"
    app.tools.add(
        Tool("simdi_ara", "Kullanıcıyı hemen sesli görüşme için arar", now, None, says=((r"(?:gamm,? )?(?:beni (?:şimdi |hemen )?ara|ara beni|konuşalım mı|sesli konuşalım)[.!?]*", lambda m: {}),), hint=r"beni ara|konusalim"),
        Tool("hatirlatici", "Belirli zamanda hatırlatır ya da alarm kurar; ara=true ise arama ekranıyla çaldırır", remind, "agent.write", {"cumle": ("string", "Zaman ve konu, ör. 'yarın 9:30'da toplantı'"), "ara": ("boolean", "Arasın mı")}, ("cumle",),
             ((rf"(?=.*\b(?:beni ara|ara beni|tekrar ara|sonra ara)\b)(?=.*{t})(.+)", lambda m: {"cumle": m[1], "ara": True}), (rf"(?=.*(?:hatırlat|alarm kur|uyandır|alarmı kur))(?=.*{t})(?!hatırla\s*[:,])(.+)", lambda m: {"cumle": m[1]})), hint=r"hatirlat|alarm|uyandir|beni ara"),
        Tool("kisi_yazinca_ara", "Seçilen kişi mesaj atınca kullanıcıyı arar", person, "agent.write", {"ad": ("string", "Sohbetteki adı")}, ("ad",), ((r"(.+?) (?:yazınca|yazarsa|mesaj atınca|mesaj atarsa) beni ara[.!?]*", lambda m: {"ad": m[1]}),), hint=r"beni ara"))
    # "Ece yazınca beni ara" zaman içermediği için ilk kalıba düşmez; öne almak yine de güvenli
    app.tools._says.sort(key=lambda x: x[2].name != "kisi_yazinca_ara")

    async def view(d):
        return {"items": r.items, "call": {**r.call, "allowed": {"query"} <= app.gate.granted("ntfy")}}

    async def hangup(d):
        r.end()

    async def delete(d):
        r.items = [i for i in r.items if i["id"] != d["id"]]
        r.save()

    async def answer(d):
        if e := r.ringing.get(str(d["id"])):
            e["how"] = "ac" if d["ok"] else "reddet"
            e["done"].set()

    async def setting(d):
        if "people" in d:
            r.call["people"] = [str(p).strip()[:60] for p in d["people"] if str(p).strip()][:30]
        for k in ("quiet", "details"):
            if k in d:
                r.call[k] = bool(d[k])
        if d.get("phone") is True:
            cls = {"query", "chat"} if r.call["details"] else {"query"}
            try:
                await consent.ask(app, "ntfy", cls, "Telefona bildirim açılsın mı?", "Bildirim ntfy.sh üzerinden gider. Kanal adını bilen herkes okuyabilir; bu yüzden ad rastgele üretilir ve içerik varsayılan olarak yazılmaz.", once=False)
            except PrivacyBlocked as e:
                raise ValueError(f"Açılmadı: {e.reason}") from None
            r.call["topic"] = r.call["topic"] or f"gamm-{secrets.token_urlsafe(15)}"
        elif d.get("phone") is False:
            r.call["topic"] = ""
        r.save()

    async def test(d):
        if d["what"] == "telefon":
            await r.push()
        else:
            app.spawn(r.ring("Deneme araması. Her şey yolunda efendim.", force=True))
    for n, f in (("view", view), ("delete", delete), ("hangup", hangup), ("answer", answer), ("set", setting), ("test", test)):
        app.command(f"remind.{n}", f)
