"""Yayın modu, ekran öğretmeni, sohbette görsel, ses dosyası, beat önerisi."""
import asyncio
import base64
import json
import wave

import pytest

from conftest import answer, say
from gamm.bridges import yayin
from gamm.brain import beat
from gamm.voice import sesdosya

JPG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 60).decode()


class Shell:
    def __init__(self, down):
        self.log, self.down = [], down

    async def call(self, op, timeout=0, **a):
        self.log.append((op, a))
        return {"yayin_kare": {"jpg": JPG, "w": 2000, "h": 1000, "x0": 100, "y0": 0}, "yayin_kes": JPG, "indirilenler": str(self.down)}.get(op)

    def did(self, op):
        return [a for o, a in self.log if o == op]


class Hand:
    def __init__(self):
        self.log = []

    def touch(self, x, y, times=1, right=False):
        self.log.append((x, y, times, right))

    def write(self, t):
        self.log.append(t)

    def target(self):
        return 1, "FL Studio"

    def items(self, h):
        return []


@pytest.fixture
async def app(make, net, tmp_path):
    a = await make()
    a.egress.shell, a.screen = Shell(tmp_path / "indir"), Hand()
    return a


def feed(net, *rows):
    net.queue["groq"] = [json.dumps(r, ensure_ascii=False) for r in rows]


async def live(app):
    answer(app, "yes")
    assert "Yayındayım" in (await say(app, "yayını aç"))["text"]


async def test_nothing_leaves_or_moves_without_the_stream(app, net):
    n = len(net.cloud)
    assert "yayını aç" in (await say(app, "kaydete dokun"))["text"]
    answer(app, "deny")
    await say(app, "yayını aç")
    assert not app.stream.on and len(net.cloud) == n and not app.screen.log and "screen" not in app.gate.granted("groq")


async def test_touch_is_found_twice_and_scaled_to_the_real_screen(app, net):
    await live(app)
    feed(net, {"var": True, "ad": "Kaydet", "x": 500, "y": 500}, {"var": True, "x": 750, "y": 500})
    assert "Kaydet" in (await say(app, "kaydete dokun"))["text"]
    assert app.screen.log == [(round(100 + (.38 + .75 * .24) * 2000), 500, 1, False)]      # ikinci bakış yeri düzeltti
    assert app.egress.shell.did("yayin_isaret")[0]["tur"] == "dokun"
    body = json.loads(net.cloud[-1].content)
    assert "image_url" in json.dumps(body) and "kaydet" in net.cloud[-2].content.decode().lower()
    feed(net, {"var": False, "neden": "öyle bir düğme yok"})
    assert "göremedim" in (await say(app, "olmayana dokun"))["text"] and len(app.screen.log) == 1
    await say(app, "yayını kapat")
    assert not app.stream.on and "screen" not in app.gate.granted("groq")               # izin yayınla birlikte biter


