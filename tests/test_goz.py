"""Telefonun kamerası ve telefondan gelen arama: izinsiz kare çıkmaz, tanınmayan arama içeri giremez."""
import asyncio
import base64
import json
import time

import pytest

from conftest import answer, say
from gamm.bridges import web_ara as W
from gamm.core.muhur import pack, unpack

b64 = W.b64

KARE = base64.b64encode(b"\xff\xd8\xff" + b"0" * 60).decode()
KUTU = [{"i": 1, "ad": "Bisiklet", "x": .1, "y": .1, "w": .4, "h": .4}, {"i": 2, "ad": "İnsan", "x": .5, "y": .1, "w": .2, "h": .8}]


def test_seal_opens_only_with_same_key_call_and_side():
    k, k2 = b64(b"a" * 32), b64(b"b" * 32)
    z = pack(k, {"iz": "çğş" * 200, "an": 5}, "c" * 16, "t")
    assert unpack(k, z, "c" * 16, "t") == {"iz": "çğş" * 200, "an": 5}
    for args in ((k2, z, "c" * 16, "t"), (k, z, "d" * 16, "t"), (k, z, "c" * 16, "p"), (k, z[:-4] + "AAAA", "c" * 16, "t"), (k, "kısa", "c" * 16, "t")):
        with pytest.raises(ValueError):
            unpack(*args)


@pytest.fixture
async def hat(make, net):
    app = await make()
    app.tts.problem = lambda: None
    app.stt.pick = lambda: object()
    app.webcall.listen = lambda: asyncio.sleep(99)
    answer(app, "always", "always")
    await app.commands["webcall.pair"]({})
    await app.commands["webcall.paired"]({})
    return app


def offer(app, cid, key=None, **more):
    return {"metadata": {"id": cid, "z": pack(key or app.webcall.key, {"iz": "x", "an": time.time() * 1000, **more}, cid, "t")}, "sdp": {"type": "offer", "sdp": "v=0"}}


async def test_phone_can_call_and_replay_or_stranger_cannot(hat):
    w, ring = hat.webcall, hat.bus.open("webcall.ring")
    w._got("OFFER", offer(hat, "a" * 16, key=b64(b"z" * 32)))     # başkasının anahtarı
    w._got("OFFER", offer(hat, "b" * 16, an=(time.time() - 3600) * 1000))      # eski kayıt
    await asyncio.sleep(.1)
    assert not ring._q and w.state == ""
    p, tok = offer(hat, "c" * 16), hat.bus.open("chat.token")
    w._got("OFFER", p)
    assert (await asyncio.wait_for(ring.get(), 2)).data["id"] == "c" * 16
    msg = hat.bus.open("webcall.msg")
    w.met.set()
    await hat.commands["webcall.ready"]({"id": "c" * 16})
    assert (await asyncio.wait_for(msg.get(), 2)).data["payload"] == p
    await hat.commands["webcall.up"]({"id": "c" * 16})
    assert "Buyurun efendim" in (await asyncio.wait_for(tok.get(), 3)).data["text"] and w.state == "gorusme"
    await hat.commands["webcall.hangup"]({})
    for _ in range(100):
        if not w.state:
            break
        await asyncio.sleep(.05)
    assert not w.state and not w.id
    w._got("OFFER", p)                                           # aynı teklif ikinci kez açılmaz
    await asyncio.sleep(.1)
    assert not ring._q and w.state == ""


async def test_line_is_open_only_while_wanted(hat):
    w = hat.webcall
    assert w.inbound is True
    w.manage()
    assert w.ears and not w.ears.done()
    await hat.commands["webcall.inbound"]({"on": False})
    assert w.ears is None and json.loads((hat.cfg.data / "web_ara.json").read_text())["inbound"] is False
    ring = hat.bus.open("webcall.ring")
    w._got("OFFER", offer(hat, "d" * 16))
    await asyncio.sleep(.1)
    assert not ring._q
    await hat.commands["webcall.inbound"]({"on": True})
    await hat.commands["webcall.forget"]({})
    assert w.ears is None


