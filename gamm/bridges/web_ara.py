"""Telefonla konuşma, hesapsız: bildirime basınca telefonda bir sayfa açılır ve GAMM'la konuşulur.

Bildirimi ntfy getirir. Telefondaki sayfa, tarayıcılar için yapılmış ücretsiz PeerJS buluşma sunucusu üzerinden arar; GAMM açar. Teklif ve
cevap karekoddaki anahtarla mühürlüdür, yani sunucu araya giremez (hat.js). Ses doğrudan iki cihaz arasında, olmazsa aktarma sunucusundan,
her durumda uçtan uca şifreli akar.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import secrets
import time
import zlib

from ..core import consent
from ..core.muhur import pack, unpack
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.tools import Tool, ToolError
from .telefon import ALL

log = logging.getLogger("gamm.webara")
PAGE = "https://berkcndan.github.io/GAMM/ara/"
MEET = "wss://0.peerjs.com/peerjs?key=peerjs&version=1.5.5"
RING, MAX_TALK, MAX_CALLS, MAX_IN = 75.0, 20 * 60, 20, 60
INBOUND = ("GAMM açıkken bilgisayarın PeerJS buluşma sunucusuna bağlı kalır, böylece telefonundan istediğin an arayabilirsin. Yalnızca eşleşmiş telefonun arayabilir; sunucu IP adresini görür, "
           "konuşmayı ve kamerayı göremez.")
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")


class WebCall:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "web_ara.json"
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        ok = re.fullmatch(r"[\w-]{43}", str(raw.get("key"))) and re.fullmatch(r"[A-Za-z0-9]{10,64}", str(raw.get("topic")))
        self.key, self.topic, self.paired = (raw["key"], raw["topic"], raw.get("paired") is True) if ok else ("", "", False)
        self.inbound = raw.get("inbound") if isinstance(raw.get("inbound"), bool) else None      # None: henüz sorulmadı
        self.ears: asyncio.Task | None = None                    # telefondan aranmak için sürekli açık hat
        self.seen: dict[str, float] = {}
        self.token = secrets.token_hex(6)                        # aynı kalır: kopunca sunucu eski bağlantıyı beklemeden yerine alır
        self.log = [t for t in raw.get("log", []) if isinstance(t, (int, float))][-MAX_CALLS:]
        self.id, self.state, self.why = "", "", ""
        self.offered, self.up, self.stop, self.met = (asyncio.Event() for _ in range(4))
        self._send = None

    def save(self) -> None:
        write_json(self._path, {"key": self.key, "topic": self.topic, "paired": self.paired, "log": self.log, "inbound": self.inbound})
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
        return {"paired": self.paired, "problem": self.problem() if self.paired else None, "state": self.state, "why": self.why, "inbound": bool(self.inbound), "linked": self._send is not None, "topic": self.app.reminders.call["topic"]}

    # ---- buluşma noktası ----
    def manage(self) -> None:
        """Tek hat vardır: arama sürerken ya da telefondan aranmak açıksa bağlı durur, izin kalkınca kapanır."""
        want = self.paired and (self.inbound is True or bool(self.state)) and ALL <= self.app.gate.granted("webtel")
        live = self.ears is not None and not self.ears.done()
        if want and not live:
            self.met.clear()
            self.ears = self.app.spawn(self.listen())
        elif not want and live:
            self.ears.cancel()
            self.ears = None

    async def listen(self) -> None:
        """Buluşma noktasında bekler, telefondan gelen zarfları arayüze verir. Kopunca yeniden bağlanır."""
        slow = 2.0
        while True:
            try:
                async with self.app.egress.websocket("webtel", f"{MEET}&id={self.topic}p&token={self.token}", {"account"}) as (send, ws):
                    beat = asyncio.create_task(self._beat(send))
                    try:
                        async for raw in ws:
                            m = json.loads(raw)
                            if m.get("type") == "OPEN":
                                self._send, slow = send, 2.0
                                self.met.set()
                                self.tell()
                            elif m.get("type") in ("ID-TAKEN", "ERROR"):
                                raise ValueError(str(m)[:120])
                            elif m.get("src") == f"{self.topic}t":
                                self._got(m.get("type"), m.get("payload"))
                    finally:
                        beat.cancel()
                        if self._send is send:                   # yerine yenisi geçmişse ona dokunma
                            self._send = None
                            self.met.clear()
            except PrivacyBlocked:
                return
            except Exception as e:                               # ağ kopması, sunucu yanıtı: bir çağrı boyunca denemeye değer
                log.info("buluşma: %r", e)
            await asyncio.sleep(2 if self.state else slow)
            slow = min(60.0, slow * 1.6)                         # internet yokken durmadan denenmez

    @staticmethod
    async def _beat(send) -> None:
        while True:
            await asyncio.sleep(5)
            await send('{"type":"HEARTBEAT"}')

    def _got(self, kind, p) -> None:
        if kind == "LEAVE" and self.state == "caliyor":
            self.why = "reddedildi"
            self.stop.set()
        elif kind == "OFFER" and isinstance(p, dict) and len(json.dumps(p)) < 60_000:
            cid = str((p.get("metadata") or {}).get("id") or "") if isinstance(p.get("metadata"), dict) else ""
            if cid and cid != self.id:                           # telefon arıyor
                self.app.spawn(self.incoming(cid, p))
                return
            self.app.bus.publish("webcall.msg", {"payload": p}, src="web_ara")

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
        self.id = secrets.token_hex(8)
        for e in (self.offered, self.up, self.stop):
            e.clear()
        self._set("hazirlaniyor")
        self.save()
        self.manage()
        try:
            app.bus.publish("webcall.ring", {"id": self.id, "key": self.key}, src="web_ara")
            await self._until(self.offered, self.stop, timeout=15)
            if not self.offered.is_set():
                raise ValueError(self.why or "Telefon hattı hazırlanamadı; GAMM penceresi açık olmalı.")
            if not await self._until(self.met, timeout=12):
                raise ValueError("Buluşma sunucusuna ulaşılamadı, internetini denetle.")
            self._set("caliyor", self.why)
            await r.push(click=f"{PAGE}#c={self.id}&v=2")
            if not await self._until(self.up, self.stop, timeout=RING):
                return "cevapsiz"
            if self.stop.is_set():
                return "reddetti" if self.why == "reddedildi" else "cevapsiz"
            await self._talk(f"Merhaba efendim. {reason.rstrip('.')}." + ("" if reason.endswith("?") else " Sizi dinliyorum."), set(classes))
            return "konustu"
        finally:
            await self._close()

    async def incoming(self, cid: str, p: dict) -> None:
        """Telefon GAMM'ı arıyor. Mühür burada açılmadan arayüze hiçbir şey geçmez."""
        now = time.time()
        self.seen = {k: t for k, t in self.seen.items() if now - t < 1800}
        if not (self.inbound and self.paired) or not re.fullmatch(r"[0-9a-f]{16}", cid) or cid in self.seen or len(self.seen) > MAX_IN:
            return
        try:
            m = unpack(self.key, str(p["metadata"].get("z", "")), cid, "t")
            if abs(now - float(m["an"]) / 1000) > 900:           # eski bir aramanın tekrarı
                raise ValueError("eski")
        except (ValueError, KeyError, TypeError, zlib.error) as e:
            log.warning("tanınmayan arama atıldı: %s", e)
            return
        self.seen[cid] = now
        if self.state:                                           # aynı telefon yeniden arıyor: yarım kalan görüşmenin yerine geçer
            self.stop.set()
            for _ in range(50):
                if not self.state:
                    break
                await asyncio.sleep(.1)
        if self.state or (why := self.problem()):
            if not self.state:
                self.app.assistant.say(f"Telefonundan aradın ama açamadım: {why}.")
            if self._send:
                await self._send(json.dumps({"type": "LEAVE", "dst": f"{self.topic}t"}))
            return
        self.id = cid
        for e in (self.offered, self.up, self.stop):
            e.clear()
        self._set("caliyor")
        try:
            self.app.bus.publish("webcall.ring", {"id": cid, "key": self.key}, src="web_ara")
            if not await self._until(self.offered, self.stop, timeout=12) or self.stop.is_set():
                self.why = "GAMM penceresi hazır değildi"
                return
            self.app.bus.publish("webcall.msg", {"payload": p}, src="web_ara")
            if await self._until(self.up, self.stop, timeout=30) and not self.stop.is_set():
                await self._talk("Buyurun efendim, sizi dinliyorum.", {"chat"})
        finally:
            await self._close()

    async def _talk(self, hello: str, classes: set[str]) -> None:
        r, app = self.app.reminders, self.app
        self._set("gorusme")
        r.begin(self.id, phone="web")
        await asyncio.sleep(.5)
        app.assistant.say(hello, classes=classes, aloud=True)
        end = time.monotonic() + MAX_TALK
        while not self.stop.is_set() and r.talk == self.id and time.monotonic() < end and ALL <= app.gate.granted("webtel"):
            await asyncio.sleep(.1)
        if not self.stop.is_set() and ALL <= app.gate.granted("webtel"):
            await asyncio.sleep(3.5)                             # veda yarıda kesilmesin

    async def _close(self) -> None:
        r, app = self.app.reminders, self.app
        if self.stop.is_set() and self.state == "gorusme":       # telefon kapandı: yarım kalan cevap bilgisayarda sürmesin
            await app.assistant.cancel()
        if r.talk == self.id:
            r.end()
        app.bus.publish("webcall.end", {"id": self.id}, src="web_ara")
        await asyncio.sleep(.4)                                  # arayüzün "kapat" zarfı gitsin
        self.id = ""
        self._set("", self.why)
        self.manage()


