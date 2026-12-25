import asyncio
import os
import struct

import pytest

from conftest import answer, say
from gamm.bridges import telefon as T
from gamm.core import hat
from gamm.core.privacy import PrivacyBlocked
from gamm.core.srtp import Aes, Srtp
from santral import start

pytest.importorskip("sherpa_onnx")


def test_srtp_matches_the_standard():
    assert Aes(bytes(range(16))).block(0x00112233445566778899AABBCCDDEEFF).hex() == "69c4e0d86a7b0430d8cdb78070b4c55a"
    s = Srtp(bytes.fromhex("E1F97A0D3E018BE0D64FA32C06DE41390EC675AD498AFEEBB6960B3AABE6"))
    assert s.salt == 0x30CBBC08863D8C85D49DB34A9AE1 and s.auth.hex() == "cebe321f6ff7716b6fd4ab49af256a156d38baa4"


def test_srtp_rejects_replay_and_tampering_across_rollover():
    k = os.urandom(30)
    a, b = Srtp(k), Srtp(k)
    for i in range(80):
        p = struct.pack(">BBHII", 0x80, 8, (65500 + i) & 65535, i, 7) + os.urandom(160)
        q = a.protect(p)
        assert b.unprotect(q[:20] + bytes([q[20] ^ 1]) + q[21:]) is None
        assert b.unprotect(q) == p and b.unprotect(q) is None


def test_g711_tables():
    dec, enc = T.tables()
    assert (dec[0][0], dec[0][255], dec[0][128]) == (-32124, 0, 32124) and (dec[8][0xD5], dec[8][0x55], dec[8][0xAA]) == (8, -8, 32256)


def test_encryption_is_never_silently_dropped():
    m = hat.Media(True, lambda *a: None)
    with pytest.raises(hat.SipError, match="şifreli"):
        m.remote(b"v=0\r\nc=IN IP4 1.2.3.4\r\nm=audio 5000 RTP/AVP 8\r\n")


@pytest.fixture
async def line(make):
    made = []

    async def _line(mode="yanki", grant=True, **env):
        app, pbx = await make(GAMM_TELEFON_SIFRE="gizli", **env), await start(mode)
        made.append(pbx)
        app.tts.problem = lambda: None

        async def tts(t, speed=1.0):
            import base64
            app.said.append(t)
            return {"rate": 8000, "pcm": base64.b64encode(b"\x00\x20" * 800).decode()}
        app.said, app.tts.say = [], tts

        class E:
            speculative = False
            said = []

            def problem(self):
                return None

            async def transcribe(self, pcm):
                return self.said.pop(0) if self.said else ""
        app.ear = E()
        app.stt.engines = (app.ear, app.ear)
        app.phone.set.update(on=True, way="numara", server="127.0.0.1", port=pbx.port, user="gamm", target="+905550000000", tls=False)
        app.gate.hosts["telefon"] = "127.0.0.1"
        if grant:
            app.gate.grant("telefon", T.ALL, "session")
        return app, pbx
    yield _line
    for p in made:
        p.close()


async def test_no_call_without_consent(line):
    app, pbx = await line(grant=False)
    with pytest.raises(ValueError, match="izni"):
        await app.phone.ring("x")
    with pytest.raises(PrivacyBlocked):
        await app.phone.connect()
    assert not pbx.seen


async def test_reason_is_told_only_to_a_person(line, monkeypatch):
    for heard, result in (("sinyal sesinden sonra mesaj bırakın", "cevapsiz"), ("efendim buyur", "konustu")):
        app, pbx = await line()
        t = asyncio.create_task(app.phone.ring("gizli toplantı"))
        while app.phone.state != "gorusme":
            await asyncio.sleep(.02)
        await asyncio.sleep(.8)
        assert "gizli" not in " ".join(app.said)
        app.bus.publish("voice.final", {"utt": "t", "text": heard, "ms": 1})
        if result == "konustu":
            while "gizli toplantı." not in " ".join(app.said):
                await asyncio.sleep(.02)
            assert app.wake.hold and app.assistant.style()
            app.phone.hangup()
        assert await asyncio.wait_for(t, 12) == result
        assert ("gizli" in " ".join(app.said)) == (result == "konustu")
        assert pbx.bye == 1 and not app.wake.hold and pbx.frames
        assert any("Expires: 0" in m for m in pbx.seen)          # hesaptan çıkıldı


async def test_busy_ringing_and_lock(line, monkeypatch):
    app, pbx = await line("mesgul")
    with pytest.raises(ValueError, match="meşgul"):
        await app.phone.ring("x")
    monkeypatch.setattr(T, "RING", .4)
    app, pbx = await line("calar")
    with pytest.raises(ValueError, match="açılmadı"):
        await app.phone.ring("x")
    assert any(m.startswith("CANCEL") for m in pbx.seen)
    app, pbx = await line()
    for s in app.starts:
        if s.__module__.endswith("telefon"):
            await s()
    t = asyncio.create_task(app.phone.ring("x"))
    while app.phone.state != "gorusme":
        await asyncio.sleep(.02)
    app.gate.set_lock(True)
    assert await asyncio.wait_for(t, 6) == "cevapsiz" and pbx.bye == 1


async def test_daily_limit_and_settings(line):
    app, pbx = await line()
    app.phone.log = [__import__("time").time()] * T.MAX_CALLS
    with pytest.raises(ValueError, match="fazla aramam"):
        await app.phone.ring("x")
    app.gate.revoke("telefon")
    asked = answer(app, "always", "always")
    s = app.commands["phone.set"]
    with pytest.raises(ValueError, match="İki ayrı hesap"):
        await s({"way": "linphone", "user": "a.b", "target": "sip:A.B@sip.linphone.org"})
    with pytest.raises(ValueError, match="ülke koduyla"):
        await s({"way": "numara", "user": "ab", "target": "155", "server": "sip.x.com"})
    await s({"way": "numara", "user": "gamm", "target": "0555 000 00 00", "server": f"127.0.0.1:{pbx.port}", "password": "yeni şifre!"})
    assert app.phone.set["target"] == "+905550000000" and app.phone.set["on"] and app.cfg.get("GAMM_TELEFON_SIFRE") == "yeni şifre!"
    assert "yeni şifre" not in str(app.phone.view()) and "ŞİFRESİZ" in asked[0]["detail"]


async def test_computer_first_then_phone(line):
    app, pbx = await line("mesgul")
    app.reminders.call["wait"] = .05
    assert await app.reminders.ring("x", force=True) == "cevapsiz"
    assert any(m.startswith("INVITE") for m in pbx.seen)


def test_whole_sentence_repeats_are_collapsed():
    from gamm.voice.stt import clean
    assert clean("Saat kaç Saat kaç") == "Saat kaç" and clean("çok çok güzel") == "çok çok güzel" and clean("hadi hadi") == "hadi hadi"
