"""Hazır işçiler. Windows'ta yeni bir iş parçacığı başlatmak, o sırada başka bir DLL yükleniyorsa dakikalarca bekleyebilir; bunu olay döngüsü
yaparsa bütün GAMM donar. Bu yüzden işçiler açılışta, döngü başlamadan kurulur; ağır kitaplıklar da o sırada yüklenir.
"""
from __future__ import annotations

import importlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("gamm.isci")
COUNT = 12                                                       # aynı anda arka planda dönebilecek iş; fazlası sırada bekler
HEAVY = ("numpy", "psutil", "sherpa_onnx")


def pool(n: int, name: str, wait: float = 20.0) -> ThreadPoolExecutor:
    """Bütün işçileri çalışır durumda olan havuz: submit() bir daha iş parçacığı başlatmaz."""
    p, gate = ThreadPoolExecutor(n, thread_name_prefix=name), threading.Barrier(n)

    def meet() -> None:
        try:
            gate.wait(wait)
        except threading.BrokenBarrierError:
            log.warning("işçiler zamanında hazır olmadı: %s", name)
    for f in [p.submit(meet) for _ in range(n)]:
        f.result()
    return p


def preload() -> None:
    for m in HEAVY:
        try:
            importlib.import_module(m)
        except Exception as e:                                   # kurulu değilse ilgili özellik kendisi söyler
            log.info("%s yüklenmedi: %r", m, e)
