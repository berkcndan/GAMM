"""Ders çalışma: resmî müfredat eksiksiz, sorular iki kez denetlenir, yanlışlar aralıklı döner, ekran izinsiz gitmez."""
import base64
import json
import time
from datetime import date, timedelta

import pytest

from conftest import answer, say
from gamm.brain.mufredat import PLAN, find, guess, topics

KEY = "fizik/2/2"                                                # Ohm Yasası
JPG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 50).decode()
Q = lambda s, d=0: {"soru": s, "secenekler": ["2 A", "3 A", "4 A", "5 A", "6 A"], "dogru": d, "cozum": "I = V/R"}


def test_official_curriculum_is_complete():
    n = {c["id"]: [len(u["konular"]) for u in c["uniteler"]] for c in PLAN["dersler"]}
    assert {k: len(v) for k, v in n.items()} == {"matematik": 7, "fizik": 4, "kimya": 3, "biyoloji": 2, "edebiyat": 4, "tarih": 3, "cografya": 7, "felsefe": 9, "din": 5, "ingilizce": 8}
    assert sum(map(sum, n.values())) == 224 and all(all(v) for v in n.values()) and "meb.gov.tr" in PLAN["kaynak"]
    assert all(find(k)[2] == t for k, _, _, t in topics()) and len({k for k, *_ in topics()}) == 224
    assert all(u["cikti"] for c in PLAN["dersler"] if c["id"] not in ("edebiyat", "ingilizce") for u in c["uniteler"])
    for say_, want in {"fotosentez": "Fotosentez", "ebob ekok": "En büyük ortak bölen, en küçük ortak kat", "ohm yasası": "Ohm Yasası", "parabol": "Karesel fonksiyon"}.items():
        assert find(guess(say_))[2] == want
    assert guess("kuantum mekaniği") is None


@pytest.fixture
async def app(make, net):
    a = await make()
    a.gate.grant("groq", {"chat"}, "session")
    return a


def feed(net, *rows):
    net.queue["groq"] = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows]


async def test_lesson_uses_official_frame_and_is_cached(app, net):
    feed(net, {"ozet": "V = I·R", "bolumler": [{"baslik": "Yasa", "metin": "**Gerilim** akımla doğru orantılıdır."}], "formuller": ["V = I·R"], "ornek": {"soru": "?", "adimlar": ["1"], "cevap": "2 A"}, "hatalar": [], "kontrol": "Neden?"})
    r = await app.commands["study.lesson"]({"key": KEY})
    body = net.cloud[-1].content.decode()
    assert r["bolumler"][0]["metin"] == "Gerilim akımla doğru orantılıdır." and "Ohm Yasası ile ilgili tümevarımsal" in body and json.loads(body)["model"] == "openai/gpt-oss-120b"
    n = len(net.cloud)
    assert (await app.commands["study.lesson"]({"key": KEY}))["ozet"] == r["ozet"] and len(net.cloud) == n
    assert app.study.topics[KEY]["oku"] == str(date.today())


async def test_quiz_drops_questions_whose_second_solution_disagrees(app, net):
    feed(net, {"sorular": [Q("Akım kaç amperdir? birinci", 0), Q("Akım kaç amperdir? ikinci", 1), {**Q("Bozuk sorudur bu", 9)}]}, {"cevaplar": [{"i": 0, "secenek": 0}, {"i": 1, "secenek": 4}]})
    q = await app.commands["study.quiz"]({"key": KEY, "n": 5})
    assert [x["soru"] for x in q] == ["Akım kaç amperdir? birinci"] and q[0]["denetli"]
    check = net.cloud[-1].content.decode()
    assert "ikinci" in check and "I = V/R" not in check and "dogru" not in check      # denetleyen model anahtarı görmez
    feed(net, {"sorular": [Q("Akım kaç amperdir? birinci", 0)]}, {"cevaplar": [{"i": 0, "secenek": 3}]})
    with pytest.raises(ValueError, match="denetimden"):
        await app.commands["study.quiz"]({"key": KEY})


