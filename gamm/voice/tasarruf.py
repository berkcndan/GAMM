"""Bellek tasarrufu: boş bellek azken ses modelleri önden yüklenmez, boşta duranlar bırakılır. Model sonraki sözde kendiliğinden geri gelir."""
from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger("gamm.tasarruf")
TIGHT, SPARE = 1000, 1500                                        # MB: bunun altında bilgisayar diske taşmaya başlar; önden yükleme için kalması gereken
IDLE, LONG = 60.0, 900.0                                         # sn: sıkışıkken / rahatken modelin boşta kalabileceği süre


def free_mb() -> float:
    try:
        import psutil
        return psutil.virtual_memory().available / 1e6
    except Exception:                                            # ölçülemiyorsa davranış değişmez
        return float("inf")


def size_mb(path) -> float:
    try:
        return sum(f.stat().st_size for f in path.iterdir() if f.is_file()) / 1e6
    except OSError:
        return 0.0


def room_for(path) -> bool:
    """Model yüklenince hâlâ rahat yer kalır mı? Yüklü model diskteki boyutunun iki katı kadar yer tutar."""
    return free_mb() > size_mb(path) * 2 + SPARE


def drop(engine) -> None:
    """Kendi işçisinde: o sırada konuşan ya da dinleyen model yarıda kesilmez."""
    def go() -> None:
        engine._model = None
        engine._from = None
    engine._pool.submit(go)


async def watch(engines, every: float = 20.0) -> None:
    while True:
        await asyncio.sleep(every)
        free, now = free_mb(), time.monotonic()
        for e in engines:
            idle = now - e.used
            if e._model is not None and (free < TIGHT and idle > IDLE or free < 2 * TIGHT and idle > LONG):
                log.info("boş bellek %.0f MB, %s bırakıldı", free, type(e).__name__)
                drop(e)
