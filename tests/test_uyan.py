import asyncio
import json
from datetime import datetime

import pytest

from conftest import answer, say
from gamm.bridges import oyun as O
from gamm.bridges.hatirlat import when
from gamm.voice.uyan import find, valid

P = "Uyan, baba eve geldi"


@pytest.mark.parametrize("text,rest", [("Uyan baba eve geldi.", ""), ("Uyan baba eve geldi, hava nasıl?", "hava nasıl"), ("yan baba eve geldik, saat kaç", "saat kaç"), ("Uyan baba yere geldi", ""), ("Hadi uyan baba eve geldi", "")])
def test_phrase_opens(text, rest):
    assert find(text, P) == rest


@pytest.mark.parametrize("text", ["Baba eve geldi mi?", "Uyandım, eve gidiyorum", "Kanka arkana bak geliyorlar", "efendim", "", "Dün filmde adam uyan baba eve geldi dedi", "Altyazı M.K."])
def test_everything_else_stays_asleep(text):
    assert find(text, P) is None


def test_everyday_speech_never_matches_suggestions():
    for p in ("Uyan, işimiz var", "Sistemleri başlat", "Neredesin eski dostum", "Gözlerini aç dostum", "Uyan bakalım ortak"):
        assert find(p + ", saat kaç", valid(p)) == "saat kaç"
        for t in ("Uyan artık", "İşimiz var bugün", "Sistemler çöktü", "Neredesin oğlum", "Gözünü aç lan", "Düşman geliyor sağdan", "Ateş et ateş et", "Tamam tamam", "Bakalım ne olacak"):
            assert find(t, p) is None


@pytest.mark.parametrize("text,rest", [("Uyan.", ""), ("uyan!", ""), ("Uyan, uyan!", ""), ("Uyan, saat kaç?", "saat kaç"), ("Uyan artık lan", None), ("Uyanık ol", None), ("Uyandım", None), ("Hadi uyan be", None), ("yan", None), ("Dayan!", None), ("Efendim", None), ("Tamam", None), ("", None)])
def test_single_word_must_stand_alone(text, rest):
    assert find(text, valid("Uyan")) == rest


def test_short_phrases_are_refused():
    for bad in ("hey", "", "aç"):
        with pytest.raises(ValueError):
            valid(bad)
    assert find("Karanlıktan çık bana saati söyle", valid("Karanlıktan çık")) == "bana saati söyle"


class Eng:
    speculative = False

    def __init__(self, *t):
        self.t, self.n = list(t), 0

    def problem(self):
        return None

    async def transcribe(self, pcm):
        self.n += 1
        return self.t.pop(0)


async def test_asleep_hears_nothing_and_leaves_no_trace(make, net):
    app = await make()
    await app.commands["prefs.set"]({"wake": True, "wake_phrase": P})
    cloud, eng = Eng("bulut"), Eng("kanka arkana bak", "uyan baba eve geldi", "not al: süt", "uyu", "not al: ekmek")
    app.stt.engines = (eng, cloud)
    app.wake.human = lambda pcm: True
    now = [100.0]
    app.wake.clock = lambda: now[0]
    v, finals, states = app.voice(), app.bus.open("voice.final"), app.bus.open("state.changed")

    async def hear():
        v.start("1"); v.feed(b"\1\0" * 8000); v.pause(); v.end()
        r = (await asyncio.wait_for(finals.get(), 2)).data["text"]
        await asyncio.sleep(.05)
        return r
    assert await hear() == "" and not app.archive.sessions() and not states._q and cloud.n == 0
    await hear()
    assert "efendim" in app.archive.messages(app.assistant.session)[-1]["text"] and app.wake.awake
    assert await hear() == "not al: süt" and app.archive.notes()[0]["text"] == "süt"
    await hear()
    assert not app.wake.awake and await hear() == "" and len(app.archive.notes()) == 1
    app.wake.touch()
    now[0] += 61
    assert not app.wake.awake


