"""Telefonla konuşma, hesapsız: bildirime basınca telefonda bir sayfa açılır ve GAMM'la konuşulur.

Tanışma mesajları ntfy üzerinden ŞİFRELİ geçer (anahtar yalnızca karekodla telefona gider). Ses doğrudan iki cihaz arasında akar; olmazsa
telsiz düzeninde, yine şifreli parçalar hâlinde ntfy'dan geçer. Şifreleme arayüzdedir (hat.js); burası yalnızca kapalı zarfı taşır.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import secrets
import time

import httpx

from ..core import consent
from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.tools import Tool, ToolError
from .telefon import ALL

log = logging.getLogger("gamm.webara")
NTFY, PAGE = "https://ntfy.sh/", "https://berkcndan.github.io/GAMM/ara/"
RING, MAX_TALK, MAX_CALLS = 75.0, 20 * 60, 20
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")


class WebCall:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "web_ara.json"
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        ok = re.fullmatch(r"[\w-]{43}", str(raw.get("key"))) and re.fullmatch(r"[\w-]{10,64}", str(raw.get("topic")))
        self.key, self.topic, self.paired = (raw["key"], raw["topic"], raw.get("paired") is True) if ok else ("", "", False)
        self.log = [t for t in raw.get("log", []) if isinstance(t, (int, float))][-MAX_CALLS:]
        self.id, self.state, self.why, self.mode = "", "", "", ""
        self.offered, self.up, self.stop = asyncio.Event(), asyncio.Event(), asyncio.Event()

    def save(self) -> None:
        write_json(self._path, {"key": self.key, "topic": self.topic, "paired": self.paired, "log": self.log})
        self.tell()

    def tell(self) -> None:
        self.app.bus.publish("remind.changed", {}, src="web_ara")

    def _set(self, state: str, why: str = "") -> None:
        self.state, self.why = state, why
        self.tell()

    def problem(self) -> str | None:
        if not self.paired:
            return "telefon eşleşmemiş"
        if not self.app.reminders.call["topic"]:
            return "telefon bildirimi kapalı"
        if self.app.tts.problem():
            return "önce Erkek ses'i kur (Panel > GAMM)"
        if not self.app.stt.pick():
            return "önce Türkçe konuşma ve dinlemeyi kur ya da Seni anlama'yı Groq yap"
        return None if ALL <= self.app.gate.granted("webtel") and {"query"} <= self.app.gate.granted("ntfy") else "telefon izni verilmemiş"

    def view(self) -> dict:
        return {"paired": self.paired, "problem": self.problem() if self.paired else None, "state": self.state, "why": self.why, "mode": self.mode, "topic": self.app.reminders.call["topic"]}

    # ---- zarf taşıma ----
    async def post(self, body: bytes, headers: dict | None = None) -> None:
        try:
            async with self.app.egress.open(Request("ntfy", NTFY + self.topic, body, headers or {}), {"query"}, timeout=25) as r:
                if r.status_code != 200:
                    raise ValueError("bildirim sunucusunun günlük sınırı doldu" if r.status_code == 429 else f"bildirim sunucusu hatası {r.status_code}")
        except httpx.HTTPError as e:
            raise ValueError(f"bildirim sunucusuna ulaşılamadı ({type(e).__name__})") from None

    async def listen(self) -> None:
        """Kanaldaki zarfları arayüze verir. Kopunca kaldığı yerden sürer."""
        since = str(int(time.time()) - 1)
        while True:
            try:
                async with self.app.egress.open(Request("ntfy", f"{NTFY}{self.topic}/json?since={since}", method="GET"), {"query"}, timeout=80) as r:
                    async for line in r.aiter_lines():
                        try:
                            m = json.loads(line)
                        except ValueError:
                            continue
                        if m.get("event") == "message":
                            since = str(m["id"])
                            await self._got(m)
            except (httpx.HTTPError, ValueError, KeyError) as e:
                log.info("hat dinlenirken: %r", e)
            await asyncio.sleep(1)

    async def _got(self, m: dict) -> None:
        if a := m.get("attachment"):
            name = str(a.get("name", "")).split("-")
            if name[:2] == [self.id, "t"] and str(a.get("url", "")).startswith(NTFY) and int(a.get("size") or 0) < 2_000_000:
                async with self.app.egress.open(Request("ntfy", a["url"], method="GET"), {"query"}, timeout=25) as r:
                    data = await r.aread()
                self.app.bus.publish("webcall.msg", {"call": self.id, "data": b64(data)}, src="web_ara")
            return
        try:
            o = json.loads(m.get("message") or "")
        except ValueError:
            return
        if isinstance(o, dict) and o.get("f") == "t" and o.get("c") in (self.id, "es"):
            self.app.bus.publish("webcall.msg", {"call": o["c"], "d": str(o.get("d", ""))[:12000]}, src="web_ara")

    # ---- arama ----
    async def _until(self, *events: asyncio.Event, timeout: float) -> bool:
        jobs = [asyncio.ensure_future(e.wait()) for e in events]
        try:
            done, _ = await asyncio.wait(jobs, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            return bool(done)
        finally:
            for j in jobs:
                j.cancel()

    async def ring(self, reason: str, classes: set[str] = frozenset({"chat"})) -> str:
        """-> konustu | reddetti | cevapsiz"""
        r, app = self.app.reminders, self.app
        if self.state:
            raise ValueError("Zaten bir arama sürüyor.")
        if p := self.problem():
            raise ValueError(p[0].upper() + p[1:] + ".")
        now = time.time()
        self.log = [t for t in self.log if now - t < 86400]
        if len(self.log) >= MAX_CALLS:
            raise ValueError(f"Bugün {MAX_CALLS} kez aradım; daha fazla aramam.")
        app.gate.check("webtel", ALL, PAGE, b"")
        self.log.append(now)
        self.id, self.mode = secrets.token_hex(8), ""
        for e in (self.offered, self.up, self.stop):
            e.clear()
        self._set("hazirlaniyor")
        self.save()
        ears = asyncio.create_task(self.listen())
        try:
            app.bus.publish("webcall.ring", {"id": self.id, "key": self.key}, src="web_ara")
            await self._until(self.offered, self.stop, timeout=15)
            if not self.offered.is_set():
                raise ValueError(self.why or "Telefon hattı hazırlanamadı; GAMM penceresi açık olmalı.")
            self._set("caliyor", self.why)
            await r.push(click=f"{PAGE}#c={self.id}")
            if not await self._until(self.up, self.stop, timeout=RING):
                return "cevapsiz"
            if self.stop.is_set():
                return "reddetti" if self.why == "reddedildi" else "cevapsiz"
            self._set("gorusme")
            r.begin(self.id, phone="web")
            await asyncio.sleep(.5)
            app.assistant.say(f"Merhaba efendim. {reason.rstrip('.')}." + ("" if reason.endswith("?") else " Sizi dinliyorum."), classes=set(classes), aloud=True)
            end = time.monotonic() + MAX_TALK
            while not self.stop.is_set() and r.talk == self.id and time.monotonic() < end and ALL <= app.gate.granted("webtel"):
                await asyncio.sleep(.1)
            if not self.stop.is_set() and ALL <= app.gate.granted("webtel"):
                await asyncio.sleep(3.5)                         # veda yarıda kesilmesin
            return "konustu"
        finally:
            if r.talk == self.id:
                r.end()
            app.bus.publish("webcall.end", {"id": self.id}, src="web_ara")
            await asyncio.sleep(.4)                              # arayüzün "kapat" zarfı gitsin
            ears.cancel()
            self.id = ""
            self._set("", self.why)


def register(app) -> None:
    w = app.webcall = WebCall(app)
    pairing: dict = {"task": None}

    async def on_privacy(ev):
        if w.state and not ALL <= app.gate.granted("webtel"):
            w.stop.set()

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="web_ara")
    app.starts.append(boot)
    app.checks.append(("webtel", "Telefonla konuşma", lambda: w.problem() if w.paired else None))

    async def run(reason: str) -> None:
        try:
            how = await w.ring(reason)
            if how != "konustu":
                app.assistant.say("Aradım, reddettiniz." if how == "reddetti" else "Telefonunuzu aradım ama açmadınız.")
        except (ValueError, PrivacyBlocked) as e:
            app.assistant.say(str(e))

    def call_me() -> str:
        if not w.paired:
            if app.phone.set["on"]:                              # Linphone ya da SIP kuruluysa o yol
                return app.phone.call_now()
            raise ToolError("telefon eşleşmemiş. Panel > GAMM > Beni ara bölümünde karekodu okut")
        if w.state:
            return "Zaten arıyorum efendim."
        if p := w.problem():
            raise ToolError(p)
        app.spawn(run("Beni istediğiniz için aradım"))
        return "Telefonunuza bildirim gönderiyorum, basınca konuşabiliriz."
    app.tools.add(Tool("telefonu_ara", "Kullanıcının kendi telefonunu arar ve onunla konuşur", call_me, "agent.write", says=((r"(?:gamm[, ]+)?(?:telefonumu ara|(?:beni )?telefon(?:um)?dan (?:beni )?ara|cebimi ara|telefonumu çaldır)[.!?]*", lambda m: {}),), hint=r"telefon"))
    app.tools._says.sort(key=lambda x: x[2].name != "telefonu_ara")

    async def pair(d):
        r = app.reminders
        try:
            await consent.ask(app, "webtel", ALL, "Telefonundan GAMM'la konuşulsun mu?", "Telefonunda açılan sayfayla konuşursun. Sesin ve GAMM'ın söyledikleri uçtan uca şifreli gider: önce doğrudan iki cihaz arasında, "
                              "olmazsa şifreli parçalar hâlinde ntfy.sh üzerinden. Bağlantı kurulurken Cloudflare ve Google'ın adres bulma sunucuları IP adresini görür.", once=False)
            await consent.ask(app, "ntfy", {"query"}, "Telefona bildirim açılsın mı?", "Arama haberi ntfy.sh üzerinden gelir; konuşmanın içeriği yazılmaz.", once=False)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        r.call["topic"] = r.call["topic"] or f"gamm-{secrets.token_urlsafe(15)}"
        r.save()
        w.key, w.topic, w.paired = b64(secrets.token_bytes(32)), f"gamm-hat-{secrets.token_urlsafe(18)}", False
        w.save()
        if pairing["task"]:
            pairing["task"].cancel()

        async def hear():                                        # karekod okununca sayfa "merhaba" der
            try:
                await asyncio.wait_for(w.listen(), 600)
            except asyncio.TimeoutError:
                pass
        pairing["task"] = app.spawn(hear())
        return {"link": f"{PAGE}#k={w.key}&t={w.topic}", "key": w.key, "topic": r.call["topic"]}

    async def paired(d):                                         # arayüz "merhaba" zarfını bu anahtarla açabildi
        if not w.paired and w.key:
            w.paired = True
            w.save()
            if pairing["task"]:
                pairing["task"].cancel()

    async def forget(d):
        w.stop.set()
        w.key, w.topic, w.paired = "", "", False
        app.gate.revoke("webtel")
        w.save()

    async def send(d):
        if str(d["call"]) == w.id:
            await w.post(json.dumps({"c": w.id, "f": "p", "d": str(d["d"])}).encode())
            w.offered.set()

    async def audio(d):
        if str(d["call"]) == w.id:
            await w.post(base64.urlsafe_b64decode(str(d["data"]) + "=="), {"Filename": f"{w.id}-p-{int(d['n'])}.bin"})

    async def up(d):
        if str(d["id"]) == w.id:
            w.mode = "telsiz" if d.get("mode") == "telsiz" else "canli"
            w.up.set()

    async def reject(d):
        w.why = "reddedildi"
        w.stop.set()

    async def fail(d):
        w.stop.set()

    async def test(d):
        if w.state:
            raise ValueError("Zaten bir arama sürüyor.")
        if p := w.problem():
            raise ValueError(p[0].upper() + p[1:] + ".")
        app.spawn(run("Deneme araması yapıyorum. Beni duyuyor musunuz?"))

    async def view(d):
        return w.view()
    for n, f in (("view", view), ("pair", pair), ("paired", paired), ("forget", forget), ("send", send), ("audio", audio), ("up", up), ("reject", reject), ("hangup", fail), ("fail", fail), ("test", test)):
        app.command(f"webcall.{n}", f)
