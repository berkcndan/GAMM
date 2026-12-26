import asyncio
import json

import pytest

from conftest import answer, say
from gamm.bridges.telefon import ALL
from gamm.voice.session import VoiceSession


async def test_plain_forget_removes_the_last_exchange(make):
    app = await make()
    answer(app, "yes", "yes")
    await say(app, "hatırla: kedimin adı Pamuk")
    assert any("Pamuk" in c["text"] for c in app.profile.cards)
    assert "Unuttum" in (await say(app, "unut"))["text"]
    assert not any("Pamuk" in c["text"] for c in app.profile.cards) and not [h for h in app.archive.search("Pamuk") if "unut" not in h["text"]]


async def test_named_forget_reaches_old_chats(make):
    app = await make()
    app.gate.set_lock(True)
    s = app.archive.new_session()
    app.archive.add_message(s, "user", "annemin doğum günü 12 mayıs")
    keep = app.archive.add_message(s, "user", "yarın dişçi var")
    app.archive.add_note("Annemin doğum gününe çiçek al")
    seen = answer(app, "yes")
    r = (await say(app, "annemin doğum gününü unut"))["text"]
    assert "Unuttum. 2" in r and "12 mayıs" in seen[0]["detail"]
    assert [m["id"] for m in app.archive.messages(s)] == [keep] and not app.archive.notes()


async def test_forget_needs_approval_and_says_so(make):
    app = await make()
    answer(app, "deny")
    await say(app, "not al: kasa şifresi 1234")
    assert "onaya bas" in (await say(app, "bunu unut"))["text"] and app.archive.notes()


async def test_sentences_that_are_not_forget(make):
    app = await make()
    for t in ("anahtarı evde unuttum", "sakın unutma", "beni asla unut deme", "telefonumu unut", "ne unut dedin"):
        h = app.tools.match(t)
        assert not h or h[0].name not in ("unut", "sonu_unut"), t
    for t in ("unut", "Unut.", "bunu unut", "unut gitsin", "az önce dediğimi unut", "gamm, unut bunu"):
        assert app.tools.match(t)[0].name == "sonu_unut", t


async def test_forgetting_the_phone_tells_the_phone(make, net):
    app = await make()
    net.web["ntfy.sh"] = {}
    app.webcall.key, app.webcall.topic, app.webcall.paired = "A" * 43, "gammhat0011223344", True
    app.reminders.call["topic"] = "gamm-denemekonusu"
    app.gate.grant("webtel", ALL, "session")
    app.gate.grant("ntfy", {"query"}, "session")
    assert "unuttum" in (await say(app, "telefonumu unut"))["text"]
    assert "#m=" in json.loads(net.cloud[-1].content)["click"] and not app.webcall.paired and not app.reminders.call["topic"]
    assert "yok" in (await say(app, "telefonumu unut"))["text"]


class Wake:
    on = hold = False
    awake = True
    on_bye = None

    def human(self, *a):
        return True

    def hear(self, t):
        return "devam", t


@pytest.fixture
async def voice(make):
    app = await make()
    w, states = Wake(), []
    s = VoiceSession(app.bus, app.stt, app.assistant.submit, app.assistant.cancel, str, wake=w)
    app.bus.publish_, real = None, app.bus.publish
    app.bus.publish = lambda t, d=None, **k: (states.append(d["state"]) if t == "state.changed" else None, real(t, d, **k))[1]
    return s, w, states


async def test_listening_is_cleared_even_if_it_fell_asleep(voice):
    s, w, states = voice
    s.start("1")
    w.awake = False                                              # telefon kapandı: uykuya geçti
    s.cancel()
    assert states == ["listening", "idle"]
    w.awake = True
    s.start("2")
    s.feed(b"\0" * 3200)
    s.end()
    w.awake = False
    await asyncio.gather(*s._jobs)
    assert states[-1] == "idle" and "thinking" in states


async def test_slow_transcription_gives_up(voice, monkeypatch):
    from gamm.voice import session
    monkeypatch.setattr(session, "SLOW", .05)
    s, w, states = voice

    class Slow:
        renewed = 0

        def renew(self):
            self.renewed += 1

        speculative = False

        def problem(self):
            return None

        async def transcribe(self, pcm):
            await asyncio.sleep(9)
    s.stt.engines = (Slow(),)
    s.stt.first = lambda: "yerel"
    s.start("1")
    s.feed(b"\1" * 3200)
    s.end()
    await asyncio.gather(*s._jobs)
    assert states[-1] == "idle"
