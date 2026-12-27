"""Bellek azken model önden yüklenmez, boşta duran bırakılır; rahatken dokunulmaz."""
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from gamm.voice import tasarruf as t


def engine(idle):
    return SimpleNamespace(_model=object(), _from=1, used=time.monotonic() - idle, _pool=ThreadPoolExecutor(1))


async def test_idle_models_are_dropped_only_when_memory_is_tight(monkeypatch):
    for free, idle, kept in ((500, 120, False), (500, 5, True), (1500, 120, True), (1500, 1000, False), (9000, 9999, True), (float("inf"), 9999, True)):
        monkeypatch.setattr(t, "free_mb", lambda f=free: f)
        e = engine(idle)
        job = asyncio.create_task(t.watch([e], every=.01))
        await asyncio.sleep(.06)
        job.cancel()
        e._pool.shutdown(wait=True)
        assert (e._model is not None) is kept, (free, idle)


def test_warm_needs_room(tmp_path, monkeypatch):
    (tmp_path / "m").write_bytes(b"0" * 1_000_000)
    monkeypatch.setattr(t, "free_mb", lambda: t.SPARE + 1)
    assert not t.room_for(tmp_path)
    monkeypatch.setattr(t, "free_mb", lambda: t.SPARE + 3)
    assert t.room_for(tmp_path) and t.size_mb(tmp_path / "yok") == 0