async def test_frame_needs_camera_consent_and_people_stay_people(make, net):
    app = await make()
    n = len(net.cloud)
    app.approvals.timeout = .05                                  # cevap yok = hayır
    await app.commands["eye.name"]({"image": KARE, "boxes": KUTU})
    assert len(net.cloud) == n                                   # onaysız buluta gitmedi, bilgisayardaki model baktı
    seen = {}

    async def ask(prompt, *, needs, only, images, max_tokens, info):
        seen.update(needs=needs, only=only, images=images, prompt=prompt)
        return json.dumps({"kutular": [{"i": 1, "ad": "Dağ bisikleti", "bilgi": [["Malzeme", "Alüminyum"], ["Fiyatı", "yaklaşık 9.000 TL"], "bozuk", ["", "x"]]}, {"i": 2, "ad": "Ünlü oyuncu X", "bilgi": [["Yaş", "40"]]}, {"i": 9, "ad": "yok"}], "ayrica": ["Ağaç", 5]})
    app.brain.ask = ask
    r = await app.commands["eye.name"]({"image": KARE, "boxes": KUTU})
    assert r["names"] == {1: {"ad": "Dağ bisikleti", "bilgi": [["Malzeme", "Alüminyum"], ["Fiyatı", "yaklaşık 9.000 TL"]], "not": "yaklaşık 9.000 TL"}, 2: {"ad": "İnsan", "bilgi": [], "not": ""}} and r["also"][0] == "Ağaç"
    assert seen["needs"] == {"camera"} and seen["only"] and seen["images"] == [KARE]
    with pytest.raises(ValueError):
        await app.commands["eye.name"]({"image": base64.b64encode(b"GIF89a").decode(), "boxes": []})


async def test_phone_camera_words_only_in_a_call(make, net):
    app = await make()
    got = []
    app.bus.on("ui.command", handler=lambda ev: got.append((ev.data["name"], ev.data.get("on", ev.data.get("q")))) or asyncio.sleep(0), name="t")
    (app.cfg.data / "models" / "nesne").mkdir(parents=True)
    (app.cfg.data / "models" / "nesne" / "nesne.tflite").write_bytes(b"x")
    await say(app, "kamerayı aç")
    assert "Sistemler yükleniyor" in (await say(app, "analiz modunu aç"))["text"]
    await asyncio.sleep(.05)
    assert ("pc.scan", True) in got                              # görüşme yoksa bu bilgisayarın kamerası
    await app.commands["eye.state"]({"cam": True, "yer": "pc"})
    await say(app, "bu ne")
    await asyncio.sleep(.05)
    assert got[-1] == ("pc.look", "bu ne")
    await app.commands["eye.state"]({"cam": False, "yer": "pc"})
    assert not [g for g in got if g[0].startswith("phone.")]      # görüşme yokken "kamerayı aç" bilgisayarın kamerasıdır
    app.webcall.state = "gorusme"
    assert "Kamerayı açıyorum" in (await say(app, "kamerayı aç"))["text"]
    assert "kamerası kapalı" in (await say(app, "ne görüyorsun"))["text"]
    await app.commands["eye.state"]({"cam": True})
    for t in ("Analiz modunu aç.", "analiz modunu kapat", "etrafı analiz et", "bu ne", "şunun fiyatı ne kadar", "kamerayı kapat"):
        await say(app, t)
    await asyncio.sleep(.05)
    assert [g for g in got if g[0].startswith("phone.")] == [("phone.camera", True), ("phone.scan", True), ("phone.scan", False), ("phone.scan", True), ("phone.look", "bu ne"), ("phone.look", "şunun fiyatı ne kadar"), ("phone.camera", False)]


async def test_only_one_line_even_when_called_right_after_pairing(hat):
    n, w = [], hat.webcall

    async def listen():
        n.append(1)
        try:
            w.met.set()
            await asyncio.sleep(99)
        finally:
            n.pop()
    w.listen = listen
    t = asyncio.create_task(w.ring("x"))                         # sürekli hat daha açılmadan arama
    await asyncio.sleep(.1)
    w.manage()
    await asyncio.sleep(.05)
    assert len(n) == 1 and w.met.is_set()
    w.stop.set()
    with pytest.raises(ValueError):
        await asyncio.wait_for(t, 3)
    await asyncio.sleep(.05)
    assert len(n) == 1 and w.met.is_set()                        # arama bitti, telefondan aranma hattı duruyor
    await hat.commands["webcall.inbound"]({"on": False})
    await asyncio.sleep(.05)
    assert not n