async def test_wrong_answers_come_back_later(app):
    s, q = app.study, {**Q("Soru metni buradadır"), "konu": KEY}
    s.answered(q, False)
    assert not s.due() and s.review[0]["ne"] == str(date.today() + timedelta(1)) and s.topics[KEY] == {"d": 0, "y": 1}
    for want in (3, 7, 16, 35):
        s.answered(s.review[0], True)
        assert s.review[0]["ne"] == str(date.today() + timedelta(want))
    s.answered(s.review[0], True)
    assert not s.review                                          # beş kez bilindi
    s.answered(q, False)
    s.review[0]["ne"] = str(date.today())
    assert (await app.commands["study.review"]({}))[0]["soru"] == q["soru"] and s.view()["due"] == 1


async def test_timer_counts_minutes_and_stays_quiet(app, monkeypatch):
    s = app.study
    t = (await say(app, "40 dakika çalışalım"))["text"]
    assert "40 dakika" in t and s.focus and s.view()["timer"]["kalan"] > 2390
    s.missed.append("Ece")
    s.timer["bas"] -= 40 * 60
    s.timer["bitis"] = time.time() - 1
    s.step()
    assert s.timer["mod"] == "mola" and s.days[str(date.today())] == 40 and "Ece yazdı" in app.assistant.archive.messages(app.assistant.session)[-1]["text"]
    s.timer["bitis"] = time.time() - 1
    s.step()
    assert s.focus
    app.welcome.next = 0
    assert app.welcome.chat(1.0) is False                        # çalışırken sohbet açmaz
    assert "Bugün 40 dakika" in (await say(app, "ne kadar çalıştım"))["text"]
    assert "kapattım" in (await say(app, "ders modunu kapat"))["text"] and not s.timer["mod"]


async def test_voice_opens_the_right_topic(app):
    got = app.bus.open("ui.command")
    for text, arg in {"fotosentez çalışalım": {"key": "biyoloji/0/1"}, "matematik çalışalım": {"ders": "matematik"}, "ohm yasasından test yap": {"key": KEY, "test": True}, "ders modunu aç": None, "ss al": {"ss": True}}.items():
        await say(app, text)
        d = got._q.pop().data
        assert d["stage"] == "ders" and d["arg"] == arg, text


async def test_screenshot_needs_consent_and_is_solved_twice(app, net):
    app.approvals.timeout = .05
    n = len(net.cloud)
    net.caps = ["tools"]
    app.brain.ollama.caps.clear()
    await app.brain.probe(force=True)
    with pytest.raises(ValueError):
        await app.commands["study.solve"]({"image": JPG})
    assert len(net.cloud) == n                                   # onaysız ekran görüntüsü çıkmaz
    app.approvals.timeout = 2
    answer(app, "session")
    look = {"ders": "Fizik", "konu": "Ohm Yasası", "soru": "12 V, 4 ohm; akım?", "secenekler": ["2 A", "3 A"], "ipucu": "V = I·R", "adimlar": ["12/4"], "cevap": "3 A"}
    feed(net, look, {"cevap": "3a", "adimlar": ["x"]})
    r = await app.commands["study.solve"]({"image": JPG})
    assert r["durum"] == "tuttu" and r["key"] == KEY and "image_url" in net.cloud[n].content.decode() and "image_url" not in net.cloud[n + 1].content.decode()
    feed(net, look, {"cevap": "48 A", "adimlar": ["12*4"]}, {"ayni": False})
    r = await app.commands["study.solve"]({"image": JPG})
    assert r["durum"] == "tutmadi" and r["ikinci"]["cevap"] == "48 A"
    with pytest.raises(ValueError, match="Görüntü"):
        await app.commands["study.solve"]({"image": base64.b64encode(b"GIF89a").decode()})
    with pytest.raises(ValueError, match="yapıştır"):
        await app.commands["study.shot"]({})
