"""Süreç içi olay veri yolu.

- publish() asla beklemez ve asla dinleyicinin hatasını taşımaz.
- Her dinleyicinin kendi kuyruğu ve görevi vardır: çöken/yavaş küre, asistanı durduramaz.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from fnmatch import fnmatchcase
from typing import Any, Awaitable, Callable

from .events import EVENTS

log = logging.getLogger("gamm.bus")


@dataclass(frozen=True)
class Event:
    type: str
    data: dict[str, Any]
    src: str = "core"
    corr: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    ts: float = field(default_factory=time.time)

    def wire(self) -> dict:
        return {"v": 1, **asdict(self)}


class Subscription:
    def __init__(self, bus: "Bus", patterns: tuple[str, ...], name: str, limit: int):
        self.bus, self.patterns, self.name, self.limit = bus, patterns, name, limit
        self._q: deque[Event] = deque()
        self._wake = asyncio.Event()
        self.closed = False
        self.overflowed = False
        self.dropped = 0

    def offer(self, ev: Event) -> None:
        if self.closed or not any(fnmatchcase(ev.type, p) for p in self.patterns):
            return
        if len(self._q) >= self.limit:
            victim = next((e for e in self._q if EVENTS[e.type].lossy), None)
            if victim is not None:
                self._q.remove(victim)
                self.dropped += 1
            elif EVENTS[ev.type].lossy:
                self.dropped += 1
                return
            else:                                   # önemli olayı sessizce yutma: kopar, yeniden eşitlensin
                self.overflowed = True
                log.error("dinleyici '%s' yetişemedi, koparıldı", self.name)
                self.close()
                return
        self._q.append(ev)
        self._wake.set()

    async def get(self) -> Event | None:
        """Sıradaki olay; abonelik kapandıysa None."""
        while not self._q:
            if self.closed:
                return None
            self._wake.clear()
            await self._wake.wait()
        return self._q.popleft()

    def close(self) -> None:
        self.closed = True
        self._wake.set()
        self.bus._subs.discard(self)


class Bus:
    def __init__(self) -> None:
        self._subs: set[Subscription] = set()
        self._tasks: set[asyncio.Task] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, type: str, data: dict | None = None, *, src: str = "core",
                corr: str | None = None, id: str | None = None) -> Event:
        spec = EVENTS.get(type)
        if spec is None:
            raise ValueError(f"sözleşmede olmayan olay: {type}")
        data = data or {}
        missing = [k for k in spec.required if k not in data]
        if missing:
            raise ValueError(f"{type}: eksik alan {missing}")
        ev = Event(type, data, src, corr, **({"id": id} if id else {}))
        for s in list(self._subs):
            s.offer(ev)
        return ev

    def publish_threadsafe(self, type: str, data: dict | None = None, **kw) -> None:
        """Kamera/ses gibi iş parçacıklarından."""
        if self._loop is None:
            raise RuntimeError("bus.bind() çağrılmadı")
        self._loop.call_soon_threadsafe(lambda: self.publish(type, data, **kw))

    def open(self, *patterns: str, name: str = "?", limit: int = 2000) -> Subscription:
        s = Subscription(self, patterns or ("*",), name, limit)
        self._subs.add(s)
        return s

    def on(self, *patterns: str, handler: Callable[[Event], Awaitable[None]], name: str) -> Subscription:
        sub = self.open(*patterns, name=name)

        async def pump() -> None:
            while (ev := await sub.get()) is not None:
                try:
                    await handler(ev)
                except Exception:
                    log.exception("dinleyici '%s' %s olayında hata verdi", name, ev.type)

        t = asyncio.create_task(pump(), name=f"bus:{name}")
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return sub

    async def close(self) -> None:
        for s in list(self._subs):
            s.close()
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
