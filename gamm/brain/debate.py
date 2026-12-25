"""Tartışma modu: iki görüş, kısa sesli turlar. Biri okunurken sıradaki hazırlanır; araya girersen hazırlanan tur atılır."""
from __future__ import annotations

import asyncio
import re
import uuid

from ..core.tools import Tool
from .brain import Context, NoRoute
from .providers import ProviderError

WORDS, TURN_S = 45, 25.0


def trim(text: str, words: int = WORDS) -> str:
    """Süreyi model değil biz tutarız: en çok `words` kelime, cümle sonunda kesilir."""
    t = " ".join(re.sub(r"^\s*[\wçğıöşüÇĞİÖŞÜ ]{1,25}:\s", "", text.strip()).split())
    w = t.split()
    if len(w) <= words:
        return t
    cut = " ".join(w[:words])
    end = max(cut.rfind(c) for c in ".!?")
    return cut[: end + 1] if end > len(cut) // 3 else cut + "…"


class Debate:
    def __init__(self, app, topic: str, sides: list[str], rounds: int):
        self.app, self.id, self.topic, self.sides, self.rounds = app, uuid.uuid4().hex[:10], topic, sides, rounds
        self.log: list[tuple[str, str]] = []            # (taraf, metin): duyulmuş ya da sıradaki
        self.played, self.sent = 0, 0
        self.wake, self.redo, self.task, self._gen = asyncio.Event(), False, None, None

    def _prompt(self, side: int | None) -> Context:
        talk = "\n".join(f"{s}: {t}" for s, t in self.log[-8:]) or "(henüz söz alınmadı)"
        if side is None:
            system = "Tarafsız bir hakemsin. Türkçe yaz."
            ask = f"Konu: {self.topic}\n\n{talk}\n\nEn çok 60 kelimeyle: her tarafın en güçlü noktası ve karar vermek için bakılması gereken tek şey. Kazanan ilan etme."
        else:
            me, other = self.sides[side], self.sides[1 - side]
            system = (f"Bir tartışmada şu görüşü savunuyorsun: {me}. Karşı görüş: {other}. Türkçe, konuşma dilinde, en çok iki kısa cümle (en çok 35 kelime). "
                      "Son söylenene doğrudan cevap ver, tekrar etme, uydurma istatistik verme.")
            ask = f"Konu: {self.topic}\n\n{talk}\n\nSıra sende."
        return Context(system, [{"role": "user", "content": ask, "classes": {"chat"}}], max_tokens=160, many=True)

    async def _say(self, side: int | None) -> str:
        async def collect() -> str:
            return "".join([x async for x in self.app.brain.stream(self._prompt(side)) if isinstance(x, str)])
        return trim(await collect(), 75 if side is None else WORDS)

    async def run(self) -> None:
        bus, turn = self.app.bus, 0
        try:
            while turn < self.rounds * 2:
                self.redo = False
                self._gen = asyncio.create_task(self._say(turn % 2))
                try:
                    text = await asyncio.wait_for(self._gen, None if turn == 0 else TURN_S)      # ilk turda onay beklenebilir
                except asyncio.CancelledError:
                    if self.redo:
                        continue                                                               # kullanıcı araya girdi: yeniden üret
                    raise
                while self.sent - self.played > 1 and not self.redo:                           # en çok bir tur önden git
                    self.wake.clear()
                    await self.wake.wait()
                if self.redo:
                    continue
                self.log.append((self.sides[turn % 2], text))
                self.sent += 1
                bus.publish("debate.turn", {"id": self.id, "n": self.sent, "side": turn % 2, "text": text}, src="debate")
                turn += 1
            bus.publish("debate.done", {"id": self.id, "text": await self._say(None)}, src="debate")
        except (NoRoute, ProviderError, asyncio.TimeoutError) as e:
            why = "; ".join(t["why"] for t in e.trace) if isinstance(e, NoRoute) else str(e) or "model çok yavaş kaldı"
            bus.publish("debate.done", {"id": self.id, "text": "", "error": f"Tartışma durdu: {why}"}, src="debate")

    def heard(self, n: int) -> None:
        self.played = max(self.played, n)
        self.wake.set()

    def interject(self, text: str) -> None:
        self.log.append(("Kullanıcı", text[:400]))
        self.redo = True
        self.played = self.sent                         # araya girilince okunmamış turlar atlanır
        self.wake.set()
        if self._gen and not self._gen.done():
            self._gen.cancel()


def register(app) -> None:
    app.debate = None

    async def start(d):
        await stop(d)
        topic = " ".join(str(d["topic"]).split())[:300]
        if not topic:
            raise ValueError("Bir konu yaz.")
        sides = [" ".join(str(s).split())[:120] for s in d.get("sides") or []]
        sides = [s or x for s, x in zip((sides + ["", ""])[:2], ("Destekleyen", "Karşı çıkan"))]
        app.debate = Debate(app, topic, sides, max(1, min(5, int(d.get("rounds", 3)))))
        app.debate.task = app.spawn(app.debate.run())
        return {"id": app.debate.id, "sides": sides}

    async def stop(d):
        if app.debate and app.debate.task and not app.debate.task.done():
            app.debate.task.cancel()
            await asyncio.gather(app.debate.task, return_exceptions=True)
        app.debate = None

    async def heard(d):
        if app.debate and app.debate.id == d["id"]:
            app.debate.heard(int(d["n"]))

    async def say(d):
        if app.debate and app.debate.id == d["id"] and str(d["text"]).strip():
            app.debate.interject(str(d["text"]).strip())
    for n, f in (("start", start), ("stop", stop), ("heard", heard), ("say", say)):
        app.command(f"debate.{n}", f)

    def opened(konu: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "tartisma", "arg": {"topic": konu} if konu else None}, src="debate")
        return "Tartışmayı açtım."
    app.tools.add(Tool("tartisma_ac", "İki görüşün kısa sesli turlarla tartıştığı ekranı açar", opened, None, {"konu": ("string", "Tartışma konusu")}, (),
                       ((r"tartış(?:ma)?\s*[:,]\s*(.+)", lambda m: {"konu": m[1]}), (r"tartışma (?:modunu )?(?:aç|başlat)[.!?]*", lambda m: {})), hint=r"tartis|munazara"))