async def test_noise_never_reaches_transcription(make):
    app = await make()
    await app.commands["prefs.set"]({"wake": True})
    e = Eng("uyan baba eve geldi")
    app.stt.engines = (e, e)
    app.wake.human = lambda pcm: False
    v = app.voice()
    v.start("1"); v.feed(b"\1\0" * 8000); v.end()
    await asyncio.sleep(.1)
    assert e.n == 0 and not app.wake.awake


# ---- oyun modu ----
def test_only_known_fullscreen_foreground_is_a_game():
    s, none = r"D:\SteamLibrary\steamapps\common\Cyberpunk 2077\bin\x64\Cyberpunk2077.exe", set()
    assert O.is_game(s, True, none, none) and not O.is_game(s, False, none, none) and not O.is_game(s, True, none, {"cyberpunk2077.exe"})
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Steam\steam.exe", r"C:\Program Files\VideoLAN\VLC\vlc.exe", r"D:\SteamLibrary\steamapps\common\wallpaper_engine\wallpaper64.exe", r"C:\Araclar\sunum.exe", ""):
        assert not O.is_game(p, True, none, none)
    assert O.is_game(r"C:\Oyunlarim\eski.exe", True, {"eski.exe"}, none)


def test_alt_tab_does_not_flip_mode():
    t = [0.0]
    s = O.Settle(lambda: t[0])
    out = []
    for i in range(60):
        t[0] += 1
        out.append(s.push(i not in (3, 30, 31, 32, 33, 34)))
    assert out.index(True) >= 11 and all(out[out.index(True):])


async def test_game_mode_shortens_attention(make):
    app = await make()
    await app.commands["prefs.set"]({"wake": True})
    app.wake.touch()
    app.wake.game = True
    a = app.wake.until
    app.wake.touch()
    assert app.wake.until < a


# ---- hatırlatıcı ----
NOW = datetime(2026, 12, 25, 14, 10).timestamp()


@pytest.mark.parametrize("t,at,rest", [("20 dakika sonra ocağı hatırlat", (25, 14, 30), "ocağı"), ("yarın 9:30'da toplantıyı hatırlat", (26, 9, 30), "toplantıyı"), ("yarın 9'da beni ara: toplantı", (26, 9, 0), "toplantı"), ("akşam yedi buçukta çöpü hatırlat", (25, 19, 30), "çöpü"),
                                      ("9'da maç var hatırlat", (25, 21, 0), "maç var"), ("yarın sabah altıda beni uyandır", (26, 6, 0), ""), ("pazar 10'da berberi hatırlat", (27, 10, 0), "berberi"), ("gece 11'de kapıyı hatırlat", (25, 23, 0), "kapıyı")])
def test_turkish_times(t, at, rest):
    w = when(t, NOW)
    d = datetime.fromtimestamp(w[0])
    assert (d.day, d.hour, d.minute) == at and w[2] == rest


def test_unclear_times_are_not_guessed():
    assert when("toplantıyı hatırlat", NOW) is None and when("bugün 13:00'te x hatırlat", NOW) is None and when("saat 27'de hatırlat", NOW) is None


async def test_reminder_fires_once_and_survives_restart(make):
    app = await make()
    r = app.reminders
    r.clock = lambda: NOW
    assert "hatırlatacağım: ocağı" in (await say(app, "20 dakika sonra ocağı hatırlat"))["text"]
    b = await make()
    r = b.reminders
    due = b.bus.open("remind.due")
    r.clock = lambda: NOW + 1201
    await r.tick(); await r.tick()
    assert len(due._q) == 1 and not r.items and b.archive.messages(b.assistant.session)[-1]["text"] == "Hatırlatıyorum: ocağı"


async def test_daily_repeats_and_plain_remember_still_works(make):
    app = await make()
    r = app.reminders
    r.clock = lambda: NOW
    await say(app, "her gün sabah 8'de ilacımı hatırlat")
    first = r.items[0]["at"]
    r.clock = lambda: first + 1
    await r.tick()
    assert r.items[0]["at"] == pytest.approx(first + 86400, abs=3700)
    await say(app, "hatırla: her gün kahve içerim")
    assert app.profile.cards and len(r.items) == 1


