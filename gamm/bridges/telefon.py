"""GAMM telefonunu arar ve konuşur. Ses tanıma ve seslendirme bu bilgisayardadır; hatta yalnızca ses gider.

İki yol: ücretsiz Linphone hesabı (telefondaki Linphone uygulaması çalar) ya da ücretli bir SIP hizmetiyle gerçek numara.
Yalnızca kullanıcının KENDİ kaydettiği tek hedef aranır. Neden aradığı, biri konuşmadan söylenmez (telesekretere okunmasın).
"""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import logging
import re
import time
from collections import deque

from ..core import consent
from ..core.privacy import PrivacyBlocked
from ..core.hat import FRAME, SipError
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError
from ..voice.uyan import MODEL

log = logging.getLogger("gamm.telefon")
ALL = {"account", "chat", "contact", "profile", "archive", "audio"}      # görüşmede söylenebilecek her şey
MAX_CALLS, MAX_TALK, RING = 12, 15 * 60, 40.0
_MACHINE = re.compile(r"sinyal ses|mesaj(?:iniz)?i? birak|ulasilam|telesekreter|sesli mesaj|aradiginiz (?:kisi|numara)|kapsama alani|mesgul")
_END = re.compile(r"(?<=[.!?…])\s+|\n+")


def tables():
    """G.711 çözme ve kodlama tabloları."""
    import numpy as np
    b = np.arange(256)
    u = ~b & 255
    ul = ((((u & 15) << 3) + 132) << (u >> 4 & 7)) - 132
    ul = np.where(u & 128, -ul, ul)
    a = b ^ 0x55
    e, m = a >> 4 & 7, (a & 15) << 4
    al = np.where(e == 0, m + 8, (m + 264) << np.maximum(e - 1, 0))
    al = np.where(a & 128, al, -al)
    dec = {0: ul.astype(np.int16), 8: al.astype(np.int16)}
    enc = {}
    for pt, t in dec.items():                                    # en yakın değeri seçen tersine tablo
        order = np.argsort(t, kind="stable")
        v = t[order].astype(np.int32)
        x = np.arange(-32768, 32768)
        i = np.clip(np.searchsorted(v, x), 1, 255)
        enc[pt] = order[np.where(x - v[i - 1] <= v[i] - x, i - 1, i)].astype(np.uint8)
    return dec, enc


def down8(pcm, rate: int):
    """Sesi 8 kHz'e indirir; önce 3,6 kHz üstünü süzer ki cızırdamasın."""
    import numpy as np
    x = pcm.astype(np.float32)
    n = 63
    t = np.arange(n) - n // 2
    h = np.sinc(2 * 3500 / rate * t) * np.hamming(n)
    x = np.convolve(x, h / h.sum(), "same")
    m = int(len(x) * 8000 / rate)
    return np.clip(np.interp(np.arange(m) * rate / 8000, np.arange(len(x)), x) * 1.15, -32768, 32767).astype(np.int16) if m else np.zeros(0, np.int16)