async def test_risky_touch_asks_every_time_and_sequences_run_in_order(app, net, monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", (lambda real: lambda s, *a: real(0))(asyncio.sleep))
    await live(app)
    feed(net, {"var": True, "ad": "Şimdi satın al", "x": 10, "y": 10}, {"var": False})
    answer(app, "deny")
    assert "Dokunmadım" in (await say(app, "şu turuncuya dokun"))["text"] and not app.screen.log
    assert yayin.split("dosyaya dokun sonra yeni projeye dokun") == ["dosyaya dokun", "yeni projeye dokun"] and yayin.split("ekmek ve süt al") is None
    feed(net, {"var": True, "ad": "Dosya", "x": 10, "y": 10}, {"var": False}, {"var": True, "ad": "Yeni", "x": 500, "y": 10}, {"var": False})
    await say(app, "dosyaya dokun sonra yeni projeye dokun")
    assert [p[0] for p in app.screen.log] == [120, 1100]
    await say(app, "buraya merhaba dünya yaz")
    assert app.screen.log[-1] == "merhaba dünya"


async def test_question_on_the_bar_goes_with_the_frame(app, net):
    await app.stream.listen()
    await live(app)
    app.gate.grant("groq", {"chat"}, "session")
    net.queue["groq"] = ["Bu bir mikser."]
    app.stream_event({"ne": "komut", "metin": "bu ne işe yarıyor"})
    for _ in range(100):
        await asyncio.sleep(.02)
        if any(m.get("cevap", "").startswith("Bu bir") for m in app.egress.shell.did("yayin_isaret")):
            break
    assert "image_url" in net.cloud[-1].content.decode() and app.egress.shell.did("yayin_isaret")[-1]["cevap"] == "Bu bir mikser."


async def test_teacher_shows_one_step_at_a_time(app, net):
    answer(app, "yes")
    feed(net, {"adim": "Channel rack'i aç.", "neden": "Davullar burada.", "nerede": {"x": 100, "y": 50, "w": 80, "h": 1400}, "tamam": None})
    t = (await say(app, "fl studio'da beat öğret"))["text"]
    shown = app.egress.shell.did("yayin_isaret")[-2 if "cevap" in app.egress.shell.did("yayin_isaret")[-1] else -1]["ders"]
    assert "Channel rack" in t and shown["nerede"] == {"x": .1, "y": .05, "w": .08, "h": 1.0} and shown["no"] == 1 and not app.screen.log      # öğretir, tıklamaz
    feed(net, {"adim": "Kick'i 1'e koy.", "neden": "İskelet.", "tamam": True, "nerede": None})
    t = (await say(app, "yaptım"))["text"]
    assert t.startswith("Güzel, olmuş.") and "Channel rack" in net.cloud[-1].content.decode()
    feed(net, {"adim": "Soldaki ilk kareye dokun.", "neden": "x"})
    await say(app, "anlamadım")
    assert "ANLAMADI" in net.cloud[-1].content.decode() and len(app.teacher.past) == 2
    await say(app, "yayını kapat")
    assert not app.teacher.on


async def test_picture_in_chat(app, net):
    app.gate.grant("groq", {"chat", "gorsel"}, "session")
    net.queue["groq"] = ["Faturada 120 TL yazıyor."]
    await app.commands["chat.send"]({"text": "", "images": [JPG]})
    await app.assistant.wait()
    assert "image_url" in net.cloud[-1].content.decode() and app.assistant.last_reply.startswith("Faturada")
    net.queue["groq"] = ["Evet."]
    await say(app, "emin misin")
    assert "image_url" not in net.cloud[-1].content.decode()     # görsel bir kez gider
    with pytest.raises(ValueError, match="okunamadı"):
        await app.commands["chat.send"]({"text": "x", "images": [base64.b64encode(b"GIF89a").decode()]})


async def test_text_becomes_a_wav_file(app, monkeypatch, tmp_path):
    async def tts(text, speed=1.0, voice=""):
        return {"rate": 8000, "pcm": base64.b64encode(b"\1\0" * 800).decode()}
    monkeypatch.setattr(app.tts, "say", tts)
    monkeypatch.setattr(app.tts, "problem", lambda: None)
    t = (await say(app, "ses dosyası yap: Bugün hava çok güzel, dışarı çıkıp uzun uzun yürüyelim. " + "Sonra da oturup birlikte bir şeyler içeriz, sohbet ederiz, gün batımını izleriz olur mu?"))["text"]
    f = next((tmp_path / "indir").glob("*.wav"))
    with wave.open(str(f)) as w:
        assert w.getframerate() == 8000 and w.getnframes() == 800 * 2 + int(8000 * sesdosya.GAP)
    assert "İndirilenler" in t and app.egress.shell.did("goster")[0]["yol"] == str(f)
    assert all(len(p) <= sesdosya.PART for p in sesdosya.parts("kelime " * 400)) and sesdosya.parts("... !!") == []
    n = len(app.egress.shell.log)
    await app.commands["voicefile.show"]({"yol": "C:/Windows/system32/cmd.exe"})
    assert len(app.egress.shell.log) == n


async def test_beat_tips_are_cleaned(app, net):
    app.gate.grant("groq", {"chat"}, "session")
    feed(net, {"genel": "İyi gidiyor.", "oneriler": [{"baslik": "Hat", "neden": "Canlanır.", "kanal": "hat", "adimlar": [[4, 1], [99, 3], [2, 7], "x"]}, {"kanal": "gitar", "neden": "yok", "adimlar": [[1, 1]]}]})
    r = await app.commands["beat.tips"]({"tarz": "Trap", "bpm": 140, "kalip": {"kick": [3] + [0] * 15}})
    assert r["oneriler"] == [{"baslik": "Hat", "neden": "Canlanır.", "kanal": "hat", "adimlar": [[3, 1]]}]
    with pytest.raises(ValueError, match="vuruş"):
        await app.commands["beat.tips"]({"kalip": {}})
    assert beat.clean(None) == {"genel": "", "oneriler": []}
