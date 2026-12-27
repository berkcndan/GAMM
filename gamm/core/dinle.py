"""Windows'ta dinlenen kapıyı açık tutar.

asyncio'nun Windows döngüsü, kabul edilirken yarıda kesilen tek bir bağlantıda dinleme soketini kapatır: açık WebSocket çalışmayı sürdürür ama arayüz
bir daha hiçbir dosya alamaz ("Failed to fetch"). Burada o hata yutulur ve kapı dinlemeye devam eder.
"""
from __future__ import annotations

import asyncio
import logging
import sys

log = logging.getLogger("gamm.dinle")
FAST = 200                                                       # art arda bu kadar kesintiye kadar beklemeden sürer


def lasting(accept):
    """proactor.accept -> aynı imza; OSError'da soket hâlâ açıksa yeniden dener."""
    def again(self, listener):
        loop = asyncio.get_running_loop()
        out, now, n = loop.create_future(), None, 0

        def start() -> None:
            nonlocal now
            if out.done():
                return
            try:
                now = accept(self, listener)
            except OSError as e:
                failed(e)
            else:
                now.add_done_callback(finish)

        def failed(e: OSError) -> None:
            nonlocal n
            if out.done():
                return
            if listener.fileno() == -1:
                out.set_exception(e)
                return
            n += 1
            if n == 1:
                log.warning("yarıda kesilen bağlantı, dinlemeye devam: %r", e)
            loop.call_later(0 if n < FAST else 1, start)

        def finish(f) -> None:
            if f.cancelled():
                out.cancel()
            elif e := f.exception():
                if isinstance(e, OSError):
                    failed(e)
                elif not out.done():
                    out.set_exception(e)
            elif out.done():
                f.result()[0].close()
            else:
                out.set_result(f.result())

        out.add_done_callback(lambda f: f.cancelled() and now is not None and now.cancel())
        start()
        return out
    again.kalici = True
    return again


def install() -> None:
    if sys.platform == "win32" and not hasattr(asyncio.IocpProactor.accept, "kalici"):
        asyncio.IocpProactor.accept = lasting(asyncio.IocpProactor.accept)
