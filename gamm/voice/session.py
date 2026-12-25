"""Bir mikrofon bağlantısı. Ses konuşma SIRASINDA akar; konuşma bitince yükleme beklenmez.

İstemci (VAD) olayları:  start -> [ses kareleri] -> pause -> (resume ->) end | cancel
Yerel modelde 'pause' anında erken döküm başlar; 'end' geldiğinde çoğu zaman hazırdır.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Awaitable, Callable

from ..core.bus import Bus
from ..core.text import stems
from .baglam import repair
from .stt import RATE, Stt, SttError

MAX_BYTES = RATE * 2 * 30
STOP = re.compile(r"\W*(?:sus|dur|yeter|kes|tamam yeter|dur artık)\W*", re.I)


def is_echo(heard: str, spoken: str) -> bool:
    """Hoparlörden mikrofona dönen kendi sesimiz mi?"""
    h = stems(heard)
    return len(h) >= 2 and len(h & stems(spoken)) / len(h) >= 0.8


class VoiceSession:
    def __init__(self, bus: Bus, stt: Stt, on_text: Callable[[str], Awaitable[None]],
                 on_stop: Callable[[], Awaitable[None]], spoken: Callable[[], str],
                 recent: Callable[[], list[str]] = list, wake=None, greet: Callable[[str], None] = lambda t: None):
        self.bus, self.stt, self.on_text, self.on_stop, self.spoken = bus, stt, on_text, on_stop, spoken
        self.recent, self.wake, self.greet = recent, wake, greet
        self.utt: str | None = None
        self._buf = bytearray()
        self._early: asyncio.Task | None = None
        self._during_tts = False
        self._jobs: set[asyncio.Task] = set()

    @property
    def asleep(self) -> bool:
        return self.wake is not None and not self.wake.awake

    def feed(self, pcm: bytes) -> None:
        if self.utt and len(self._buf) + len(pcm) <= MAX_BYTES:
            self._buf += pcm

    def start(self, utt: str, during_tts: bool = False) -> None:
        self.cancel()
        self.utt, self._during_tts = utt, during_tts
        if not self.asleep:
            self._state("listening")

    def pause(self) -> None:
        e = self.stt.pick() if not self.asleep else None         # uykudayken önce insan sesi mi diye bakılır
        if self.utt and self._buf and e and e.speculative and not self._early:
            self._early = asyncio.create_task(e.transcribe(bytes(self._buf)))
            self._early.add_done_callback(lambda t: t.cancelled() or t.exception())

    def resume(self) -> None:
        if self._early:
            self._early.cancel()
            self._early = None

    def cancel(self) -> None:
        self.resume()
        if self.utt and not self.asleep:
            self._state("idle")
        self.utt = None
        self._buf.clear()

    def end(self) -> None:
        """Bloklamaz: döküm arka planda biter, bu sırada yeni konuşma başlayabilir."""
        if not self.utt:
            return
        t = asyncio.create_task(self._finish(self.utt, bytes(self._buf), self._early, self._during_tts))
        self._jobs.add(t)
        t.add_done_callback(self._jobs.discard)
        self.utt, self._early = None, None
        self._buf.clear()

    async def _finish(self, utt: str, pcm: bytes, early: asyncio.Task | None, during_tts: bool) -> None:
        t0, text, asleep = time.monotonic(), "", self.asleep
        try:
            engine = self.stt.pick()
            if asleep:                                       # uyurken bulut ASLA: yalnızca yerel motor, yalnızca insan sesi
                engine = self.stt.engines[0]
                if engine.problem():
                    raise SttError("Uyandırma sözü için Panel > GAMM bölümünden Türkçe konuşma ve dinleme'yi kur.")
                if not await asyncio.to_thread(self.wake.human, pcm):
                    pcm = b""
            elif pcm and self.wake is not None and not await asyncio.to_thread(self.wake.human, pcm, .16):
                pcm, early = b"", early and early.cancel() and None      # tıkırtı, nefes, müzik: uydurma cümleye dönüşmesin
            if early:
                text = await early
            elif engine and pcm:
                try:
                    text = await engine.transcribe(pcm)
                except SttError:
                    if engine is self.stt.engines[0] or self.stt.engines[0].problem():
                        raise
                    text = await self.stt.engines[0].transcribe(pcm)      # bulut yoksa bilgisayardaki modelle sürer
            elif not engine and not asleep:
                raise SttError("Ses tanıma hazır değil: " + (self.stt.problem() or ""))
        except Exception as e:
            self.bus.publish("voice.error", {"message": str(e) or type(e).__name__}, src="voice")
            self._state("idle")
            return
        if during_tts and is_echo(text, self.spoken()):
            text = ""
        if text:
            text = repair(text, self.recent())
        if self.wake is not None and (self.wake.on or self.wake.hold):
            kind, text = self.wake.hear(text) if text else ("devam" if not asleep else "yok", "")
            if kind == "uyandi" and not text:
                self.greet(self.wake.hello())
            elif kind == "uyu":
                self.greet("Görüşürüz efendim." if self.wake.on_bye and self.wake.on_bye() else "İyi dinlenmeler efendim.")
        self.bus.publish("voice.final", {"utt": utt, "text": text, "ms": round((time.monotonic() - t0) * 1000)}, src="voice")
        if STOP.fullmatch(text):
            await self.on_stop()
            self._state("idle")
        elif text:
            await self.on_text(text)
        elif not asleep:
            self._state("idle")

    def _state(self, s: str) -> None:
        self.bus.publish("state.changed", {"state": s}, src="voice")
