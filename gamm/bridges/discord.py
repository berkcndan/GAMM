"""Discord köprüsü: KENDİ botun, kendi anahtarın. Mesaj metinleri yalnızca bellekte durur, diske yazılmaz.

Gateway v10'un gereken en küçük parçası. Yalnızca seçtiğin kanallar dinlenir. Gönderim her zaman onay ister ve
onay, gönderilecek metnin birebir özetine bağlıdır.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections import deque
from datetime import datetime

import httpx

from ..core import consent
from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError
from ..memory.karakter import study
from .common import draft, summarize

log = logging.getLogger("gamm.discord")
GATEWAY, API = "wss://gateway.discord.gg/?v=10&encoding=json", "https://discord.com/api/v10"
INTENTS = 1 | 1 << 9 | 1 << 12 | 1 << 15           # sunucular, sunucu mesajları, özel mesaj, mesaj içeriği
FATAL = {4004: "bot anahtarı geçersiz", 4013: "izin isteği geçersiz",
         4014: "Discord geliştirici sayfasında botun “Message Content Intent” ayarı kapalı"}


class Discord:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "discord.json"
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        self.enabled = raw.get("enabled") is True
        self.listen: set[str] = {str(x) for x in raw.get("listen", [])}
        self.state, self.why, self.me = "off", "", ""
        self.channels: dict[str, dict] = {}
        self.recent: dict[str, deque] = {}
        self._task: asyncio.Task | None = None
        self._ws = None

    def _set(self, state: str, why: str = "") -> None:
        self.state, self.why = state, why
        self.app.bus.publish("bridge.status", {"bridge": "discord", "state": state, "why": why}, src="discord")

    def save(self) -> None:
        write_json(self._path, {"enabled": self.enabled, "listen": sorted(self.listen)})

    def problem(self) -> str | None:
        return self.why or "bağlanıyor" if self.enabled and self.state != "on" else None

    # ---- bağlantı ----
    def start(self) -> None:
        if self.enabled and not (self._task and not self._task.done()):
            self._task = self.app.spawn(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._task = None
        self._set("off")

    async def _run(self) -> None:
        wait = 1.0
        while self.enabled:
            if not self.app.cfg.key("discord"):
                return self._set("error", "bot anahtarı girilmemiş")
            self._set("connecting")
            try:
                await consent.ask(self.app, "discord", {"bot"}, "Discord'a bağlanılsın mı?", "Botun Discord'a bağlanır ve seçtiğin kanalları okur.", once=False)
                await self._session()
                wait = 1.0
            except PrivacyBlocked as e:
                return self._set("error", f"izin yok: {e.reason}")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                code = getattr(getattr(e, "rcvd", None), "code", None)
                if code in FATAL:
                    return self._set("error", FATAL[code])
                log.warning("bağlantı koptu: %r", e)
                self._set("connecting", f"yeniden bağlanıyor ({type(e).__name__})")
            finally:
                self._ws = None
            await asyncio.sleep(wait + random.random())
            wait = min(wait * 2, 120)

    async def _session(self) -> None:
        async with self.app.egress.websocket("discord", GATEWAY, {"bot"}) as (send, ws):
            self._ws, seq, beat = ws, None, None

            async def heart(every: float) -> None:
                await asyncio.sleep(every * random.random())
                while True:
                    await send(json.dumps({"op": 1, "d": seq}))
                    await asyncio.sleep(every)
            try:
                async for raw in ws:
                    m = json.loads(raw)
                    if m.get("s") is not None:
                        seq = m["s"]
                    op = m.get("op")
                    if op == 10:
                        beat = asyncio.create_task(heart(m["d"]["heartbeat_interval"] / 1000))
                        await send(json.dumps({"op": 2, "d": {"token": self.app.cfg.key("discord"), "intents": INTENTS,
                                                              "properties": {"os": "gamm", "browser": "gamm", "device": "gamm"}}}))
                    elif op == 1:
                        await send(json.dumps({"op": 1, "d": seq}))
                    elif op in (7, 9):
                        return
                    elif op == 0:
                        self.dispatch(m.get("t"), m.get("d") or {})
                    if beat and beat.done():
                        beat.result()
            finally:
                if beat:
                    beat.cancel()

    def dispatch(self, kind: str, d: dict) -> None:
        if kind == "READY":
            self.me = str(d["user"]["id"])
            self._set("on")
        elif kind == "GUILD_CREATE":
            for c in d.get("channels", []):
                if c.get("type") in (0, 5):
                    self.channels[str(c["id"])] = {"name": str(c["name"])[:80], "guild": str(d.get("name", ""))[:80]}
            self.app.bus.publish("bridge.status", {"bridge": "discord", "state": self.state}, src="discord")
        elif kind == "MESSAGE_CREATE":
            self.take(d)

    def take(self, d: dict, live: bool = True) -> None:
        cid, a = str(d.get("channel_id")), d.get("author") or {}
        dm = not d.get("guild_id") and live
        if a.get("bot") or not d.get("content") or (cid not in self.listen and not dm):
            return
        if dm:
            self.channels.setdefault(cid, {"name": f"özel: {a.get('username', '?')}", "guild": ""})
        who = str(a.get("global_name") or a.get("username") or "?")[:60]
        try:
            ts = datetime.fromisoformat(d["timestamp"]).timestamp()
        except (KeyError, ValueError):
            ts = time.time()
        self.recent.setdefault(cid, deque(maxlen=200)).append((ts, who, str(d["content"])[:2000]))
        if live:
            if ppl := getattr(self.app, "people", None):
                ppl.add("discord", str(a.get("id")), who, d["content"], ts)
            if any(str(m.get("id")) == self.me for m in d.get("mentions", [])) or dm:
                self.app.bus.publish("bridge.message", {"bridge": "discord", "who": who, "where": self.channels[cid]["name"]}, src="discord")

    # ---- REST ----
    async def rest(self, method: str, path: str, classes: set[str], body: dict | None = None, ticket=None):
        raw = json.dumps(body, ensure_ascii=False).encode() if body is not None else b""
        try:
            async with self.app.egress.open(Request("discord", API + path, raw, {"Authorization": f"Bot {self.app.cfg.key('discord')}",
                                            "Content-Type": "application/json", "User-Agent": "DiscordBot (https://localhost, 2.0)"}, method), classes, timeout=10, ticket=ticket) as r:
                data = await r.aread()
                if r.status_code >= 300:
                    raise ValueError({401: "bot anahtarı geçersiz", 403: "botun bu kanalda yetkisi yok", 429: "Discord hız sınırı, biraz sonra dene"}.get(r.status_code, f"Discord hatası: HTTP {r.status_code}"))
                return json.loads(data) if data else None
        except httpx.HTTPError as e:
            raise ValueError(f"Discord'a ulaşılamadı ({type(e).__name__})") from None

    def find(self, name: str) -> str:
        n = fold(name).strip(" #")
        hit = [i for i, c in self.channels.items() if fold(c["name"]) == n] or [i for i, c in self.channels.items() if n and n in fold(c["name"])]
        if not hit:
            raise ValueError(f"“{name}” adlı kanal yok" if self.channels else "Discord bağlı değil")
        if len(hit) > 1:
            raise ValueError("Birden çok kanal eşleşti: " + ", ".join(f"{self.channels[i]['guild']} #{self.channels[i]['name']}" for i in hit[:5]))
        return hit[0]

    async def set_listen(self, cid: str, on: bool) -> None:
        if on and cid in self.channels:
            self.listen.add(cid)
            self.save()
            if self.state == "on" and cid not in self.recent:                  # son 50 mesaj; yalnızca belleğe
                for m in reversed(await self.rest("GET", f"/channels/{int(cid)}/messages?limit=50", {"bot"}) or []):
                    self.take(m, live=False)
        elif not on:
            self.listen.discard(cid)
            self.recent.pop(cid, None)
            self.save()

    def text(self, cid: str) -> str:
        return "\n".join(f"{who}: {t}" for _, who, t in self.recent.get(cid, ()))

    async def deliver(self, cid: str, text: str) -> None:
        """YALNIZCA onaydan sonra çağrılır. Bilet, onaylanan gövdeye bağlıdır; toplu bildirim (@everyone) kapalıdır."""
        body = {"content": text[:2000], "allowed_mentions": {"parse": []}}
        t = self.app.gate.ticket("discord", {"chat"}, json.dumps(body, ensure_ascii=False).encode())
        await self.rest("POST", f"/channels/{int(cid)}/messages", {"chat"}, body, t)

    def view(self) -> dict:
        return {"enabled": self.enabled, "state": self.state, "why": self.why, "has_key": bool(self.app.cfg.key("discord")),
                "channels": [{"id": i, **c, "on": i in self.listen, "count": len(self.recent.get(i, ()))} for i, c in sorted(self.channels.items(), key=lambda x: (x[1]["guild"], x[1]["name"]))]}


def register(app) -> None:
    d = app.discord = Discord(app)
    app.checks.append(("discord", "Discord", d.problem))
    app.stops.append(d.stop)

    async def boot():                                           # açılışta soru penceresi çıkarma: kalıcı izin yoksa bekle
        if d.enabled and {"bot"} <= app.gate.granted("discord"):
            d.start()
        elif d.enabled:
            d._set("error", "bağlanmak için Köprüler panelinden yeniden aç")
    app.starts.append(boot)

    async def summary(kanal: str) -> str:
        try:
            cid = d.find(kanal)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return await summarize(app, d.text(cid), f"Discord #{d.channels[cid]['name']}")

    async def send(kanal: str, metin: str) -> str:
        try:
            cid = d.find(kanal)
            await d.deliver(cid, metin)
        except (ValueError, PrivacyBlocked) as e:
            raise ToolError(str(e)) from None
        return f"#{d.channels[cid]['name']} kanalına gönderildi."
    kanal = {"kanal": ("string", "Kanal adı")}
    app.tools.add(
        Tool("discord_ozet", "Dinlenen Discord kanalının son mesajlarını özetler", summary, "msg.read", kanal, ("kanal",),
             ((r"(?:discord(?:['’]?da)?\s+)#?(.+?)(?:\s+kanalını)? özetle[.!?]*", lambda m: {"kanal": m[1]}),), hint=r"discord", yields=frozenset({"chat", "contact"})),
        Tool("discord_gonder", "Discord kanalına mesaj gönderir (kullanıcı her seferinde onaylar)", send, "msg.send", {**kanal, "metin": ("string", "Gönderilecek metin")}, ("kanal", "metin"),
             ((r"discord(?:['’]?da)?\s+#?([\w-]+)(?:\s+kanalına)? (?:yaz|gönder)\s*[:,]\s*(.+)", lambda m: {"kanal": m[1], "metin": m[2]}),), hint=r"discord",
             detail=lambda a: f"Discord #{a['kanal']} kanalına gidecek:\n{a['metin']}"))

    async def enable(x):
        d.enabled = bool(x["on"])
        d.save()
        if d.enabled:
            d.start()
        else:
            await d.stop()

    async def listen(x):
        await d.set_listen(str(x["id"]), bool(x["on"]))

    async def read(x):
        if not await app.perms.allow("msg.read", "user", "Kanal mesajları gösterilecek."):
            raise ValueError("Mesaj okuma izni kapalı.")
        return [{"ts": t, "who": w, "text": m} for t, w, m in d.recent.get(str(x["id"]), ())]

    async def do_send(x):
        cid, text = str(x["id"]), str(x["text"]).strip()[:2000]
        if not text or cid not in d.channels:
            raise ValueError("kanal ya da metin eksik")
        c = d.channels[cid]
        if not await app.perms.allow("msg.send", "user", f"Discord · {c['guild']} #{c['name']}", preview=text, kind="send"):
            return False
        await d.deliver(cid, text)
        return True

    async def view(x):
        return d.view()

    async def summ(x):
        return await summarize(app, d.text(str(x["id"])), f"Discord #{d.channels[str(x['id'])]['name']}")

    async def study_(x):
        return await study(app, "discord", [(w, t, ts) for ts, w, t in d.recent.get(str(x["id"]), ())], str(x.get("who", "")))

    async def write(x):
        return await draft(app, d.text(str(x["id"])), str(x.get("ask", "")))
    for n, f in (("view", view), ("enable", enable), ("listen", listen), ("read", read), ("send", do_send), ("summary", summ), ("draft", write), ("study", study_)):
        app.command(f"discord.{n}", f)