class Talk:
    """Tek görüşmenin sesi: gelen kareler -> konuşma algılama -> döküm; cevap -> cümle cümle ses -> hat."""

    def __init__(self, app):
        import numpy as np
        import sherpa_onnx as so
        self.np, self.app, self.call = np, app, None
        self.dec, self.enc = tables()
        c = so.VadModelConfig()
        c.silero_vad.model, c.silero_vad.threshold, c.silero_vad.min_silence_duration, c.silero_vad.min_speech_duration, c.sample_rate = str(MODEL), .5, .55, .2, 16000
        self.vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=60)
        self.voice, self.buf, self.pre = app.voice(), np.zeros(0, np.float32), deque(maxlen=14)
        self.on, self.held, self.n = False, 0, 0
        self.dither, self.k = np.random.default_rng(1).normal(0, .0008, 16384).astype(np.float32), 0
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.text, self.gen, self.busy, self.live = "", 0, False, False

    # ---- kulak ----
    def frame(self, pt: int, data: bytes) -> None:
        np = self.np
        x8 = self.dec[pt][np.frombuffer(data, np.uint8)]
        x = np.interp(np.arange(len(x8) * 2) / 2, np.arange(len(x8)), x8).astype(np.float32)
        self.buf = np.concatenate([self.buf, x / 32768])
        while len(self.buf) >= 512:
            w, self.buf = self.buf[:512], self.buf[512:]
            self.vad.accept_waveform(w + self.dither[self.k:self.k + 512])     # tam dijital sessizlik algılayıcıyı köreltiyor (ölçüldü: 2/60 kaçırma -> 0/60)
            self.k = (self.k + 512) % 16384
            pcm = (w * 32767).astype(np.int16).tobytes()
            hot = self.vad.is_speech_detected()
            while not self.vad.empty():
                self.vad.pop()
            if hot and not self.on:
                self.on, self.held = True, 0
                self.n += 1
                self.voice.start(f"tel{self.n}", self.talking)
                for p in self.pre:
                    self.voice.feed(p)
            if self.on:
                self.voice.feed(pcm)
                self.held += 1
                if self.held == 10 and self.talking:             # ~0,3 sn'dir konuşuyor: lafını kesti, sus
                    self.flush()
                if not hot or self.held > 800:
                    self.on = False
                    self.voice.end()
            self.pre.append(pcm)

    # ---- ağız ----
    @property
    def talking(self) -> bool:
        return bool(self.busy or not self.queue.empty() or (self.call and len(self.call.media.out) > FRAME))

    def flush(self) -> None:
        self.gen += 1
        self.text = ""
        while not self.queue.empty():
            self.queue.get_nowait()
        if self.call:
            self.call.media.out.clear()

    def say(self, text: str) -> None:
        self.queue.put_nowait(text)

    def token(self, t: str) -> None:
        self.text += t
        *done, self.text = _END.split(self.text)
        for s in done:
            self.say(s)

    def done(self) -> None:
        if self.text.strip():
            self.say(self.text)
        self.text = ""

    async def mouth(self) -> None:
        np = self.np
        while True:
            t, g = await self.queue.get(), self.gen
            t = re.sub(r"[*_`#>|]+|https?://\S+", " ", t).strip()
            if not re.search(r"\w", t):
                continue
            self.busy = True
            try:
                r = await self.app.tts.say(t, 1.0)
                pcm = await asyncio.to_thread(down8, np.frombuffer(base64.b64decode(r["pcm"]), np.int16), r["rate"])
                if g == self.gen and self.call:
                    self.call.media.out += self.enc[self.call.media.pt][pcm.astype(np.int32) + 32768].tobytes() + self.enc[self.call.media.pt][[32768]].tobytes() * 1200
            except ValueError as e:
                log.warning("telefonda seslendirilemedi: %s", e)
            finally:
                self.busy = False

    async def quiet(self, limit: float) -> None:
        end = time.monotonic() + limit
        while self.talking and time.monotonic() < end:
            await asyncio.sleep(.1)


