"""Köşe kartları, kamera modu, kapatma, Jarvis, havuz, dedikodu ve ses motoru seçimi."""
import asyncio

import pytest

from conftest import answer, say
from gamm.voice.stt import SttError


class Shell:
    def __init__(self):
        self.calls = []

    async def call(self, op, **k):
        self.calls.append((op, k))


async def test_close_yourself_really_closes(make, monkeypatch):
    app = await make()
    app.egress.shell = sh = Shell()
    real = asyncio.sleep
    monkeypatch.setattr("gamm.eye.kose.asyncio.sleep", lambda s: real(0))
    for t in ("kendini kapat", "Gamm, kendini kapat.", "kendimi kapat", "uygulamayı kapat", "kapan"):
        await say(app, t)
    await real(.05)
    assert [c[0] for c in sh.calls] == ["quit"] * 5
    await say(app, "arka plana geç")
    await real(.05)
    assert sh.calls[-1][0] == "hide"


@pytest.mark.parametrize("text,at,kind", [("hava durumunu sağ üst köşeye koy", "sag-ust", "hava"), ("doları sol alta al", "sol-alt", "doviz"), ("saati köşeye yerleştir", "sag-ust", "saat"),
                                          ("sol üst köşeye şunu yaz: yarın sınav var", "sol-ust", "metin"), ("hatırlatıcıları sağ alt köşeye koy", "sag-alt", "hatirlatma")])
async def test_corner_commands(make, text, at, kind):
    app = await make()
    app.approvals.timeout = .05
    await say(app, text)
    c = app.prefs.value["corners"]
    assert list(c) == [at] and c[at]["tur"] == kind and (kind != "metin" or c[at]["metin"] == "yarın sınav var")


async def test_corner_moves_and_clears(make):
    app = await make()
    await say(app, "saati sol üst köşeye koy")
    await say(app, "saati sağ alt köşeye koy")
    assert list(app.prefs.value["corners"]) == ["sag-alt"]
    await say(app, "köşeleri temizle")
    assert app.prefs.value["corners"] == {}


async def test_camera_mode_command(make):
    app = await make()
    ui = app.bus.open("ui.command")
    await say(app, "kamera modu")
    await say(app, "kamera modundan çık")
    assert [e.data["on"] for e in ui._q] == [True, False]


async def test_jarvis_talks_back(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "session")
    await say(app, "nasılsın iyi misin")
    body = net.to("api.groq.com")[-1].content.decode()
    assert "Jarvis" in body and "nasıl olduğunu sor" in body
    app.persona.update({"preset": "sessiz"})
    assert "Jarvis" not in app.persona.prompt()


async def test_groq_ear_needs_consent_and_falls_back(make):
    app = await make()
    asked = answer(app, "deny", "always")
    with pytest.raises(ValueError):
        await app.commands["stt.set"]({"engine": "groq"})
    assert app.prefs.value["stt"] == "yerel"
    await app.commands["stt.set"]({"engine": "groq"})
    assert "audio" in app.gate.granted("groq") and len(asked) == 2

    class E:
        speculative = False

        def __init__(self, r):
            self.r, self.n = r, 0

        def problem(self):
            return None

        async def transcribe(self, pcm):
            self.n += 1
            if self.r is None:
                raise SttError("yok")
            return self.r
    local, cloud = E("not al: yerel"), E(None)
    app.stt.engines = (local, cloud)
    v, fin = app.voice(), app.bus.open("voice.final")
    v.start("1"); v.feed(b"\1\0" * 8000); v.end()
    assert (await asyncio.wait_for(fin.get(), 2)).data["text"] == "not al: yerel" and cloud.n == local.n == 1
    app.wake.human = lambda *a: False                            # tıkırtı hiçbir motora gitmez
    v.start("2"); v.feed(b"\1\0" * 8000); v.end()
    assert (await asyncio.wait_for(fin.get(), 2)).data["text"] == "" and cloud.n == local.n == 1


class Acc:
    pace, state, on = 0, {"whatsapp": "hazir", "instagram": "hazir"}, {"whatsapp": True, "instagram": True}

    def __init__(self, app):
        self.app, self.seen = app, []
        self.chats = {"whatsapp": [{"name": "Ece Kaya", "unread": 0}, {"name": "Okunmamış", "unread": 2}, {"name": "Grup", "unread": 0}, {"name": "Mert", "unread": 0}], "instagram": [{"name": "ecekaya_", "unread": 0}, {"name": "Ali, Veli", "unread": 0, "group": True}]}

    async def ready(self, k):
        pass

    async def every(self, k):
        return self.chats[k]

    async def look(self, ad):
        return await self.inspect("whatsapp", ad)

    async def inspect(self, k, name, who="", patience=0):
        self.seen.append(name)
        if name == "Grup":
            return {"choose": ["a", "b"]}
        key = self.app.people.ensure(k, name.lower(), name)
        self.app.people.cards[key]["character"] = {"traits": [{"title": "Şakacı", "text": "Hep espri yapıyor", "n": 3}], "tip": "", "stats": [], "from": 40, "ts": __import__("time").time()}
        return {"name": name, "key": key}


async def test_pool_and_gossip(make, net):
    app = await make()
    app.accounts = a = Acc(app)
    assert "WhatsApp ve Instagram" in (await say(app, "kişi havuzu oluştur"))["text"]
    await app.pool.task
    assert a.seen == ["Ece Kaya", "ecekaya_", "Grup", "Mert"]                 # okunmamış sohbet açılmadı
    assert "3 kişi ekledim" in app.archive.messages(app.assistant.session)[-1]["text"]
    app.gate.grant("groq", {"contact", "chat"}, "session")
    n = len(net.cloud)
    for t in ("Ece hakkında dedikodu yapalım", "Ece hakkında ne düşünüyorsun"):
        await say(app, t)
        body = net.cloud[-1].content.decode()
        assert "Hep espri yap" in body and "UYDURMA" in body and "Mert" not in body
    assert len(net.cloud) == n + 2
    await say(app, "ekonomi hakkında ne düşünüyorsun")
    assert "dedikodu yapıyorsun" not in net.cloud[-1].content.decode()
    assert "Şakacı" in (await say(app, "Mert nasıl birisi"))["text"]


async def test_mentioned_person_needs_contact_consent(make, net):
    app = await make()
    app.accounts = Acc(app)
    await app.accounts.inspect("whatsapp", "Ece Kaya")
    app.gate.grant("groq", {"chat"}, "session")
    await say(app, "Ece Kaya bana neden kızmış olabilir")
    assert "Hep espri" not in net.cloud[-1].content.decode()
    app.gate.grant("groq", {"contact"}, "session")
    await say(app, "sence Ece Kaya ile konuşmalı mıyım")
    assert "Hep espri" in net.cloud[-1].content.decode()


async def test_male_voice_is_asked_once(make, monkeypatch):
    monkeypatch.setenv("GAMM_ENV", "x")
    real = asyncio.sleep
    monkeypatch.setattr("gamm.bridges.kurulum.asyncio.sleep", lambda s: real(0))
    app = await make()
    asked = answer(app, "deny")
    app.spawn = lambda c, real_spawn=app.spawn: real_spawn(c)
    boot = [s for s in app.starts if s.__module__.endswith("kurulum")]
    for _ in range(2):
        await boot[0]()
        await real(.1)
    assert [a["title"] for a in asked] == ["Daha doğal bir ses indireyim mi?"]
