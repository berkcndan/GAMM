import asyncio

import pytest

from gamm.core.bus import Bus


async def test_contract_enforced():
    b = Bus()
    with pytest.raises(ValueError):
        b.publish("uydurma.olay")
    with pytest.raises(ValueError):
        b.publish("chat.user", {"text": "oturum yok"})


async def test_broken_and_stuck_listeners_do_not_affect_others():
    b, got = Bus(), []

    async def broken(ev):
        raise RuntimeError("küre çöktü")

    async def stuck(ev):
        await asyncio.sleep(999)

    async def fine(ev):
        got.append(ev.type)
    b.on("*", handler=broken, name="a"); b.on("*", handler=stuck, name="b"); b.on("*", handler=fine, name="c")
    for _ in range(5):
        b.publish("ui.ready")
    await asyncio.sleep(.02)
    assert len(got) == 5
    await b.close()


async def test_overflow_drops_lossy_but_never_silently_drops_important():
    b = Bus()
    s = b.open("*", limit=3)
    for i in range(10):
        b.publish("visual.status", {"part": str(i), "ok": True})
    assert not s.closed and s.dropped == 7
    for _ in range(3):
        b.publish("ui.ready")
    assert not s.closed
    b.publish("ui.ready")
    assert s.closed and s.overflowed
