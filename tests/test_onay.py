"""Telefonda onay: metin eksiksiz okunur, yalnızca açık "evet" geçer, tehlikeli işler sesle onaylanmaz."""
import asyncio

import pytest


@pytest.fixture
async def call(make):
    app = await make()
    app.reminders.talk = "web"
    app.v = app.voice()
    return app


async def ask(app, action="msg.send", detail="WhatsApp · Ece", preview="akşam geliyorum", kind="send"):
    t = asyncio.create_task(app.perms.allow(action, "user", detail, preview=preview, kind=kind))
    await asyncio.sleep(0)
    return t, app.approvals.pending()[0]


async def test_the_whole_message_is_read_and_yes_sends(call):
    t, d = await ask(call)
    assert "WhatsApp · Ece" in d["speech"] and "akşam geliyorum" in d["speech"] and d["spoken"] and d["timeout"] >= 180
    assert call.v.decide("Evet.") and await t


@pytest.mark.parametrize("said,want", [("Hayır.", False), ("yok gönderme", False), ("vazgeçtim", False), ("evet gönder", True), ("tamam onaylıyorum", True)])
async def test_answers(call, said, want):
    t, _ = await ask(call)
    assert call.v.decide(said) and await t is want


async def test_a_yes_inside_a_sentence_is_not_consent(call):
    t, _ = await ask(call)
    asked = call.bus.open("approval.unclear")
    for s in ("evet dedim ama emin değilim", "sence evet mi desem", "tamam da önce saati söyle"):
        assert call.v.decide(s) and not t.done()
    assert "Anlayamadım" in (await asked.get()).data["text"]
    assert not call.v.decide("bana hava durumunu anlat")        # ısrarla başka şey söylüyor: söz sohbete gider
    assert call.approvals.answer(call.approvals.pending()[0]["id"], "deny") and not await t


async def test_dangerous_or_long_things_need_a_tap(call):
    for a in ({"action": "pc.command", "detail": "del x", "preview": "", "kind": "action"}, {"preview": "a" * 700}):
        t, d = await ask(call, **a)
        assert not d["spoken"] and call.v.decide("evet") and not t.done()
        assert call.approvals.answer(d["id"], "yes") and await t      # telefondaki ya da ekrandaki düğme


async def test_outside_a_call_voice_never_approves(call):
    call.reminders.talk = None
    t, d = await ask(call)
    assert not call.v.decide("evet") and not t.done() and d["timeout"] < 180
    call.approvals.answer(d["id"], "deny")
    assert not await t


async def test_privacy_yes_is_for_this_session_only(call):
    t = asyncio.create_task(call.approvals.ask("Groq'a gitsin mi?", "Mesajın gidecek.", [("once", "Bu kez"), ("session", "Oturum"), ("always", "Her zaman"), ("deny", "Hayır")], kind="privacy"))
    await asyncio.sleep(0)
    assert call.v.decide("evet") and (await t).choice == "session"


def test_misheard_words():
    from gamm.core.approvals import verdict
    for s in ("Anaylıyorum.", "Evet onaylı.", "onaylıyorum", "Evet, onaylıyorum efendim"):
        assert verdict(s) is True, s
    for s in ("onaylamıyorum", "Evet onaylama", "gönderme", "hayır", "evet ama gönderme", "istemiyorum evet"):
        assert verdict(s) is False, s
    for s in ("elit", "çamım gönder", "onay ne demek", "evet mi", ""):
        assert verdict(s) is None, s