def register(app) -> None:
    w = app.webcall = WebCall(app)
    pairing: dict = {"task": None}

    async def on_privacy(ev):
        if w.state and not ALL <= app.gate.granted("webtel"):
            w.stop.set()
        w.manage()

    async def first() -> None:
        """Eski eşleşmelerde bir kez sorulur: telefondan aranmak sürekli bağlantı ister."""
        await asyncio.sleep(8)
        if w.paired and w.inbound is None and not app.gate.lock and ALL <= app.gate.granted("webtel"):
            ans = await app.approvals.ask("Telefonundan GAMM'ı arayabilesin mi?", INBOUND, [("yes", "Evet"), ("deny", "Hayır")])
            w.inbound = ans.choice == "yes"
            w.save()
            w.manage()

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="web_ara")
        w.manage()
        app.spawn(first())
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
                              "olmazsa PeerJS'in aktarma sunucusundan. Bağlantı kurulurken PeerJS, Cloudflare ve Google sunucuları IP adresini görür, konuşmayı göremez. " + INBOUND, once=False)
            await consent.ask(app, "ntfy", {"query"}, "Telefona bildirim açılsın mı?", "Arama haberi ntfy.sh üzerinden gelir; konuşmanın içeriği yazılmaz.", once=False)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        r.call["topic"] = r.call["topic"] or f"gamm-{secrets.token_urlsafe(15)}"
        r.save()
        w.paired = False
        w.manage()                                               # eski hattı bırak
        w.key, w.topic, w.paired = b64(secrets.token_bytes(32)), f"gammhat{secrets.token_hex(14)}", False
        w.save()
        if pairing["task"]:
            pairing["task"].cancel()

        async def hear():                                        # karekod okununca sayfa bağlanıp bağlantıyı dener
            app.bus.publish("webcall.ring", {"id": "es", "key": w.key}, src="web_ara")
            try:
                await asyncio.wait_for(w.listen(), 600)
            except asyncio.TimeoutError:
                pass
        pairing["task"] = app.spawn(hear())
        return {"link": f"{PAGE}#k={w.key}&t={w.topic}&b={r.call['topic']}", "key": w.key, "topic": r.call["topic"]}

    async def paired(d):                                         # arayüz telefonla mühürlü bağlantıyı kurdu
        if not w.paired and w.key:
            w.paired, w.inbound = True, True if w.inbound is None else w.inbound
            w.save()
            app.bus.publish("webcall.end", {"id": "es"}, src="web_ara")
            if pairing["task"]:
                pairing["task"].cancel()

            async def soon() -> None:                            # eşleşme bağlantısı kapansın, sonra sürekli hat açılsın
                await asyncio.sleep(2)
                w.manage()
            app.spawn(soon())

    async def inbound(d):
        w.inbound = d.get("on") is True
        w.save()
        w.manage()
        return w.view()
    app.command("webcall.inbound", inbound)

    async def forget(d):
        w.stop.set()
        r, told = app.reminders, False
        if w.paired and r.call["topic"]:                         # telefon da unutsun; içinde kişisel bilgi yok
            i = secrets.token_hex(8)
            try:
                await r.push(sealed=(pack(w.key, {"b": "GAMM", "y": "Bilgisayar bu telefonu unuttu. Yeniden eşleyebilirsin.", "unut": 1}, i, "p"), i, "unut"))
                told = True
            except (ValueError, PrivacyBlocked) as e:
                log.info("telefona unut denemedi: %s", e)
        if pairing["task"]:
            pairing["task"].cancel()
        r.call["topic"] = ""                                     # eski telefon artık hiçbir haber almasın
        r.save()
        w.key, w.topic, w.paired = "", "", False
        w.manage()
        app.gate.revoke("webtel")
        w.save()
        return {"told": told}

    async def forget_phone() -> str:
        if not w.paired:
            return "Eşleşmiş bir telefon yok."
        return "Telefonunu unuttum." + ("" if (await forget({}))["told"] else " Telefonuna haber veremedim; uygulamadan da “Eşleşmeyi unut”a bas.")
    app.tools.add(Tool("telefonu_unut", "", forget_phone, None, says=((r"(?:telefonu(?:mu)?|telefon eşleşmesini|eşleşmeyi) (?:unut|kaldır|sil)[.!?]*", lambda m: {}),), model=False))

    async def answer(d):
        if str(d["id"]) in (w.id, "es") and w._send:
            await w._send(json.dumps({"type": "ANSWER", "dst": f"{w.topic}t", "payload": d["payload"]}))

    async def ready(d):
        if str(d["id"]) == w.id:
            w.offered.set()

    async def up(d):
        if str(d["id"]) == w.id:
            w.up.set()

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
    for n, f in (("view", view), ("pair", pair), ("paired", paired), ("forget", forget), ("answer", answer), ("ready", ready), ("up", up), ("hangup", fail), ("fail", fail), ("test", test)):
        app.command(f"webcall.{n}", f)
