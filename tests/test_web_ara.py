"""Telefonla konuşma: izinsiz başlamaz, neden bildirimde yazmaz, eşleşmeyen zarfı taşımaz."""
import asyncio
import json
import re

import pytest

from conftest import answer, say
from gamm.bridges import web_ara as W
from gamm.bridges.telefon import ALL


@pytest.fixture
async def w(make, net):
    app = await make()
    net.web["ntfy.sh"] = {}
    app.tts.problem = lambda: None
    app.stt.pick = lambda: object()
    app.webcall.listen = lambda: asyncio.sleep(99)
    return app


async def pair(app):
    asked = answer(app, "always", "always")
    link = (await app.commands["webcall.pair"]({}))["link"]
    await app.commands["webcall.paired"]({})
    return link, asked


async def test_pairing_needs_two_consents(w, net):
    w.approvals.timeout = .05                                   # cevap yok = hayır
    with pytest.raises(ValueError, match="Açılmadı"):
        await w.commands["webcall.pair"]({})
    assert not w.webcall.key and not net.cloud and "eşleşmemiş" in w.webcall.problem()
    w.approvals.timeout = 2
    link, asked = await pair(w)
    assert re.fullmatch(re.escape(W.PAGE) + r"#k=[\w-]{43}&t=gammhat[0-9a-f]+&b=gamm-[\w-]+", link) and "uçtan uca şifreli" in asked[-2]["detail"]
    assert w.webcall.problem() is None and "key" not in w.webcall.view()


async def ready(app, ring):
    cid = (await asyncio.wait_for(ring.get(), 2)).data["id"]
    app.webcall.met.set()
    await app.commands["webcall.ready"]({"id": cid})
    return cid


async def test_full_call(w, net):
    await pair(w)
    ring, end, tok = w.bus.open("webcall.ring"), w.bus.open("webcall.end"), w.bus.open("chat.token")
    t = asyncio.create_task(w.webcall.ring("gizli toplantı"))
    await asyncio.sleep(.1)
    assert not net.cloud                                         # hat hazır olmadan bildirim gitmez
    cid = await ready(w, ring)
    while not net.cloud:
        await asyncio.sleep(.02)
    push = json.loads(net.cloud[-1].content)
    assert push["click"] == f"{W.PAGE}#c={cid}&v=2" and "gizli" not in str(push) and w.webcall.key not in str(push)
    await w.commands["webcall.up"]({"id": cid})
    assert "gizli toplantı" in (await asyncio.wait_for(tok.get(), 3)).data["text"] and w.wake.hold
    await w.commands["webcall.hangup"]({})
    assert await asyncio.wait_for(t, 3) == "konustu" and not w.wake.hold and len(end._q) == 1


async def test_reject_and_revoked_permission(w, net):
    await pair(w)
    for how in ("reject", "revoke"):
        ring = w.bus.open("webcall.ring")
        t = asyncio.create_task(w.webcall.ring("x"))
        cid = await ready(w, ring)
        if how == "reject":
            while w.webcall.state != "caliyor":
                await asyncio.sleep(.02)
            w.webcall._got("LEAVE", None)
            assert await asyncio.wait_for(t, 3) == "reddetti"
            continue
        await w.commands["webcall.up"]({"id": cid})
        await asyncio.sleep(.1)
        w.gate.revoke("webtel", ALL)
        assert await asyncio.wait_for(t, 3) == "konustu" and not w.webcall.state


async def test_strangers_and_junk_are_ignored(w):
    await pair(w)
    got = w.bus.open("webcall.msg")
    w.webcall._got("LEAVE", None)                                # çalmıyorken ret bir şey yapmaz
    for kind, p in (("OFFER", "düz"), ("ANSWER", {}), ("OFFER", {"x": "y" * 70_000}), ("OFFER", {"sdp": {}})):
        w.webcall._got(kind, p)
    assert [e.data["payload"] for e in got._q] == [{"sdp": {}}] and not w.webcall.stop.is_set()


async def test_voice_command_explains_pairing(w):
    assert "karekod" in (await say(w, "telefonumu ara"))["text"]