async def test_object_details_never_queue_and_give_way_to_the_user(make, net, monkeypatch):
    """2.18.0'da istekler yerel modelde birikiyor, GAMM analiz kapandıktan sonra bile cevap veremiyordu."""
    app = await make()
    for fn in app.starts:
        if fn.__module__.endswith("goz"):
            await fn()
    going, ended = [], []

    async def ask(prompt, **kw):
        going.append(1)
        try:
            await asyncio.sleep(30)
        finally:
            ended.append(1)
    app.brain.ask = ask
    name = lambda: app.commands["eye.name"]({"image": KARE, "boxes": KUTU})
    first = asyncio.create_task(name())
    await asyncio.sleep(.05)
    assert (await name())["again"] and len(going) == 1           # biri sürerken ikincisi başlamaz
    app.bus.publish("chat.user", {"text": "selam", "session": "x"})
    assert (await asyncio.wait_for(first, 1))["again"] and ended == [1]      # kullanıcı konuşunca bırakılır
    second = asyncio.create_task(name())
    await asyncio.sleep(.05)
    await app.commands["eye.state"]({"cam": False, "yer": "pc"})
    assert (await asyncio.wait_for(second, 1))["again"] and len(ended) == 2  # kamera kapanınca bırakılır

    async def slow(prompt, *, info, **kw):
        info["provider"] = "ollama"
        await asyncio.sleep(.05)
        return '{"kutular": [], "ayrica": []}'
    app.brain.ask = slow
    from gamm.bridges import goz
    assert not (await name())["heavy"]
    monkeypatch.setattr(goz, "AGIR", .01)
    assert (await name())["heavy"]                               # ağır bilgisayarda kendiliğinden sormayı keser


async def test_stuck_speech_worker_is_replaced(make, monkeypatch):
    import time as t
    from gamm.voice import tts
    app = await make()
    monkeypatch.setattr(tts, "LONG", .1)
    monkeypatch.setattr(tts, "FIRST", .1)
    v, slow = app.tts, [True]
    v.problem = lambda: None

    def run(text, speed):
        if slow.pop() if slow else False:
            t.sleep(1)
        return {"text": text}
    v._run = run
    with pytest.raises(ValueError, match="takıldı"):
        await v.say("bir")
    assert (await asyncio.wait_for(v.say("iki"), .5))["text"] == "iki"      # takılan cümle sonrakini bekletmez


async def test_silent_core_writes_where_it_is_stuck(make, caplog):
    app = await make()
    for fn in app.starts:
        if fn.__module__.endswith("doktor"):
            await fn()
    await asyncio.sleep(.3)
    time.sleep(6.5)                                              # döngüyü bilerek kilitle
    await asyncio.sleep(.6)
    assert "cevap vermiyor" in caplog.text and "test_goz.py" in caplog.text
    assert any("test_goz.py" in x["during"] for x in app.lags)


async def test_cannot_hear_you_heals_the_voice(make):
    app = await make()
    app.tts.problem = lambda: None
    sub = app.bus.open("ui.command")
    for t in ("sesini duyamıyorum", "Seni duymuyorum!", "sesin gelmiyor", "niye konuşmuyorsun?"):
        await app.commands["prefs.set"]({"speak": False})
        assert "yeniledim" in (await say(app, t))["text"]
        assert app.prefs.value["speak"] and sub._q.pop().data["name"] == "voice.reset"


async def test_calling_again_replaces_the_broken_call(hat):
    w, ring = hat.webcall, hat.bus.open("webcall.ring")
    w._got("OFFER", offer(hat, "1" * 16))
    assert (await asyncio.wait_for(ring.get(), 2)).data["id"] == "1" * 16 and w.state      # ilk arama yarıda kaldı
    w._got("OFFER", offer(hat, "2" * 16, key=b64(b"z" * 32)))     # yabancı, süren aramayı düşüremez
    await asyncio.sleep(.1)
    assert w.id == "1" * 16 and not w.stop.is_set()
    w._got("OFFER", offer(hat, "3" * 16))
    assert (await asyncio.wait_for(ring.get(), 6)).data["id"] == "3" * 16 and w.id == "3" * 16
    w.stop.set()


async def test_voice_is_ready_before_the_first_word(make, monkeypatch):
    app = await make()
    order = []

    async def tts():
        order.append("konuşma")

    async def stt():
        order.append("dinleme")
    app.tts.warm, app.stt.engines[0].warm = tts, stt
    app.stt.engines[0].problem = lambda: None
    await app._ready()
    assert order == ["konuşma"]                                  # mikrofon hiç kullanılmadıysa büyük model yüklenmez
    await app.commands["voice.warm"]({})
    order.clear()
    await app._ready()
    assert order == ["konuşma", "dinleme"]
    order.clear()
    app.stt.pick = lambda: app.stt.engines[1]                    # Groq dinliyor
    await app._ready()
    assert order == ["konuşma"]
