"""Masaüstü kabuğu (masaustu/main.js) ile özel hat: alt sürecin stdin/stdout'u. Ağ portu açılmaz.

Çekirdek -> kabuk : "@@GAMM " + {id, op, ...}      Kabuk -> çekirdek : {id, ok, data|error}  ya da  {event, ...}
Hat kapanırsa (uygulama kapandı ya da çöktü) çekirdek de düzgünce kapanır; arkada süreç kalmaz.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from typing import Any, Callable

MARK = "@@GAMM "


class Shell:
    def __init__(self, out=None, inp=None):
        self._out, self._in = out or sys.stdout, inp or sys.stdin
        self._wait: dict[int, asyncio.Future] = {}
        self._n, self._shut = 0, False
        self.on_event: Callable[[dict], None] = lambda e: None

    def start(self, on_eof: Callable[[], None]) -> None:
        self._loop = asyncio.get_running_loop()

        def read() -> None:
            for line in self._in:
                try:
                    self._loop.call_soon_threadsafe(self._got, json.loads(line))
                except (ValueError, RuntimeError):
                    continue
            try:
                self._loop.call_soon_threadsafe(self._end)
                self._loop.call_soon_threadsafe(on_eof)
            except RuntimeError:                                  # döngü zaten kapanmış
                pass
        threading.Thread(target=read, daemon=True, name="kabuk").start()

    def _end(self) -> None:
        """Uygulama kapandı: cevap gelmeyecek, kimse boşuna beklemesin."""
        self._shut = True
        for f in self._wait.values():
            if not f.done():
                f.set_exception(ValueError("uygulama kapanıyor"))
        self._wait.clear()

    def _got(self, m: dict) -> None:
        if "event" in m:
            self.on_event(m)
        elif (f := self._wait.pop(m.get("id"), None)) and not f.done():
            f.set_result(m["data"]) if m.get("ok") else f.set_exception(ValueError(str(m.get("error"))[:300]))

    async def call(self, op: str, timeout: float = 60, **kw) -> Any:
        if self._shut:
            raise ValueError("uygulama kapanıyor")
        self._n += 1
        f = self._wait[self._n] = self._loop.create_future()
        self._out.write(MARK + json.dumps({"id": self._n, "op": op, **kw}, ensure_ascii=True) + "\n")
        self._out.flush()
        return await asyncio.wait_for(f, timeout)
