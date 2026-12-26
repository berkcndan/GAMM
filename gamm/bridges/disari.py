"""Dışarıdayken haber ver: bilgisayarın başında değilsen hatırlatmalar, sana yazanlar ve ajan raporları telefonuna gider.

Dışarıda sayılman: "ben çıkıyorum" demen ya da bilgisayara bir süre dokunmaman. İçerik karekoddaki anahtarla mühürlenir; aradaki bildirim
sunucusu okuyamaz. Başkalarının mesaj metni hiç gönderilmez, yalnızca kimin nereden yazdığı.
"""
from __future__ import annotations

import logging
import secrets
import sys
import time

from ..core import consent
from ..core.muhur import pack
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool

log = logging.getLogger("gamm.disari")
CLS = {"query", "chat", "contact"}
SAME, LIMIT, BACK = 300.0, 60, 120.0                             # aynı kişiden 5 dakikada bir, günde en çok 60 haber


def idle() -> float | None:
    """Klavye ve fareye kaç saniyedir dokunulmadı? Yalnızca Windows."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Info(ctypes.Structure):
        _fields_ = [("size", w.UINT), ("time", w.DWORD)]
    i, u, k = Info(ctypes.sizeof(Info)), ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k.GetTickCount.restype = w.DWORD
    return ((k.GetTickCount() - i.time) & 0xFFFFFFFF) / 1000 if u.GetLastInputInfo(ctypes.byref(i)) else None


class Away:
    def __init__(self, app):
        self.app, self.path = app, app.cfg.data / "disari.json"
        d = read_json(self.path, {}, use_backup=False)
        d = d if isinstance(d, dict) else {}
        self.set = {"on": d.get("on") is True, "minutes": d["minutes"] if d.get("minutes") in (2, 5, 15, 30) else 5, "people": d["people"] if d.get("people") in ("herkes", "secili") else "herkes"}
        self.since = float(d["since"]) if isinstance(d.get("since"), (int, float)) and time.time() - d["since"] < 3 * 86400 else 0.0
        self.last: dict[str, float] = {}
        self.sent: list[float] = []

    def save(self) -> None:
        write_json(self.path, {**self.set, "since": self.since})
        self.app.bus.publish("remind.changed", {}, src="disari")

    def ready(self) -> bool:
        w = self.app.webcall
        return self.set["on"] and w.paired and bool(self.app.reminders.call["topic"]) and CLS <= self.app.gate.granted("ntfy")

    @property
    def away(self) -> bool:
        if not self.ready():
            return False
        i = idle()
        if self.since:
            if i is not None and i < 5 and time.time() - self.since > BACK:      # bilgisayara dokundun: döndün
                self.since = 0.0
                self.save()
                return False
            return True
        return i is not None and i >= self.set["minutes"] * 60

    async def tell(self, title: str, text: str, key: str = "") -> bool:
        """Dışarıdaysan telefona gönderir. Gönderilemezse işi bozmaz."""
        now = time.time()
        self.sent = [t for t in self.sent if now - t < 86400]
        if not self.away or (key and now - self.last.get(key, 0) < SAME) or len(self.sent) >= LIMIT:
            return False
        self.last = {k: t for k, t in self.last.items() if now - t < SAME} | ({key: now} if key else {})
        self.sent.append(now)
        i = secrets.token_hex(8)
        z = pack(self.app.webcall.key, {"b": title[:80], "y": text[:400]}, i, "p")
        try:
            await self.app.reminders.push(sealed=(z, i))
            return True
        except (ValueError, PrivacyBlocked) as e:
            log.info("telefona haber gitmedi: %s", e)
            return False


def register(app) -> None:
    a = app.away = Away(app)

    async def on_message(ev):
        who, r = str(ev.data["who"]), app.reminders
        mine = fold(who) in {fold(p) for p in r.call["people"]}  # bunlar zaten aranıyor
        if who and not mine and a.set["people"] == "herkes" and not r.night():
            await a.tell(who, f"Sana yazdı ({ev.data['where']}).", fold(who))

    async def on_report(ev):
        if not app.reminders.night():
            await a.tell(str(ev.data["title"]), str(ev.data["text"]))

    async def boot():
        app.bus.on("bridge.message", handler=on_message, name="disari")
        app.bus.on("agent.report", handler=on_report, name="disari-ajan")
    app.starts.append(boot)

    async def enable() -> None:
        if not app.webcall.paired:
            raise ValueError("Önce telefonunu eşle: Panel > GAMM > Beni ara.")
        try:
            await consent.ask(app, "ntfy", CLS, "Dışarıdayken telefonuna haber verilsin mi?", "Hatırlatmaların, sana kimin yazdığı ve ajan raporların telefonuna gider. İçerik karekoddaki anahtarla şifrelenir; ntfy.sh okuyamaz, "
                              "yalnızca bir bildirim geldiğini ve IP adresini görür. Mesajların metni gönderilmez.", once=False)
        except PrivacyBlocked as e:
            raise ValueError(f"Açılmadı: {e.reason}") from None
        a.set["on"] = True

    async def view(d):
        return {**a.set, "ready": a.ready(), "explicit": bool(a.since), "auto": idle() is not None}

    async def change(d):
        if d.get("on") is True:
            await enable()
        elif d.get("on") is False:
            a.set["on"], a.since = False, 0.0
        if d.get("minutes") in (2, 5, 15, 30):
            a.set["minutes"] = d["minutes"]
        if d.get("people") in ("herkes", "secili"):
            a.set["people"] = d["people"]
        a.save()
        return await view({})

    async def test(d):
        if not a.ready():
            raise ValueError("Önce dışarıdayken haber vermeyi aç.")
        old, a.since = a.since, a.since or time.time()
        try:
            if not await a.tell("GAMM", "Deneme: dışarıdayken haberler böyle gelecek."):
                raise ValueError("Bildirim gönderilemedi, internetini denetle.")
        finally:
            a.since = old
    for n, f in (("view", view), ("set", change), ("test", test)):
        app.command(f"away.{n}", f)

    async def leave() -> str:
        try:
            await enable()
        except ValueError as e:
            return f"Güle güle efendim. Telefonuna haber veremeyeceğim: {e}"
        a.since = time.time()
        a.save()
        return "Güle güle efendim. Önemli bir şey olursa telefonunuza haber veririm; bilgisayar açık kalsın."

    def back() -> str:
        a.since = 0.0
        a.save()
        return "Hoş geldiniz efendim."
    app.tools.add(Tool("disari_cik", "", leave, None, says=((r"(?:tamam |hadi )?(?:ben )?(?:(?:dışarı|dışarıya|evden|işe|okula) )?(?:çıkıyorum|çıktım|gidiyorum)(?: ben| gamm| artık)?[.!]*|(?:ben )?dışarıdayım[.!]*|ben yokken (?:bana )?haber ver[.!]*|dışarıdayken (?:bana )?haber ver[.!]*", lambda m: {}),), model=False),
                  Tool("eve_geldim", "", back, None, says=((r"(?:ben )?(?:geldim|döndüm|eve geldim|eve döndüm)(?: gamm)?[.!]*", lambda m: {} if a.since else None),), model=False))
