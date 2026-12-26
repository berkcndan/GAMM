import base64
import json
import time

import pytest

from conftest import answer, say
from gamm.bridges import disari
from gamm.bridges.telefon import ALL
from gamm.core import muhur


def test_seal_matches_the_standard():
    # NIST GCM, AES-256, deneme 16
    k = bytes.fromhex("feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308")
    p = bytes.fromhex("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39")
    out = muhur.gcm(k, bytes.fromhex("cafebabefacedbaddecaf888"), p, bytes.fromhex("feedfacedeadbeeffeedfacedeadbeefabaddad2"))
    assert out[-16:].hex() == "76fc6ece0f4e1768cddf8853bb2d551b" and out[:8].hex() == "522dc1f099567d07"


@pytest.fixture
async def out(make, net):
    app = await make()
    net.web["ntfy.sh"] = {}
    app.webcall.key, app.webcall.topic, app.webcall.paired = "A" * 43, "gammhat0011223344", True
    app.reminders.call["topic"] = "gamm-denemekonusu"
    app.gate.grant("webtel", ALL, "session")
    app.gate.grant("ntfy", {"query"}, "session")
    app.net_ = net
    return app


def pushes(app):
    return [json.loads(r.content) for r in app.net_.cloud]


async def test_news_reach_the_phone_only_when_away_and_sealed(out, monkeypatch):
    AES = pytest.importorskip("cryptography.hazmat.primitives.ciphers.aead").AESGCM
    monkeypatch.setattr(disari, "idle", lambda: None)
    assert not await out.away.tell("Hatırlatma", "gizli ilaç")
    asked = answer(out, "always")
    assert "haber veririm" in (await say(out, "ben çıkıyorum"))["text"] and "okuyamaz" in asked[0]["detail"]
    assert await out.away.tell("Hatırlatma", "gizli ilaç")
    p = pushes(out)[-1]
    assert "gizli" not in json.dumps(p, ensure_ascii=False) and out.webcall.key not in json.dumps(p)
    z, i = p["click"].split("#m=")[1].split("&i=")
    un = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    raw = un(z)
    import zlib
    assert json.loads(zlib.decompress(AES(un(out.webcall.key)).decrypt(raw[:12], raw[12:], f"gamm|{i}|p".encode()))) == {"b": "Hatırlatma", "y": "gizli ilaç"}
    await say(out, "geldim")
    assert not await out.away.tell("Hatırlatma", "x")


async def test_no_consent_no_news(out):
    answer(out, "deny")
    assert "veremeyeceğim" in (await say(out, "dışarı çıkıyorum"))["text"]
    n = len(pushes(out))
    out.away.since = time.time()
    assert not await out.away.tell("a", "b") and len(pushes(out)) == n


async def test_idle_computer_counts_as_away_and_touch_ends_it(out, monkeypatch):
    answer(out, "always")
    await out.commands["away.set"]({"on": True})
    now = [10.0]
    monkeypatch.setattr(disari, "idle", lambda: now[0])
    assert not out.away.away
    now[0] = 301
    assert out.away.away
    out.away.since, now[0] = time.time() - 10, 1
    assert out.away.away                                         # çıkarken fareye son dokunuş dönüş sayılmaz
    out.away.since = time.time() - 600
    assert not out.away.away and not out.away.since


async def test_same_person_is_not_repeated(out, monkeypatch):
    monkeypatch.setattr(disari, "idle", lambda: 999)
    answer(out, "always")
    await out.commands["away.set"]({"on": True})
    assert await out.away.tell("Ece", "Sana yazdı", "ece") and not await out.away.tell("Ece", "Sana yazdı", "ece") and await out.away.tell("Can", "Sana yazdı", "can")


async def test_reminder_goes_to_phone(out, monkeypatch):
    import asyncio
    monkeypatch.setattr(disari, "idle", lambda: 999)
    answer(out, "always")
    await out.commands["away.set"]({"on": True})
    n = len(pushes(out))
    out.reminders.alert("çayı al")
    await asyncio.sleep(.1)
    assert len(pushes(out)) == n + 1


async def test_other_sentences_do_not_mean_leaving(out):
    for t in ("ali dışarı çıkıyor mu", "nereye gidiyorum ben bilmiyorum", "geldim mi sence", "sınavdan çıktım çok kötüydü"):
        h = out.tools.match(t)
        assert not h or h[0].name not in ("disari_cik", "eve_geldim"), t
