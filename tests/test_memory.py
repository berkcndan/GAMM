import pytest

from gamm.core.bus import Bus
from gamm.memory import learn
from gamm.memory.archive import Archive
from gamm.memory.keeper import Keeper
from gamm.memory.profile import Profile
from conftest import answer, say

DAY = 86400


class Clock:
    t = 1_800_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def prof(tmp_path, clock):
    out = []
    p = Profile(tmp_path, Bus(), lambda c, why: out.append((c["text"], why)), clock)
    p.out = out
    return p


def test_decay_stages(prof, clock):
    c = prof.learn("project", "GAMM üzerinde çalışıyorum", source="told")    # yarı ömür 45 gün
    assert prof.power(c) == 1
    clock.t += 45 * DAY
    assert prof.power(c) == pytest.approx(.5) and prof.status(c) == "active"
    clock.t += 45 * DAY
    assert prof.status(c) == "faded" and "GAMM" not in prof.context("GAMM")
    clock.t += 60 * DAY
    assert prof.sweep() == 1 and not prof.cards
    assert prof.out == [("GAMM üzerinde çalışıyorum", "zamanla süzüldü")]


def test_repetition_strengthens_and_revives(prof, clock):
    c = prof.learn("preference", "sade tasarım severim")
    clock.t += 120 * DAY
    assert prof.status(c) == "faded"
    again = prof.learn("preference", "sade tasarımı severim")
    assert again["id"] == c["id"] and prof.status(again) == "active" and again["half_life"] > 90


def test_pinned_never_decays(prof, clock):
    c = prof.learn("fact", "alerjim fıstık", source="told")
    prof.pin(c["id"], True)
    clock.t += 5000 * DAY
    assert prof.sweep() == 0 and "fıstık" in prof.context("yemek")


def test_changed_mind_replaces(prof):
    prof.learn("preference", "kahve severim")
    prof.learn("dislike", "kahve sevmem")
    assert [c["text"] for c in prof.cards] == ["kahve sevmem"] and "yerini aldı" in prof.out[0][1]


def test_profile_survives_restart_and_corruption(tmp_path, prof):
    prof.learn("fact", "bir"); prof.learn("fact", "ikinci bilgi")
    assert len(Profile(tmp_path, Bus()).cards) == 2
    (tmp_path / "profile.json").write_text('{"cards": [')
    assert len(Profile(tmp_path, Bus()).cards) == 1        # bir önceki sağlam yedek


def test_forget_leaves_no_trace_on_disk(tmp_path, prof):
    c = prof.learn("fact", "SILINECEK bilgi")
    prof.learn("fact", "kalacak olan")
    prof.remove(c["id"])
    assert not any("SILINECEK" in f.read_text() for f in tmp_path.glob("profile*"))


def test_learning_rules():
    assert learn.extract("Adım Deniz. Kahve sevmem.") == [("name", "Deniz"), ("dislike", "Kahve sevmem")]
    assert learn.extract("Bundan sonra bana kısa cevap ver") == [("style", "Bundan sonra bana kısa cevap ver")]
    for s in ("Annem kahve sevmez.", "Sence kahve sevmem normal mi?", "Seni seviyorum GAMM", "Saat kaç", "Sonraki adım Ankara turu"):
        assert learn.extract(s) == []


def test_archive_is_durable_without_close(tmp_path):
    a = Archive(tmp_path)
    s = a.new_session()
    a.add_message(s, "user", "çökmeden önceki mesaj")
    a.add_note("Kırmızıyı seçtik", "decision")
    b = Archive(tmp_path)                                    # a kapatılmadı: çökme benzetimi
    assert b.resume_or_new() == s and b.messages(s)[0]["text"] == "çökmeden önceki mesaj"
    assert b.notes()[0]["text"] == "Kırmızıyı seçtik"


def test_turkish_search_and_decay_priority(tmp_path, clock):
    a = Archive(tmp_path, clock)
    a.add_note("Işıklandırma için mavi seçildi", "decision")
    s = a.new_session()
    a.add_message(s, "user", "ışıklandırma mavi mi olsa acaba")
    clock.t += 200 * DAY
    a.add_message(a.new_session(), "user", "ışıklandırma mavi mi olsa yine")
    hits = a.search("ISIKLANDIRMAYI")
    assert [h["kind"] for h in hits] == ["decision", "user", "user"] and hits[1]["ts"] > hits[2]["ts"]
    assert a.search('"; DROP TABLE notes; --') == [] and a.search("AND OR NOT ( *") == []


async def test_keeper_summarises_old_chats_but_keeps_text(tmp_path, clock):
    a = Archive(tmp_path, clock)
    s = a.new_session()
    a.add_message(s, "user", "Tatil için Ege turu planlayalım")

    async def no_llm(_):
        return None
    k = Keeper(a, Profile(tmp_path, Bus(), clock=clock), no_llm)
    assert (await k.once())["summarized"] == 0
    clock.t += 4 * DAY
    assert (await k.once())["summarized"] == 1
    assert "Ege" in a.sessions()[0]["summary"] and a.messages(s)


async def test_note_command_works_without_any_model(make, net):
    app = await make(GROQ_API_KEY="", GEMINI_API_KEY="")
    net.fail["ollama"] = "down"
    await say(app, "karar: açılış cuma günü")
    assert app.archive.notes()[0]["kind"] == "decision" and not net.cloud


async def test_forget_asks_first(make):
    app = await make()
    await say(app, "hatırla: araba plakam 34 ABC")
    asked = answer(app, "deny", "yes")
    assert (await say(app, "unut: araba plakam"))["text"].startswith("Silmedim") and app.profile.cards
    await say(app, "unut: araba plakam")
    assert not app.profile.cards and "34 ABC" in asked[0]["detail"]


async def test_deleted_session_leaves_search(make):
    app = await make()
    s = app.archive.new_session()
    app.archive.add_message(s, "user", "zeplin")
    app.archive.delete_session(s)
    assert app.archive.search("zeplin") == [] and app.archive.messages(s) == []
