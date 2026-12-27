"""Arkadaş erişimi: erişim anahtarı verilen kişi, telefonundaki sayfadan yalnızca ders kısmını kullanır; cevapları bu bilgisayardaki GAMM hazırlar.

Her arkadaşın dersi, notu ve sayacı kendi klasöründedir; kullanıcının ekranına, sohbetine, bildirimine hiçbir şey düşmez. Groq ve Gemini anahtarları
bilgisayardan çıkmaz. Telefon PeerJS buluşma noktasında bulunur, konuşma iki cihaz arasında şifreli akar (arayüzdeki misafir.js taşır).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import re
import secrets
import shutil
import time
import zlib
from datetime import date
from types import SimpleNamespace

from ..brain import ders, notlar, ogretmen
from ..core.muhur import unpack
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from .web_ara import MEET

log = logging.getLogger("gamm.misafir")
PAGE = "https://berkcndan.github.io/GAMM/ders/"
MAX_GUESTS, MAX_BUSY, DAILY = 5, 4, 150
CLOUDS = ("groq", "gemini")
OPEN = {*(f"study.{n}" for n in "view plan lesson quiz move answer review solve explain timer set step wrong videos mock grade".split()), *(f"notes.{n}" for n in "list save drop check fix lesson pdf".split())}


def topic(key: str) -> str:
    """Buluşma adı anahtardan türer: arkadaşın yazacağı tek şey anahtardır."""
    return "gammders" + hashlib.sha256(f"gamm-ders|{key}".encode()).hexdigest()[:28]


class GuestBrain:
    """Aynı modeller, ayrı kapı: sınıf hep "misafir"dir, izin yoksa kullanıcıya sorulmaz, istek reddedilir."""
    def __init__(self, room):
        self.room, self.real = room, room.host.brain

    def __getattr__(self, n):
        return getattr(self.real, n)

    def pay(self) -> None:
        r, today = self.room, str(date.today())
        if not all("misafir" in self.real.gate.granted(n) for n in CLOUDS if not self.real.p[n].ready()):
            raise ValueError("Bilgisayarın sahibi bu erişimi şu an kapatmış.")
        r.used = [today, r.used[1] + 1 if r.used[0] == today else 1]
        if r.used[1] > DAILY:
            raise ValueError("Bugünlük soru hakkın doldu, yarın devam edelim.")

    async def ask(self, prompt: str, **kw) -> str:
        self.pay()
        return await self.real.ask(prompt, **{**kw, "needs": {"misafir"}, "only": True})

    async def _consent(self, name, ctx):
        self.pay()
        return {"misafir"} if "misafir" in self.real.gate.granted(name) else None


class Room:
    """Bir arkadaşın ders odası: ders modüllerinin gördüğü küçük uygulama. Kullanıcının araçları, kişileri, ekranı ve hafızası burada yoktur."""
    veri = "misafir"

    def __init__(self, host, g: dict):
        self.host, self.g, self.used = host, g, [str(date.today()), 0]
        folder = host.cfg.data / "misafir" / g["id"]
        folder.mkdir(parents=True, exist_ok=True)
        self.cfg = SimpleNamespace(data=folder, get=host.cfg.get)
        self.commands, self.starts, self.gate = {}, [], host.gate
        self.bus = SimpleNamespace(publish=lambda n, d, **kw: self.out({"e": n}), on=lambda *a, **k: None)
        self.assistant = SimpleNamespace(say=lambda t, **kw: self.out({"e": "say", "t": t}))
        self.egress, self.profile = SimpleNamespace(shell=None), SimpleNamespace(name=g["ad"])
        self.tools = SimpleNamespace(add=lambda *a, **k: None)
        self.brain = GuestBrain(self)
        self.task = None
        for m in (ders, ogretmen, notlar):
            m.register(self)
        self.study.tell()

    def command(self, name, fn) -> None:
        if name in OPEN:
            self.commands[name] = fn

    def out(self, d: dict) -> None:
        self.host.bus.publish("guest.out", {"g": self.g["id"], "m": d}, src="misafir")

    async def tick(self) -> None:
        while True:
            self.study.step()
            await asyncio.sleep(1)


class Guests:
    def __init__(self, app):
        self.app, self.path = app, app.cfg.data / "misafir.json"
        raw = read_json(self.path, [])
        self.items = [g for g in raw if isinstance(g, dict) and re.fullmatch(r"[0-9a-f]{12}", str(g.get("id"))) and re.fullmatch(r"[\w-]{43}", str(g.get("key")))] if isinstance(raw, list) else []
        self.rooms: dict[str, Room] = {}
        self.lines: dict[str, asyncio.Task] = {}
        self.send: dict[str, object] = {}
        self.busy: dict[str, int] = {}
        self.seen: dict[str, float] = {}
        self.token = secrets.token_hex(6)

    def save(self) -> None:
        write_json(self.path, self.items)

    def get(self, i) -> dict:
        g = next((g for g in self.items if g["id"] == i), None)
        if g is None:
            raise ValueError("Bu erişim silinmiş.")
        return g

    def room(self, g: dict) -> Room:
        if g["id"] not in self.rooms:
            r = self.rooms[g["id"]] = Room(self.app, g)
            r.task = self.app.spawn(r.tick())
        return self.rooms[g["id"]]

    def view(self) -> list[dict]:
        """Yalnızca kim ve açık mı: arkadaşın ne çalıştığı burada görünmez."""
        ok = {"account"} <= self.app.gate.granted("arkadas")
        return [{"id": g["id"], "ad": g["ad"], "on": g["on"], "hazir": g["id"] in self.send, "izin": ok, "kod": f"gamm_{g['key']}", "link": f"{PAGE}#k={g['key']}"} for g in self.items]

    def manage(self) -> None:
        ok = {"account"} <= self.app.gate.granted("arkadas")
        want = {g["id"]: g for g in self.items if g["on"] and ok}
        for i in [i for i in self.lines if i not in want]:
            self.lines.pop(i).cancel()
            self.send.pop(i, None)
            self.app.bus.publish("guest.end", {"g": i}, src="misafir")
            if r := self.rooms.pop(i, None):
                r.task.cancel()
        for i, g in want.items():
            if i not in self.lines or self.lines[i].done():
                self.lines[i] = self.app.spawn(self.listen(g))

    async def listen(self, g: dict) -> None:
        slow, t = 2.0, topic(g["key"])
        while True:
            try:
                async with self.app.egress.websocket("arkadas", f"{MEET}&id={t}p&token={self.token}", {"account"}) as (send, ws):
                    beat = asyncio.create_task(self._beat(send))
                    try:
                        async for raw in ws:
                            m = json.loads(raw)
                            if m.get("type") == "OPEN":
                                self.send[g["id"]], slow = send, 2.0
                            elif m.get("type") in ("ID-TAKEN", "ERROR"):
                                raise ValueError(str(m)[:120])
                            elif m.get("type") == "OFFER" and str(m.get("src")).startswith(f"{t}t"):
                                self.offer(g, str(m["src"]), m.get("payload"))
                    finally:
                        beat.cancel()
                        if self.send.get(g["id"]) is send:
                            self.send.pop(g["id"])
            except PrivacyBlocked:
                return
            except Exception as e:                               # ağ kopması: aralık açılarak yeniden denenir
                log.info("arkadaş hattı: %r", e)
            await asyncio.sleep(slow)
            slow = min(60.0, slow * 1.6)

    @staticmethod
    async def _beat(send) -> None:
        while True:
            await asyncio.sleep(5)
            await send('{"type":"HEARTBEAT"}')

    def offer(self, g: dict, src: str, p) -> None:
        """Telefonun bağlantı teklifi. Mührü bu anahtarla açılmayan arayüze ulaşmaz."""
        now = time.time()
        self.seen = {k: t for k, t in self.seen.items() if now - t < 1800}
        try:
            meta = p["metadata"]
            cid = str(meta["id"])
            if not re.fullmatch(r"[0-9a-f]{16}", cid) or cid in self.seen or len(self.seen) > 200 or len(json.dumps(p)) > 60_000:
                raise ValueError("tekrar ya da biçim")
            m = unpack(g["key"], str(meta["z"]), cid, "t")
            if abs(now - float(m["an"]) / 1000) > 900:
                raise ValueError("eski")
        except (ValueError, KeyError, TypeError, zlib.error) as e:
            log.warning("tanınmayan ders bağlantısı atıldı: %s", e)
            return
        self.seen[cid] = now
        self.app.bus.publish("guest.offer", {"g": g["id"], "c": cid, "key": g["key"], "src": src, "payload": p}, src="misafir")


def register(app) -> None:
    w = app.guests = Guests(app)

    async def on_privacy(ev):
        w.manage()

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="misafir")
        w.manage()
    app.starts.append(boot)

    async def view(d):
        return w.view()

    async def add(d):
        ad = " ".join(str(d.get("ad") or "").split())[:40]
        if not ad:
            raise ValueError("Arkadaşının adını yaz.")
        if len(w.items) >= MAX_GUESTS:
            raise ValueError(f"En çok {MAX_GUESTS} kişiye erişim verebilirsin; önce birini sil.")
        if app.gate.lock:
            raise ValueError("Gizlilik kilidi açık.")
        a = await app.approvals.ask(f"{ad} ders kısmını telefonundan kullansın mı?", f"{ad}, vereceğin anahtarla yalnızca ders ekranını kullanır; dosyalarına, mesajlarına, ekranına ve sohbetine erişemez. "
                                    "Ders soruları ve yüklediği soru fotoğrafları senin Groq ve Gemini hesabınla cevaplanır, yani senin kotandan düşer (günde en çok "
                                    f"{DAILY} istek). GAMM açıkken bilgisayarın PeerJS buluşma sunucusuna bağlı kalır; bağlanırken PeerJS, Cloudflare ve Google sunucuları IP adresini görür, içeriği göremez.",
                                    [("yes", "Evet, anahtar ver"), ("deny", "Hayır")], kind="privacy")
        if a.choice != "yes":
            raise ValueError("Anahtar oluşturulmadı.")
        w.items.append({"id": secrets.token_hex(6), "ad": ad, "key": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="), "on": True})
        w.save()
        for n in CLOUDS:
            app.gate.grant(n, {"misafir"}, "always")
        app.gate.grant("arkadas", {"account"}, "always")
        w.manage()
        return w.view()

    async def set_(d):
        w.get(d["id"])["on"] = d.get("on") is True
        w.save()
        w.manage()
        return w.view()

    async def drop(d):
        """Anahtar geçersiz olur, arkadaşın bu bilgisayardaki ders kaydı silinir."""
        g = w.get(d["id"])
        w.items.remove(g)
        w.save()
        w.manage()
        shutil.rmtree(app.cfg.data / "misafir" / g["id"], ignore_errors=True)
        if not w.items:
            for n in CLOUDS:
                app.gate.revoke(n, {"misafir"})
            app.gate.revoke("arkadas")
        return w.view()

    async def answer(d):
        g = w.get(d["g"])
        if (s := w.send.get(g["id"])) and str(d["src"]).startswith(topic(g["key"]) + "t"):
            await s(json.dumps({"type": "ANSWER", "dst": str(d["src"]), "payload": d["payload"]}))

    async def run(d):
        """Telefondan gelen tek istek. Yalnızca ders komutları; hata metni telefona döner, burada görünmez."""
        g, name = w.get(d["g"]), str(d.get("c"))
        if not g["on"]:
            return {"x": "Bu erişim kapalı."}
        fn = w.room(g).commands.get(name)
        if fn is None:
            return {"x": "Bu, telefondan yapılamıyor."}
        if w.busy.get(g["id"], 0) >= MAX_BUSY:
            return {"x": "Önceki isteğin sürüyor, biraz bekle."}
        w.busy[g["id"]] = w.busy.get(g["id"], 0) + 1
        try:
            return {"r": await fn(d["d"] if isinstance(d.get("d"), dict) else {})}
        except (ValueError, KeyError, TypeError, IndexError, PrivacyBlocked) as e:
            return {"x": str(e) if type(e) is ValueError else "Olmadı, bir daha dene."}
        finally:
            w.busy[g["id"]] -= 1
    for n, f in (("view", view), ("add", add), ("set", set_), ("drop", drop), ("answer", answer), ("run", run)):
        app.command(f"guest.{n}", f)
