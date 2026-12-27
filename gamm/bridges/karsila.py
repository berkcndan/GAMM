"""Selamlaşma ve karşılama. "Merhaba" ve "geldim" modelsiz, anında cevaplanır; uzun aradan sonra bilgisayara dokununca GAMM önce konuşur.

Karşılarken mikrofonu kendisi açmaz; zaten açıksa bir dakika uyandırma sözü beklemeden dinler ve sohbet normal sürer.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import datetime

from ..core.tools import Tool
from . import disari

log = logging.getLogger("gamm.karsila")
GONE, AGAIN = 30 * 60.0, 60 * 60.0
TALK, QUIET = 50 * 60.0, 25 * 60.0                               # sohbet başlatma aralığı; son konuşmadan sonra en az bu kadar sessizlik
OPEN = ("Bir ara verip sohbet edelim mi? Bugün aklınızda ne var?", "Şu an ne üzerinde çalışıyorsunuz, yardım edebileceğim bir şey var mı?", "Bugün sizi en çok ne mutlu etti?", "Canınız sıkıldıysa bir el satranç oynayalım mı?",
        "Bu aralar yeni bir şey izlediniz mi ya da dinlediniz mi?", "İsterseniz günün haberlerini özetleyeyim, ister misiniz?", "Hafta sonu için bir planınız var mı?", "Uzun süredir ekran başındasınız; bir su molası verip anlatın bakalım, nasılsınız?")
#                               # yarım saat yokluk; saatte en çok bir karşılama
ASK = {"sabah": ("Güne nasıl başladınız?", "Bugün neler yapacaksınız?", "İyi uyuyabildiniz mi?"),
       "gun": ("Gününüz nasıl geçiyor?", "Neler yapıyorsunuz?", "İşler nasıl gidiyor?"),
       "aksam": ("Gününüz nasıldı?", "Bugün neler yaptınız?", "Yoruldunuz mu, gününüz nasıl geçti?"),
       "gece": ("Geç oldu, gününüz nasıldı?", "Hâlâ ayaktasınız, neler yapıyorsunuz?")}


def part(hour: int) -> str:
    return "sabah" if 5 <= hour < 11 else "gun" if hour < 18 and hour >= 11 else "aksam" if 18 <= hour < 23 else "gece"


class Welcome:
    def __init__(self, app, clock=time.time):
        self.app, self.clock = app, clock
        self.gone, self.last, self.said, self.names, self.due = 0.0, 0.0, "", [], []
        self.heard, self.next, self.ignored, self.used = self.clock(), self.clock() + TALK, 0, []

    def ask(self) -> str:
        """Zamana uygun soru; üst üste aynısını sormaz."""
        q = random.choice([x for x in ASK[part(datetime.fromtimestamp(self.clock()).hour)] if x != self.said])
        self.said = q
        return q

    def news(self) -> str:
        who, due, self.names, self.due = list(dict.fromkeys(self.names)), self.due, [], []
        out = ""
        if who:
            out += f" Siz yokken {', '.join(who[:3])}{f' ve {len(who) - 3} kişi daha' if len(who) > 3 else ''} yazdı."
        if due:
            out += f" Kaçırdığınız hatırlatma: {'; '.join(due[:3])}."
        return out

    def chat(self, idle: float | None) -> bool:
        """Arada kendisi konu açar: başındaysan, meşgul değilsen ve bir süredir konuşmadıysanız. Karşılık vermezsen araları açılır."""
        a, now = self.app, self.clock()
        if now < self.next:
            return False
        hour = datetime.fromtimestamp(now).hour
        busy = a.reminders.talk or a.reminders.ringing or a.wake.game or (getattr(a, "webcall", None) and a.webcall.state) or a.assistant.busy or a.approvals.pending() or getattr(getattr(a, "sleep", None), "on", False)
        if getattr(a, "study", None) and a.study.timer["mod"]:       # ders çalışırken sohbet açılmaz
            return False
        if not a.prefs.value["chatty"] or idle is None or idle > 60 or busy or not 9 <= hour < 24 or now - max(self.heard, self.last) < QUIET:
            self.next = max(self.next, now + 60)
            return False
        self.ignored += 1
        self.next = now + TALK * min(8, 2 ** (self.ignored - 1)) * random.uniform(.8, 1.3)
        left = [q for q in OPEN if q not in self.used[-5:]]
        q = (_topic(a, self.used) if random.random() < .6 else None) or random.choice(left)
        self.used = [*self.used, q][-60:]
        a.wake.touch()
        a.assistant.say(f"Efendim, {q[0].lower() if q[0] not in 'Iİ' else {'I': 'ı', 'İ': 'i'}[q[0]]}{q[1:]}", aloud=True)
        return True

    def spoke(self) -> None:
        self.heard, self.ignored = self.clock(), 0
        self.next = max(self.next if self.next - self.heard < TALK else 0, self.heard + QUIET)

    def back(self) -> str:
        self.last = self.clock()
        return f"Hoş geldiniz efendim.{self.news()} {self.ask()}"

    def step(self, idle: float | None) -> bool:
        """İki saniyede bir. True: şimdi karşılandı."""
        if idle is None:
            return False
        if idle >= GONE:
            self.gone = self.gone or self.clock()
            return False
        if not self.gone or idle > 3:
            return False
        self.gone = 0.0
        a = self.app
        if not a.prefs.value["greet"] or self.clock() - self.last < AGAIN or a.reminders.talk or a.reminders.ringing or a.wake.game or (getattr(a, "webcall", None) and a.webcall.state):
            return False
        a.wake.touch()
        a.assistant.say(self.back(), aloud=True)
        return True


def _topic(app, used: list[str]) -> str | None:
    """Daha önce kendi anlattığı bir iş ya da plan. Metin olduğu gibi alıntılanır, uydurma yapılmaz; hiçbir yere gönderilmez."""
    for c in sorted(app.profile.cards, key=lambda c: -c["seen"]):
        if c["kind"] in ("goal", "project", "plan") and c["id"] not in used and len(c["text"]) < 140:
            used.append(c["id"])
            return f"Daha önce şunu söylemiştiniz: “{c['text'].rstrip('.')}”. Nasıl gidiyor?"
    return None


def register(app) -> None:
    w = app.welcome = Welcome(app)
    away = lambda: bool(w.gone) or app.away.away

    async def on_message(ev):
        if ev.data["who"] and away():
            w.names = [*w.names, str(ev.data["who"])][-30:]

    async def on_user(ev):
        w.spoke()

    async def on_due(ev):
        if ev.data["kind"] == "hatirlatma" and away():
            w.due = [*w.due, str(ev.data["text"])][-10:]

    async def loop() -> None:
        while True:
            try:
                i = await asyncio.to_thread(disari.idle)
                w.step(i) or w.chat(i)
            except Exception:
                log.exception("karşılama")
            await asyncio.sleep(2)

    async def boot():
        app.bus.on("chat.user", handler=on_user, name="karsila-soz")
        app.bus.on("bridge.message", handler=on_message, name="karsila")
        app.bus.on("remind.due", handler=on_due, name="karsila-hatirlat")
        app.spawn(loop())
    app.starts.append(boot)

    def home() -> str:
        if app.away.since:
            app.away.since = 0.0
            app.away.save()
        w.gone = 0.0
        return w.back()

    def hello(nasil: bool = False, soz: str = "") -> str:
        if nasil:
            return random.choice(("İyiyim efendim, teşekkür ederim. Siz nasılsınız?", "Keyfim yerinde efendim. Sizden ne haber?", "Gayet iyiyim efendim. " + w.ask()))
        greet = {"sabah": "Günaydın efendim.", "gun": "Merhaba efendim.", "aksam": "İyi akşamlar efendim.", "gece": "İyi geceler efendim."}
        day = datetime.fromtimestamp(app.reminders.clock()).hour
        return f"{'Merhaba efendim.' if part(day) == 'gece' or random.random() < .5 else greet[part(day)]} {w.ask()}"
    def chatty(ac: bool) -> str:
        app.prefs.update({"chatty": ac})
        return "Memnuniyetle efendim, arada ben de laf atarım." if ac else "Peki efendim, siz konuşmadan konu açmam."
    end, me = r"(?: gamm| efendim| kanka| dostum| kardeşim| abi| hocam)?[.!?, ]*", r"(?:gamm[, ]+|hey[, ]+)?"
    app.tools.add(Tool("geldim", "", home, None, says=((rf"{me}(?:ben )?(?:eve |işten |okuldan |dışarıdan )?(?:geldim|döndüm){end}", lambda m: {}),), model=False),
                  Tool("sohbet_ac", "", chatty, None, {"ac": ("boolean", "")}, ("ac",), ((r"(?:arada |ara sıra )(?:sen de )?benimle (?:konuş|sohbet et|konuşma başlat|sohbet başlat)[.!]*", lambda m: {"ac": True}),
                       (r"(?:kendi kendine |sen )?(?:konuşma başlatma|sohbet başlatma|laf atma|konu açma)[.!]*", lambda m: {"ac": False})), model=False),
                  Tool("selam", "", hello, None, {"nasil": ("boolean", ""), "soz": ("string", "")}, (),
                       ((rf"{me}(?:(?:merhaba|selam)[, ]+)?(?:naber|ne haber|nasılsın|nasıl gidiyor|iyi misin|ne yapıyorsun|napıyorsun){end}", lambda m: {"nasil": True}),
                        (rf"{me}(?:merhaba(?:lar)?|selam(?:lar)?|selam(?:ün|ın)? ?aleyküm|günaydın|iyi (?:günler|akşamlar)|tünaydın){end}", lambda m: {})), model=False))