async def test_call_rings_then_phone_without_content(make, net):
    app = await make()
    r = app.reminders
    r.call["wait"] = .05
    net.web["ntfy.sh"] = {}
    assert await r.ring("gizli konu", force=True) == "cevapsiz" and not net.cloud
    asked = answer(app, "always")
    await app.commands["remind.set"]({"phone": True})
    assert len(r.call["topic"]) > 20 and "herkes okuyabilir" in asked[0]["detail"]
    assert await r.ring("gizli konu", force=True) == "telefon"
    b = json.loads(net.cloud[-1].content)
    assert "gizli" not in str(b) and b["priority"] == 5
    r.call["wait"] = 2
    due = app.bus.open("remind.due")
    t = asyncio.create_task(r.ring("toplantı", force=True))
    ev = await due.get()
    await app.commands["remind.answer"]({"id": ev.data["id"], "ok": True})
    assert await t == "acildi" and app.archive.messages(app.assistant.session)[-1]["text"] == "Merhaba efendim. toplantı. Sizi dinliyorum."


async def test_chosen_person_triggers_call_and_night_is_quiet(make):
    app = await make()
    assert "Ece Kaya yazınca" in (await say(app, "Ece Kaya yazınca beni ara"))["text"]
    for s in app.starts:
        await s()
    r = app.reminders
    r.call["wait"], r.clock = .05, lambda: NOW
    due = app.bus.open("remind.due")
    for who in ("Ahmet", "Ece Kaya"):
        app.bus.publish("bridge.message", {"bridge": "whatsapp", "who": who, "where": "WhatsApp"})
    await asyncio.sleep(.2)
    assert len(due._q) == 1
    r.clock = lambda: datetime(2026, 12, 25, 3).timestamp()
    assert await r.ring("x") == "gece" and len(due._q) == 1


async def test_call_is_a_real_conversation(make):
    app = await make()
    await app.commands["prefs.set"]({"wake": True, "wake_phrase": P})
    eng = Eng("not al: süt", "10 dakika sonra tekrar ara", "tamam görüşürüz")
    app.stt.engines = (eng, eng)
    app.wake.human = lambda pcm: True
    r, due, st, v, fin = app.reminders, app.bus.open("remind.due"), app.bus.open("call.state"), app.voice(), app.bus.open("voice.final")
    assert not app.wake.awake and app.assistant.style() == ""
    await say(app, "beni ara")
    tok = app.bus.open("chat.token")
    await app.commands["remind.answer"]({"id": (await asyncio.wait_for(due.get(), 2)).data["id"], "ok": True})
    assert "Merhaba efendim" in (await asyncio.wait_for(tok.get(), 2)).data["text"]
    assert (await asyncio.wait_for(st.get(), 2)).data["on"] and app.wake.awake and "iki kısa cümle" in app.assistant.style()

    async def hear():
        v.start("1"); v.feed(b"\1\0" * 8000); v.end()
        await asyncio.wait_for(fin.get(), 2)
        await asyncio.sleep(.1)
    await hear()                                                 # söz söylemeden konuşulur
    assert app.archive.notes()[0]["text"] == "süt"
    await hear()
    assert r.items[0]["call"] and r.items[0]["text"] == "Aramamı istemiştiniz"
    await hear()
    assert not (await asyncio.wait_for(st.get(), 2)).data["on"] and not app.wake.awake and r.talk is None
    assert app.archive.messages(app.assistant.session)[-1]["text"] == "Görüşürüz efendim."


async def test_forgotten_call_hangs_up(make):
    app = await make()
    r, t = app.reminders, [100.0]
    app.wake.clock = lambda: t[0]
    r.begin("x")
    t[0] += 121
    task = asyncio.create_task(r.loop())
    await asyncio.sleep(.1)
    task.cancel()
    assert r.talk is None and not app.wake.hold


async def test_male_voice_replaces_old_one_without_restart(make):
    app = await make()
    m = app.cfg.data / "models"
    for d in ("tts", "tts-erkek"):
        assert app.tts.path.name == "tts"
        (m / d / "espeak-ng-data").mkdir(parents=True)
        (m / d / "voice.onnx").write_text("")
        (m / d / "tokens.txt").write_text("")
    assert app.tts.path.name == "tts-erkek"
