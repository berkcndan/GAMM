import pytest

from conftest import say
from gamm.bridges import karsila


async def test_hello_is_answered_at_once_without_a_model(make):
    app = await make()
    app.gate.set_lock(True)
    for t in ("merhaba", "Merhaba.", "selam gamm", "naber", "nasılsın", "gamm, günaydın", "iyi akşamlar", "selam, nasılsın"):
        r = await say(app, t)
        assert "efendim" in r["text"] and r["text"].endswith("?"), (t, r)
    for t in ("merhaba hava nasıl", "nasılsın diye sordu ece", "selam söyle ona"):
        h = app.tools.match(t)
        assert not h or h[0].name != "selam", t


async def test_coming_home_asks_about_the_day_and_tells_what_was_missed(make):
    app = await make()
    app.away.away_ = True
    app.welcome.names, app.welcome.due = ["Ece", "Can", "Ece"], ["çayı al"]
    r = (await say(app, "ben geldim"))["text"]
    assert r.startswith("Hoş geldiniz efendim.") and "Ece, Can yazdı" in r and "çayı al" in r and r.endswith("?")
    assert "yazdı" not in (await say(app, "geldim"))["text"]


@pytest.fixture
async def back(make):
    app = await make()
    now = [1_800_000_000.0]
    app.welcome.clock = lambda: now[0]
    said = []
    app.assistant.say = lambda t, **k: said.append(t)
    return app, now, said


async def test_touching_the_computer_after_a_break_greets_once(back):
    app, now, said = back
    w = app.welcome
    assert not w.step(10) and not w.step(karsila.GONE - 1) and not w.step(1)
    w.step(karsila.GONE + 1)
    assert w.step(1) and len(said) == 1 and not w.step(1)
    w.step(karsila.GONE + 1)
    now[0] += 600
    assert not w.step(1)                                         # saatte bir
    now[0] += karsila.AGAIN
    app.prefs.update({"greet": False})
    w.step(karsila.GONE + 1)
    assert not w.step(1)
    app.prefs.update({"greet": True})
    app.wake.game = True
    w.step(karsila.GONE + 1)
    assert not w.step(1) and len(said) == 1


def test_questions_fit_the_hour():
    assert [karsila.part(h) for h in (6, 12, 19, 23, 3)] == ["sabah", "gun", "aksam", "gece", "gece"]


async def test_starts_a_chat_now_and_then_but_never_nags(back):
    app, now, said = back
    w = app.welcome
    w.heard, w.next, w.last = now[0], 0, 0
    import datetime
    now[0] = datetime.datetime(2027, 3, 3, 14, 0).timestamp()
    w.heard = now[0]
    assert not w.chat(1)                                         # az önce konuştuk
    now[0] += karsila.TALK
    assert not w.chat(500) and not said                          # başında değil
    now[0] += 61
    app.wake.game = True
    assert not w.chat(1)
    app.wake.game = False
    now[0] += 61
    assert w.chat(1) and said[-1].startswith("Efendim, ") and said[-1].endswith("?")
    first = w.next - now[0]
    now[0] = w.next + 1
    assert w.chat(1) and w.next - now[0] > first * 1.2           # cevap yoksa araları açılır
    w.spoke()
    assert w.ignored == 0
    app.prefs.update({"chatty": False})
    now[0] = max(w.next, now[0]) + karsila.TALK
    n = len(said)
    assert not w.chat(1) and len(said) == n


async def test_brings_up_what_the_user_told(back):
    app, now, said = back
    app.profile.learn("goal" if "goal" in __import__("gamm.memory.profile", fromlist=["KINDS"]).KINDS else "project", "robot projesini bitireceğim", source="told")
    assert "robot projesini" in karsila._topic(app, []) and karsila._topic(app, [app.profile.cards[0]["id"]]) is None