class Phone:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "telefon.json"
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        self.set = {"on": raw.get("on") is True, "way": "numara" if raw.get("way") == "numara" else "linphone", "server": str(raw.get("server") or ""), "user": str(raw.get("user") or ""),
                    "target": str(raw.get("target") or ""), "tls": raw.get("tls") is True, "port": raw.get("port") if isinstance(raw.get("port"), int) else 0}
        self.log = [t for t in raw.get("log", []) if isinstance(t, (int, float))][-MAX_CALLS:]
        self.state, self.why, self.call, self.stop_ = "", "", None, asyncio.Event()
        self.app.gate.hosts["telefon"] = self.server

    @property
    def server(self) -> str:
        return "sip.linphone.org" if self.set["way"] == "linphone" else self.set["server"]

    def save(self) -> None:
        self.app.gate.hosts["telefon"] = self.server
        write_json(self._path, {**self.set, "log": self.log})
        self.tell()

    def tell(self) -> None:
        self.app.bus.publish("remind.changed", {}, src="telefon")

    def problem(self) -> str | None:
        s = self.set
        if not (s["user"] and s["target"] and self.server and self.app.cfg.get("GAMM_TELEFON_SIFRE")):
            return "telefon hesabı girilmemiş"
        if not importlib.util.find_spec("sherpa_onnx") or self.app.tts.problem():
            return "önce Türkçe sesi kur (Panel > GAMM)"
        if not self.app.stt.pick():
            return "önce Türkçe konuşma ve dinlemeyi kur ya da Seni anlama'yı Groq yap"
        return None if ALL <= self.app.gate.granted("telefon") else "telefon izni verilmemiş"

    def ready(self) -> bool:
        return self.set["on"] and not self.problem()

    def view(self) -> dict:
        return {**self.set, "server": self.server, "has_password": bool(self.app.cfg.get("GAMM_TELEFON_SIFRE")), "problem": self.problem() if self.set["on"] else None, "state": self.state, "why": self.why, "today": self._today()}

    def _today(self) -> int:
        return sum(time.time() - t < 86400 for t in self.log)

    def _set(self, state: str, why: str = "") -> None:
        self.state, self.why = state, why
        self.tell()

    async def connect(self, on_frame=lambda *a: None, on_end=lambda w: None):
        s = self.set
        return await self.app.egress.phone(self.server, s["user"], self.app.cfg.get("GAMM_TELEFON_SIFRE"), s["way"] == "linphone" or s["tls"], s["port"], s["target"], ALL, on_frame, on_end)

    async def ring(self, reason: str, classes: set[str] = frozenset({"chat"})) -> str:
        """-> konustu | reddetti | cevapsiz"""
        r = self.app.reminders
        if self.state:
            raise ValueError("Zaten bir arama sürüyor.")
        if p := self.problem():
            raise ValueError(p[0].upper() + p[1:] + ".")
        if self._today() >= MAX_CALLS:
            raise ValueError(f"Bugün {MAX_CALLS} kez aradım; daha fazla aramam.")
        self.log = [*self.log, time.time()][-MAX_CALLS:]
        self.stop_.clear()
        talk, jobs, subs, rid = Talk(self.app), [], [], f"tel{int(time.time())}"
        self._set("araniyor")
        self.save()
        try:
            talk.call = c = self.call = await self.connect(talk.frame, lambda w: self.stop_.set())
            await self._or_stop(c.dial(RING, lambda: self._set("caliyor")))
            self._set("gorusme")
            jobs = [asyncio.create_task(talk.mouth())]
            r.begin(rid, phone=True)
            await asyncio.sleep(.6)
            talk.say("Merhaba efendim, ben Gam. Orada mısınız?")
            heard = self.app.bus.open("voice.final")
            subs.append(heard)
            if not await self._someone(talk, heard):
                return "cevapsiz"
            for name in ("chat.token", "chat.done", "chat.user"):
                self.app.bus.on(name, handler=lambda ev, n=name: self._speak(talk, n, ev), name=f"tel-{name}")
            talk.live = True
            self.app.assistant.say(f"{reason.rstrip('.')}." + ("" if reason.endswith("?") else " Sizi dinliyorum."), classes=set(classes), aloud=True)
            end = time.monotonic() + MAX_TALK
            while not self.stop_.is_set() and r.talk == rid and time.monotonic() < end and ALL <= self.app.gate.granted("telefon"):
                await asyncio.sleep(.1)
            if not self.stop_.is_set() and ALL <= self.app.gate.granted("telefon"):
                await asyncio.sleep(.3)
                await talk.quiet(7)                              # vedası yarıda kesilmesin
            return "konustu"
        except SipError as e:
            self.why = str(e)
            log.info("arama: %s", e)
            if e.code == 603:
                return "reddetti"
            raise ValueError(f"Telefonuna ulaşamadım: {e}.") from None
        finally:
            talk.live = False
            if r.talk == rid:
                r.end()
            for s in subs:
                s.close()
            for j in jobs:
                j.cancel()
            talk.voice.cancel()
            if self.call:
                await self.call.close()
                m = self.call.media
                log.info("arama bitti: %d kare, %d kayıp", m.got, m.lost)
            self.call = None
            self._set("", self.why)

    async def _or_stop(self, coro):
        t, s = asyncio.ensure_future(coro), asyncio.ensure_future(self.stop_.wait())
        await asyncio.wait({t, s}, return_when=asyncio.FIRST_COMPLETED)
        s.cancel()
        if not t.done():
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            raise SipError("arama durduruldu", 487)
        return t.result()

    async def _someone(self, talk: Talk, heard) -> bool:
        """Biri konuşana kadar neden aradığını söyleme. Bu sırada duyulan, komut sayılmaz."""
        real, talk.voice.on_text = talk.voice.on_text, _nothing
        try:
            for turn in range(2):
                end = time.monotonic() + 9
                while time.monotonic() < end and not self.stop_.is_set():
                    try:
                        t = (await asyncio.wait_for(heard.get(), .3)).data["text"]
                    except asyncio.TimeoutError:
                        continue
                    if _MACHINE.search(fold(t)):
                        return False
                    if t.strip():
                        await talk.quiet(3)
                        return not self.stop_.is_set()
                if self.stop_.is_set():
                    return False
                if not turn:
                    talk.say("Sesimi duyuyor musunuz efendim?")
            return False
        finally:
            talk.voice.on_text = real

    @staticmethod
    def _speak(talk: Talk, name: str, ev):
        async def go():
            if talk.live:
                if name == "chat.token":
                    talk.token(ev.data["text"])
                elif name == "chat.done":
                    talk.done() if ev.data["status"] == "ok" else talk.flush()
                    if ev.data["status"] == "error":             # hatta sessizlik olmasın
                        talk.say("Şu an buna cevap veremedim efendim. Başka bir şey sorabilirsiniz.")
                else:
                    talk.flush()
        return go()

    def hangup(self) -> None:
        self.stop_.set()


async def _nothing(text: str) -> None:
    return None


