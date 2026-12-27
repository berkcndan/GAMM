"""Donma nedeni: çalışırken yeni iş parçacığı başlatmak. Açılıştan sonra hiçbir ekran, dosya ya da arka plan işi bunu yapmamalı."""
import asyncio
import threading
import time

import httpx
import pytest

from gamm.core import isci
from gamm.core.dosya import Files
from gamm.core.server import create


@pytest.fixture
def no_new_threads(monkeypatch):
    made = []

    def start(self):
        made.append(self.name)
        raise RuntimeError(f"döngü iş parçacığı başlattı: {self.name}")
    return lambda: monkeypatch.setattr(threading.Thread, "start", start) or made


async def test_nothing_starts_a_thread_once_running(make, no_new_threads):
    app = await make()
    asyncio.get_running_loop().set_default_executor(isci.pool(isci.COUNT, "is"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create(app)), base_url="http://127.0.0.1") as c:
        made = no_new_threads()
        for f in ("/", "/js/main.js", "/js/stages/ders.js", "/js/ders/ogretmen.js", "/vendor/three.module.min.js", "/ders.css"):
            r = await c.get(f)
            assert r.status_code == 200 and r.content, f
        await asyncio.gather(*(asyncio.to_thread(time.sleep, .01) for _ in range(30)))
        await app.commands["study.view"]({})
        await app.commands["room.view"]({})
        await asyncio.get_running_loop().run_in_executor(app.tts._pool, lambda: 1)
    assert not made


async def test_files_are_served_safely(tmp_path):
    root, out = tmp_path / "ui", tmp_path / "gizli.txt"
    (root / "alt").mkdir(parents=True)
    out.write_text("gizli")
    (root / "index.html").write_text("<p>ğ")
    (root / "a.js").write_text("1")
    (root / "b.bin").write_bytes(b"x" * (1 << 21))
    (root / "kacak.txt").symlink_to(out)
    f = Files(root, html=True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=f), base_url="http://x") as c:
        assert (await c.get("/")).text == "<p>ğ" and "javascript" in (await c.get("/a.js")).headers["content-type"]
        for bad in ("/kacak.txt", "/%2e%2e/gizli.txt", "/alt", "/yok", "/a.js%00", "/..%5cgizli.txt"):
            assert (await c.get(bad)).status_code == 404, bad
        r = await c.get("/a.js")
        assert (await c.get("/a.js", headers={"if-none-match": r.headers["etag"]})).status_code == 304
        (root / "a.js").write_text("yeni")
        assert (await c.get("/a.js")).text == "yeni"               # güncellenen dosya eskisini göstermez
        h = await c.head("/b.bin")
        assert h.headers["content-length"] == str(1 << 21) and not h.content and len((await c.get("/b.bin")).content) == 1 << 21
        assert (await c.post("/a.js")).status_code == 405


def test_pool_is_complete_from_the_start():
    p = isci.pool(4, "deneme")
    assert len(p._threads) == 4
    p.shutdown()
