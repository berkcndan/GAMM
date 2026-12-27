"""Bileşenleri bağlayan tek yer (composition root). İş mantığı içermez."""
from __future__ import annotations

import asyncio
import base64
import logging
import time
from typing import Any, Awaitable, Callable

import httpx

from ..brain import basics
from ..brain.assistant import Assistant
from ..brain.brain import ROUTES, Brain
from ..brain.providers import Gemini, Groq, Ollama
from ..brain.quota import Quota
from ..memory.archive import Archive
from ..memory.keeper import Keeper
from ..memory.profile import Profile
from ..voice import tasarruf
from ..voice.session import VoiceSession
from ..voice.stt import GroqWhisper, LocalWhisper, Stt
from ..voice.tts import LocalTts
from ..voice.uyan import Wake, valid
from .approvals import Approvals
from .bus import Bus
from .config import KEYS, Config
from .egress import Egress
from .permissions import Permissions
from .persona import PRESETS, SLIDERS, Persona
from .prefs import CHOICES, Prefs
from .privacy import CLASSES, PrivacyGate
from .telemetri import Telemetry
from .tools import Tools

log = logging.getLogger("gamm.app")


class App:
    def __init__(self, cfg: Config, transport: httpx.AsyncBaseTransport | None = None):
        d = cfg.data
        self.cfg, self.bus = cfg, Bus()
        self.gate = PrivacyGate(d, self.bus)
        self.egress = Egress(self.gate, transport)
        self.approvals = Approvals(self.bus)
        self.perms = Permissions(d, self.bus, self.approvals)
        self.tools = Tools(self.perms)
        self.persona, self.prefs = Persona(d, self.bus), Prefs(d, self.bus)
        self.archive = Archive(d)
        self.profile = Profile(d, self.bus, lambda c, why: self.archive.add_note(f"{c['text']} ({why})", "faded"))
        self.quota = Quota(d, cfg)
        self.brain = Brain(self.bus, self.gate, self.egress, self.approvals, self.quota, Groq(cfg), Gemini(cfg), Ollama(cfg))
        if cfg.get("GAMM_ROUTE") in ROUTES:
            self.brain.route = cfg.get("GAMM_ROUTE")
        self.assistant = Assistant(self.bus, self.brain, self.archive, self.profile, self.persona, self.tools)
        self.telemetry = Telemetry(d)
        self.brain.meter = lambda **k: self.telemetry.add(profile=self.assistant.mode_name, **k)
        # eklentilerin bağlandığı uçlar (gamm/eklenti.py)
        self.checks: list[tuple[str, str, Callable[[], str | None]]] = []
        self.stream = self.stream_event = self.look_first = self.teacher = None      # yayin.py, ekran.py ve ekran_ders.py bağlar
        self.workers = None                                      # açılışta hazırlanan işçiler (core/isci.py)
        self.starts: list[Callable[[], Awaitable[None]]] = []
        self.stops: list[Callable[[], Awaitable[None]]] = []
        self.hellos: dict[str, Callable[[], Any]] = {}
        basics.register(self)
        self.tts = LocalTts(cfg, lambda: self.prefs.value["voice"])
        self.wake = Wake(self.prefs, self.bus)
        self.stt = Stt(cfg, LocalWhisper(cfg), GroqWhisper(cfg, self.gate, self.egress, self.approvals, self.assistant.recent_for), first=lambda: self.prefs.value["stt"])
        self.keeper = Keeper(self.archive, self.profile, self.brain.local_text)
        self._bg: list[asyncio.Task] = []
        self.commands: dict[str, Callable[[dict], Awaitable[Any]]] = {
            n[4:].replace("__", "."): getattr(self, n) for n in dir(self) if n.startswith("cmd_")}

    def command(self, name: str, fn: Callable[[dict], Awaitable[Any]]) -> None:
        if name in self.commands:
            raise ValueError(f"komut iki kez tanımlandı: {name}")
        self.commands[name] = fn

    def spawn(self, coro) -> asyncio.Task:
        """Arka plan işi: kapanışta iptal edilir, hatası günlüğe düşer."""
        t = asyncio.create_task(coro)
        self._bg.append(t)

        def done(t: asyncio.Task) -> None:
            if t in self._bg:
                self._bg.remove(t)
            if not t.cancelled() and t.exception():
                log.error("arka plan işi", exc_info=t.exception())
        t.add_done_callback(done)
        return t

    async def start(self) -> None:
        self.bus.bind(asyncio.get_running_loop())
        if self.workers:                                         # her şeyden önce: döngü kendi işçisini başlatmasın
            asyncio.get_running_loop().set_default_executor(self.workers)
        await self.brain.probe(force=True)
        self.spawn(self.keeper.run())
        self.spawn(self._watch())
        self.spawn(self._ready())
        self.spawn(tasarruf.watch((self.tts, self.stt.engines[0])))
        for fn in self.starts:
            try:
                await fn()
            except Exception:
                log.exception("eklenti başlatılamadı")

    async def stop(self) -> None:
        await self.assistant.cancel()
        for fn in self.stops:
            try:
                await fn()
            except Exception:
                log.exception("eklenti kapatılamadı")
        bg = list(self._bg)
        for t in bg:
            t.cancel()
        await asyncio.gather(*bg, return_exceptions=True)
        await self.bus.close()
        await self.egress.aclose()
        self.archive.close()
        self.telemetry.close()

    async def _ready(self) -> None:
        """Açılışta arkada, sırayla: önce konuşma sesi, mikrofon son günlerde kullanıldıysa dinleme modeli."""
        await asyncio.sleep(.5)
        mic = self.cfg.data / "mikrofon"
        try:
            await self.tts.warm()
            if self.wake.on or (mic.exists() and time.time() - mic.stat().st_mtime < 7 * 86400):
                await self._listen_ready()
        except Exception as e:                                   # hazırlık başarısızsa ilk kullanımda yeniden denenir
            log.warning("ses hazırlanamadı: %r", e)

    async def _listen_ready(self) -> None:
        if self.wake.on or self.stt.pick() is self.stt.engines[0]:      # Groq seçiliyse büyük model boşuna yüklenmez
            await self.stt.engines[0].warm()

    async def _watch(self) -> None:
        last = None
        while True:
            await self.brain.probe()
            now = self.health()
            if now != last:
                self.bus.publish("health.changed", {"items": now}, src="health")
                last = now
            await asyncio.sleep(20)

    def voice(self) -> VoiceSession:
        s = VoiceSession(self.bus, self.stt, self.assistant.submit, self.assistant.cancel, lambda: self.assistant.last_reply, self.assistant.recent, self.wake, lambda t: self.assistant.say(t, aloud=True))
        s.decide = lambda t: self.approvals.remote() and self.approvals.by_voice(t)
        return s

    def health(self) -> list[dict]:
        """Temel sağlık: bileşen başına tek satır."""
        try:
            self.archive.sessions(1)
            db = None
        except Exception as e:
            db = str(e)
        rows = [{"id": "archive", "label": "Arşiv", "problem": db}]
        rows += [{"id": p["id"], "label": p["label"], "problem": p["problem"]} for p in self.brain.status()["providers"]]
        return rows + [{"id": "stt", "label": "Ses tanıma", "problem": self.stt.problem()},
                       {"id": "tts", "label": "Yerel konuşma sesi", "problem": self.tts.problem()},
                       *({"id": i, "label": l, "problem": fn()} for i, l, fn in self.checks)]

    def hello(self) -> dict:
        s = self.assistant.session
        return {"session": s, "messages": self.archive.messages(s, 200) if s else [], "prefs": self.prefs.value,
                "choices": CHOICES, "privacy": self.gate.snapshot(), "brain": self.brain.status(),
                "approvals": self.approvals.pending(), "health": self.health(), "tts": self.tts.problem() is None, "wake": self.wake.view(),
                **{k: fn() for k, fn in self.hellos.items()},
                "persona": {"value": self.persona.value, "sliders": SLIDERS, "presets": {k: v["label"] for k, v in PRESETS.items()}}}

    # ---- arayüz komutları: cmd_a__b == "a.b" ----
    async def cmd_chat__send(self, d):
        a = d.get("attach")                    # yalnızca arayüzde görünen, kullanıcının iliştirdiği metin
        if a is not None:
            a = {"cls": "screen", "label": str(a["label"])[:80], "text": str(a["text"])[:8000]}
        text = str(d.get("text") or "")
        if pics := [str(i) for i in (d.get("images") or [])[:3]]:
            if any(len(i) > 5_000_000 or not base64.b64decode(i, validate=True)[:4].startswith((b"\xff\xd8", b"\x89PNG")) for i in pics):
                raise ValueError("Görsel okunamadı.")
            a = {"cls": "gorsel", "images": pics}
            text = text.strip() or "Bu görselde ne var? Yazı varsa oku."
        await self.assistant.submit(text, a)

    async def cmd_chat__stop(self, d):
        await self.assistant.cancel()

    async def cmd_chat__new(self, d):
        await self.assistant.new_session()

    async def cmd_approval__answer(self, d):
        return self.approvals.answer(str(d["id"]), str(d["choice"]), [str(x) for x in d.get("extra", [])])

    async def cmd_archive__list(self, d):
        q = str(d.get("q", "")).strip()
        return {"hits": self.archive.search(q, 40)} if q else {"sessions": self.archive.sessions()}

    async def cmd_archive__open(self, d):
        return await self.assistant.open_session(int(d["id"]))

    async def cmd_session__export(self, d):
        """Başka cihazda sürdürmek için. Dosyayı arayüz parolayla şifreler; çekirdek ağa bir şey açmaz."""
        sid = int(d.get("id") or self.assistant.session or 0)
        msgs = self.archive.messages(sid, 2000)
        if not msgs:
            raise ValueError("Taşınacak sohbet yok.")
        return {"gamm": 1, "messages": [{k: m[k] for k in ("role", "text", "ts", "status", "classes", "provider")} for m in msgs]}

    async def cmd_session__import(self, d):
        msgs = [m for m in d["data"].get("messages", [])[:5000] if isinstance(m, dict) and m.get("role") in ("user", "assistant") and str(m.get("text", "")).strip()] if isinstance(d.get("data"), dict) else []
        if not msgs:
            raise ValueError("Bu dosyada sohbet yok.")
        await self.assistant.cancel()
        sid = self.archive.new_session()
        for m in msgs:                                       # tanınmayan veri sınıfı en sıkı sınıfa çevrilir
            cls = {c for c in str(m.get("classes", "")).split(",") if c in CLASSES} or {"archive"}
            self.archive.add_message(sid, m["role"], str(m["text"])[:20000], status="cancelled" if m.get("status") == "cancelled" else "ok", classes=cls, provider=str(m.get("provider") or "")[:20] or None)
        return {"id": sid, "messages": await self.assistant.open_session(sid)}

    async def cmd_archive__delete(self, d):
        if not await self.perms.allow("memory.delete", "user", "Bu sohbet kalıcı olarak silinecek."):
            return False
        if self.assistant.session == int(d["id"]):
            await self.assistant.new_session()
        self.archive.delete_session(int(d["id"]))
        self.bus.publish("memory.changed", {"what": "archive"})
        return True

    async def cmd_memory__view(self, d):
        return {"name": self.profile.name, "cards": self.profile.view(), "notes": self.archive.notes()}

    async def cmd_memory__add(self, d):
        text, kind = str(d["text"]).strip(), str(d["kind"])
        if not text:
            return
        if kind in ("note", "decision"):
            self.archive.add_note(text, kind)
            self.bus.publish("memory.changed", {"what": "notes"})
        else:
            self.profile.learn(kind, text, source="told")

    async def cmd_memory__pin(self, d):
        self.profile.pin(str(d["id"]), bool(d["on"]))

    async def cmd_memory__delete(self, d):
        """Panelde silme düğmesi açık bir kullanıcı eylemidir; ikinci onay yine de istenir."""
        if not await self.perms.allow("memory.delete", "user", str(d.get("label", ""))[:200]):
            return False
        if d.get("what") == "note":
            self.archive.delete_note(int(d["id"]))
            self.bus.publish("memory.changed", {"what": "notes"})
            return True
        return self.profile.remove(str(d["id"]))

    async def cmd_persona__set(self, d):
        return self.persona.update(d)

    async def cmd_prefs__set(self, d):
        if "wake_phrase" in d:
            d = {**d, "wake_phrase": valid(d["wake_phrase"])}
        v = self.prefs.update(d)
        self.wake.report()
        return v

    async def cmd_privacy__view(self, d):
        return {"privacy": self.gate.snapshot(), "audit": self.gate.audit(), "permissions": self.perms.table(),
                "brain": self.brain.status(), "health": self.health()}

    async def cmd_privacy__lock(self, d):
        self.gate.set_lock(bool(d["on"]))

    async def cmd_privacy__grant(self, d):
        self.gate.grant(str(d["dest"]), {str(c) for c in d["classes"]}, str(d["scope"]))

    async def cmd_privacy__revoke(self, d):
        self.gate.revoke(str(d["dest"]), {str(c) for c in d["classes"]} if d.get("classes") else None)

    async def cmd_privacy__ask_again(self, d):
        self.gate.ask_again(str(d["dest"]))

    async def cmd_voice__say(self, d):
        return await self.tts.say(str(d["text"]), float(d.get("speed", 1)), str(d.get("voice") or ""))

    async def cmd_voice__warm(self, d):
        (self.cfg.data / "mikrofon").touch()
        await self.tts.warm()
        await self._listen_ready()

    async def cmd_permission__set(self, d):
        return self.perms.set(str(d["action"]), str(d["level"]))

    async def cmd_route__set(self, d):
        if d["route"] not in ROUTES:
            raise ValueError("geçersiz rota")
        self.brain.route = d["route"]
        return self.brain.status()

    async def cmd_key__set(self, d):
        if d["provider"] not in KEYS:
            raise ValueError("geçersiz sağlayıcı")
        self.cfg.set_key(d["provider"], str(d["value"]))
        self.quota.reset(d["provider"])
        self.bus.publish("settings.changed", {"what": "keys"})
        return self.brain.status()

    async def cmd_camera__request(self, d):
        return await self.perms.allow("camera.open", "user", "Kamera açılacak. Görüntü bu bilgisayardan çıkmaz.")

    async def cmd_visual__report(self, d):
        self.bus.publish("visual.status", {"part": str(d["part"])[:20], "ok": bool(d["ok"]), "why": str(d.get("why", ""))[:200]}, src="ui")