def register(app) -> None:
    p = app.phone = Phone(app)

    async def on_privacy(ev):
        if p.state and not ALL <= app.gate.granted("telefon"):
            p.hangup()

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="telefon")
    app.starts.append(boot)

    async def stop():
        p.hangup()
        for _ in range(30):
            if not p.state:
                break
            await asyncio.sleep(.1)
    app.stops.append(stop)
    app.checks.append(("telefon", "Telefon araması", lambda: p.problem() if p.set["on"] else None))

    async def run(reason: str, classes=frozenset({"chat"})) -> None:
        try:
            if await p.ring(reason, classes) == "cevapsiz":
                app.assistant.say("Aradım ama telefonda kimse konuşmadı.")
        except (ValueError, PrivacyBlocked) as e:
            app.assistant.say(str(e))

    def now() -> str:
        if p.state:
            return "Zaten arıyorum efendim."
        if not p.set["on"] or (why := p.problem()):
            raise ToolError("telefon hazır değil: " + (why if p.set["on"] else "Panel > GAMM > Beni ara bölümünden bağla"))
        app.spawn(run("Beni istediğiniz için aradım"))
        return "Telefonunuzu arıyorum."
    app.tools.add(Tool("telefonu_ara", "Kullanıcının kendi telefonunu arar ve onunla konuşur", now, "agent.write", says=((r"(?:gamm[, ]+)?(?:telefonumu ara|(?:beni )?telefon(?:um)?dan (?:beni )?ara|cebimi ara|telefonumu çaldır)[.!?]*", lambda m: {}),), hint=r"telefon"))
    app.tools._says.sort(key=lambda x: x[2].name != "telefonu_ara")

    async def view(d):
        return p.view()

    async def setting(d):
        n = dict(p.set)
        if d.get("on") is False:
            p.set["on"] = False
            p.hangup()
            return p.save()
        n["way"] = "numara" if d.get("way") == "numara" else "linphone"
        clean = lambda v: re.sub(r"\s+", "", str(v or ""))
        n["user"] = re.sub(r"^sips?:|@.*$", "", clean(d.get("user", n["user"])))
        n["target"] = re.sub(r"^sips?:|@.*$", "", clean(d.get("target", n["target"])))
        n["server"], _, port = re.sub(r"^sips?:|/.*$", "", clean(d.get("server", n["server"]))).lower().partition(":")
        n["port"], n["tls"] = int(port) if port.isdigit() and 0 < int(port) < 65536 else 0, bool(d.get("tls", n["tls"]))
        if not re.fullmatch(r"[\w.+\-]{2,64}", n["user"]) or not re.fullmatch(r"[\w.+\-]{2,64}", n["target"]):
            raise ValueError("Kullanıcı adlarını boşluksuz, başında sip: olmadan yaz.")
        if n["way"] == "linphone" and n["user"].lower() == n["target"].lower():
            raise ValueError("İki ayrı hesap gerekir: biri GAMM'ın, biri telefonunun.")
        if n["way"] == "numara":
            t = re.sub(r"[.\-]", "", n["target"])
            n["target"] = t = "+90" + t[-10:] if re.fullmatch(r"(?:\+?90|0)?5\d{9}", t) else t
            if not re.fullmatch(r"\+\d{10,15}", t):
                raise ValueError("Numarayı ülke koduyla yaz, örneğin +905xxxxxxxxx.")
            if not re.fullmatch(r"(?=.{4,100}$)[a-z0-9\-]+(?:\.[a-z0-9\-]+)+", n["server"]):
                raise ValueError("SIP sunucusunun adresini yaz, örneğin sip.hizmet.com.")
        if d.get("password"):
            app.cfg.set_key("telefon", str(d["password"]))
        if (n["way"], n["server"]) != (p.set["way"], p.set["server"]):
            app.gate.revoke("telefon")                           # başka sunucu, yeni izin ister
        p.set = {**n, "on": False}
        p.save()
        enc = n["way"] == "linphone" or n["tls"]
        try:
            await consent.ask(app, "telefon", ALL, "GAMM telefonunu arayabilsin mi?", f"Görüşme {p.server} üzerinden geçer: senin sesin ve GAMM'ın söylediği her şey (adı geçen kişiler, notların dahil). "
                              + ("Ses şifreli gider, ama sunucu görüşmeyi yönlendirir. " if enc else "Bu hatta ses ŞİFRESİZ gider ve görüşme hizmetin tarifesinden ücretlenir. ") + "Yalnızca kaydettiğin tek hedef aranır.", once=False)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        try:
            c = await p.connect()                                # hesabı hemen dene: yanlış şifre şimdi anlaşılsın
            await c.close()
        except SipError as e:
            raise ValueError(f"Hesaba girilemedi: {e}.") from None
        p.set["on"] = True
        p.save()

    async def test(d):
        if p.state:
            raise ValueError("Zaten bir arama sürüyor.")
        if why := p.problem():
            raise ValueError(why)
        app.spawn(run("Deneme araması yapıyorum. Her şey yolunda efendim, biraz sohbet edebiliriz"))

    async def hangup(d):
        p.hangup()
    for n, f in (("view", view), ("set", setting), ("test", test), ("hangup", hangup)):
        app.command(f"phone.{n}", f)
