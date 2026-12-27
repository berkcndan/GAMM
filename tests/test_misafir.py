"""Arkadaş erişimi: yalnızca ders komutları, ayrı kayıt, kullanıcının ekranına ve sohbetine hiçbir şey düşmez, izin kalkınca durur."""
import json
import time

import pytest

from gamm.bridges.misafir import CLOUDS, DAILY, topic
from gamm.core.muhur import pack

KEY = "fizik/2/2"


@pytest.fixture
async def app(make):
    return await make()


async def friend(app, name="Ece"):
    return (await app.commands["guest.add"]({"ad": name, "onay": True}))[-1]


async def test_key_needs_owner_approval(app):
    asked = app.bus.open("approval.request")
    with pytest.raises(ValueError, match="oluşturulmadı"):
        await app.commands["guest.add"]({"ad": "Ece"})
    assert not asked._q and not await app.commands["guest.view"]({}) and "misafir" not in app.gate.granted("groq")
    g = await friend(app)
    assert g["kod"].startswith("gamm_") and g["link"].endswith(g["kod"][5:]) and all("misafir" in app.gate.granted(c) for c in CLOUDS)
    assert "chat" not in app.gate.granted("groq")                # kendi sohbetin için izin sayılmaz


async def test_friend_only_reaches_study_and_stays_private(app, net):
    g = await friend(app)
    run, asked = app.commands["guest.run"], app.bus.open("approval.request")
    for bad in ("study.shot", "study.open", "memory.search", "guest.view", "pc.shell", "archive.list", "prefs.set"):
        assert "x" in await run({"g": g["id"], "c": bad, "d": {}}), bad
    said = []
    app.assistant.say = lambda *a, **k: said.append(a)
    net.queue["groq"] = [json.dumps({"ozet": "V = I·R", "bolumler": [{"baslik": "Yasa", "metin": "Gerilim akımla doğru orantılıdır."}]}, ensure_ascii=False)]
    r = await run({"g": g["id"], "c": "study.lesson", "d": {"key": KEY}})
    assert r["r"]["ozet"] == "V = I·R" and not said
    n = (await run({"g": g["id"], "c": "notes.save", "d": {"metin": "özel notum", "key": KEY}}))["r"]
    assert n["id"] == 1 and not await app.commands["notes.list"]({}) and KEY not in app.study.topics
    room = app.guests.rooms[g["id"]]
    room.study.start(5)
    room.study.timer["bitis"] = time.time() - 1
    room.study.step()
    assert not said and not app.study.timer["mod"] and not app.study.focus       # sayacı da kendisinin
    assert "özel" not in json.dumps(await app.commands["guest.view"]({}), ensure_ascii=False) and not asked._q
    assert "Ece" in (await run({"g": g["id"], "c": "notes.pdf", "d": {}}))["r"]["html"]
    o = await friend(app, "Can")
    assert (await run({"g": o["id"], "c": "notes.list", "d": {}}))["r"] == []    # arkadaşlar birbirini görmez


async def test_revoked_or_spent_access_stops_without_asking(app, net):
    g = await friend(app)
    run, q = app.commands["guest.run"], {"g": g["id"], "c": "study.step", "d": {"zincir": ["Kesirler"]}}
    n = len(net.cloud)
    app.gate.revoke("groq", {"misafir"})
    assert "kapatmış" in (await run(q))["x"] and len(net.cloud) == n
    app.gate.grant("groq", {"misafir"}, "always")
    app.guests.rooms[g["id"]].used[1] = DAILY
    assert "hakkın doldu" in (await run(q))["x"] and len(net.cloud) == n
    await app.commands["guest.set"]({"id": g["id"], "on": False})
    assert "kapalı" in (await run({"g": g["id"], "c": "study.view"}))["x"]
    folder = app.cfg.data / "misafir" / g["id"]
    assert folder.exists()
    await app.commands["guest.drop"]({"id": g["id"]})
    assert not folder.exists() and "misafir" not in app.gate.granted("groq")
    with pytest.raises(ValueError, match="silinmiş"):
        await run(q)


async def test_only_sealed_fresh_offers_reach_the_ui(app):
    await friend(app)
    g, got = app.guests.items[0], app.bus.open("guest.offer")
    src, cid = topic(g["key"]) + "tabc", "0011223344556677"
    p = lambda key=g["key"], c=cid, an=None: {"metadata": {"id": c, "z": pack(key, {"iz": "x", "an": an or time.time() * 1000}, c, "t")}}
    for bad in (p(key="A" * 43), p(an=1000.0), {}, None, {"metadata": {"id": cid, "z": "!!"}}):
        app.guests.offer(g, src, bad)
    assert not got._q
    app.guests.offer(g, src, p())
    app.guests.offer(g, src, p())                                # aynı teklifin tekrarı
    assert len(got._q) == 1


async def test_friend_is_told_the_owner_fixes_the_api_key(app, net):
    from gamm.brain.providers import http_error
    assert [http_error(*x).kind for x in ((401, {}, ""), (403, {}, "Access denied. Please check your network settings."), (403, {}, "API key not valid"), (400, {}, "User location is not supported"))] == ["auth", "net", "auth", "net"]
    g = await friend(app)
    text = app.guests.room(app.guests.get(g["id"])).model_yok([{"provider": "groq", "why": "anahtar geçersiz"}, {"provider": "ollama", "why": "Ollama çalışmıyor"}])
    assert "senin bir şey girmen gerekmez" in text and "Ollama" not in text
