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
    assert re.fullmatch(re.escape(W.PAGE) + r"#k=[\w-]{43}&t=gamm-hat-[\w-]+", link) and "uçtan uca şifreli" in asked[-2]["detail"]
    assert w.webcall.problem() is None and "key" not in w.webcall.view()


async def test_full_call(w, net):
    link, _ = await pair(w)
    ring, end, tok = w.bus.open("webcall.ring"), w.bus.open("webcall.end"), w.bus.open("chat.token")
    t = asyncio.create_task(w.webcall.ring("gizli toplantı"))
    cid = (await asyncio.wait_for(ring.get(), 2)).data["id"]
    assert not net.cloud                                         # hat hazır olmadan bildirim gitmez
    await w.commands["webcall.send"]({"call": "baska", "d": "x"})
    assert not net.cloud
    await w.commands["webcall.send"]({"call": cid, "d": "ZARF"})
    while len(net.cloud) < 2:
        await asyncio.sleep(.02)
    push = json.loads(net.cloud[-1].content)
    assert push["click"] == f"{W.PAGE}#c={cid}" and "gizli" not in str(push) and w.webcall.key not in str([r.content for r in net.cloud])
    await w.commands["webcall.up"]({"id": cid, "mode": "canli"})
    assert "gizli toplantı" in (await asyncio.wait_for(tok.get(), 3)).data["text"] and w.wake.hold
    await w.commands["webcall.hangup"]({})
    assert await asyncio.wait_for(t, 3) == "konustu" and not w.wake.hold and len(end._q) == 1


async def test_reject_and_revoked_permission(w, net):
    await pair(w)
    for how in ("reject", "revoke"):
        ring = w.bus.open("webcall.ring")
        t = asyncio.create_task(w.webcall.ring("x"))
        cid = (await asyncio.wait_for(ring.get(), 2)).data["id"]
        await w.commands["webcall.send"]({"call": cid, "d": "Z"})
        if how == "reject":
            await w.commands["webcall.reject"]({})
            assert await asyncio.wait_for(t, 3) == "reddetti"
            continue
        await w.commands["webcall.up"]({"id": cid})
        await asyncio.sleep(.1)
        w.gate.revoke("webtel", ALL)
        assert await asyncio.wait_for(t, 3) == "konustu" and not w.webcall.state


async def test_only_envelopes_from_the_phone_are_passed(w):
    await pair(w)
    w.webcall.id = "a" * 16
    got = w.bus.open("webcall.msg")
    for m in ({"message": "düz yazı"}, {"message": json.dumps({"c": "a" * 16, "f": "p", "d": "kendi"})}, {"message": json.dumps({"c": "b" * 16, "f": "t", "d": "başka"})},
              {"attachment": {"name": "a" * 16 + "-t-1.bin", "url": "https://kotu.example/x", "size": 5}}, {"message": json.dumps({"c": "a" * 16, "f": "t", "d": "tamam"})}):
        await w.webcall._got(m)
    assert [e.data["d"] for e in got._q] == ["tamam"]


async def test_voice_command_explains_pairing(w):
    assert "karekod" in (await say(w, "telefonumu ara"))["text"]
