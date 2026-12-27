"""Öğretmen ve notlar: temele iner ama döngüye girmez, video uydurmaz, not ancak kabul edilince değişir, PDF kaçırılmış metinle üretilir."""
import json

import pytest

from conftest import say
from gamm.brain.mufredat import PLAN
from gamm.brain.ogretmen import video

KEY = "fizik/2/2"                                                # Ohm Yasası


@pytest.fixture
async def app(make, net):
    a = await make()
    a.gate.grant("groq", {"chat"}, "session")
    return a


def feed(net, *rows):
    net.queue["groq"] = [json.dumps(r, ensure_ascii=False) for r in rows]


def test_every_topic_has_an_exam():
    ex = set(PLAN["sinavlar"])
    assert len(ex) == 4
    for c in PLAN["dersler"]:
        assert all(len(u["sinav"]) == len(u["konular"]) and all(s and set(s) <= ex for s in u["sinav"]) for u in c["uniteler"]), c["ad"]
        assert {s for u in c["uniteler"] for x in u["sinav"] for s in x} == ex and len(c["dayanak"]) == 2, c["ad"]


async def test_ladder_goes_down_without_loops(app, net):
    feed(net, {"metin": "Akım, su gibidir ve borudan akar.", "ornek": {"soru": "?", "adimlar": ["1"], "cevap": "3"}, "temel": [{"ad": "ohm yasası"}, {"ad": "Bölme", "neden": "işlem"}, "Bölme", {"ad": ""}], "kontrol": {"soru": "a", "cevap": "b"}})
    r = await app.commands["study.step"]({"key": KEY, "zincir": ["Elektrik", "Ohm Yasası"]})
    assert [t["ad"] for t in r["temel"]] == ["Bölme"] and "Elektrik > Ohm Yasası" in net.cloud[-1].content.decode()
    feed(net, {"metin": "Bambaşka bir örnekle anlatayım.", "temel": [{"ad": "Sayma"}]})
    r = await app.commands["study.step"]({"ders": "Matematik", "zincir": [f"k{i}" for i in range(8)], "onceki": "ESKİ ANLATIM"})
    assert r["temel"] == [] and "ESKİ ANLATIM" in net.cloud[-1].content.decode()


async def test_mistake_is_located(app, net):
    feed(net, {"nerede": "Bölme yerine çarptın.", "neden": "x", "dogrusu": "12/4", "eksik": []})
    r = await app.commands["study.wrong"]({"q": {"soru": "12 V, 4 ohm?", "konu": KEY, "cozum": "I=V/R"}, "cevap": "48 A", "dogru": "3 A", "nasil": "çarptım"})
    body = net.cloud[-1].content.decode()
    assert r["nerede"].startswith("Bölme") and r["eksik"][0]["ad"] == "Ohm Yasası" and "48 A" in body and "çarptım" in body


def test_only_real_youtube_videos_count():
    assert video("https://www.youtube.com/watch?v=KwLRwzuHShE&t=3") == video("https://youtu.be/KwLRwzuHShE") == "KwLRwzuHShE"
    for bad in ("https://youtube.com.kotu.net/watch?v=KwLRwzuHShE", "https://www.youtube.com/@kanal", "https://www.youtube.com/watch?v=kisa", "javascript:alert(1)", "https://ornek.com/watch?v=KwLRwzuHShE"):
        assert video(bad) is None


async def test_videos_come_from_search_or_say_why(app, net, monkeypatch):
    import gamm.brain.ogretmen as o

    async def found(app, q):
        return "", [("https://www.youtube.com/watch?v=KwLRwzuHShE", "Ohm"), ("https://youtu.be/KwLRwzuHShE", ""), ("https://sahte.com/x", "")]
    monkeypatch.setattr(o, "search", found)
    assert [v["id"] for v in (await app.commands["study.videos"]({"key": KEY}))["videolar"]] == ["KwLRwzuHShE"]

    async def none(app, q):
        raise ValueError("kota doldu")
    monkeypatch.setattr(o, "search", none)
    r = await app.commands["study.videos"]({"key": "fizik/0/0"})
    assert r["videolar"] == [] and "kota" in r["neden"] and r["ara"].startswith("https://www.youtube.com/results?search_query=")
    assert (await app.commands["study.videos"]({"key": KEY}))["videolar"]      # bulunan saklanır
    with pytest.raises(ValueError, match="YouTube"):
        await app.commands["study.open"]({"url": "https://kotu.com"})


async def test_mock_exam_uses_moved_topics_and_grades(app, net):
    c = app.commands
    await c["study.move"]({"key": "fizik/0/0", "exams": ["2-1", "9-9"]})
    assert app.study.view()["moved"] == {"fizik/0/0": ["2-1"]}
    feed(net, {"sorular": [{"konu": "ohm yasası", "soru": "12 V ve 4 ohm için akımı bulunuz.", "cevap": "3 A", "olcut": ["bağıntı"]}]})
    q = await c["study.mock"]({"ders": "fizik", "sinav": "2-1"})
    body = net.cloud[-1].content.decode()
    assert q[0]["konu"] == KEY and "Sabit hızlı hareket" in body and "çoktan seçmeli" in body
    feed(net, {"puan": 14, "nerede": "", "eksik": []})
    assert (await c["study.grade"]({"q": q[0], "cevap": "3 A"}))["puan"] == 10
    n = len(net.cloud)
    r = await c["study.grade"]({"q": q[0], "cevap": "  "})
    assert r["puan"] == 0 and len(net.cloud) == n and app.study.topics[KEY] | {"prova": 0} == {"d": 1, "y": 1, "prova": 0}
    await c["study.move"]({"key": "fizik/0/0", "exams": []})
    assert not app.study.moved


async def test_note_changes_only_when_accepted(app, net):
    c, text = app.commands, "Akım gerilimle artar. Direnç artınca akım da artar. Yeter."
    n = await c["notes.save"]({"baslik": "Ohm", "metin": text, "key": KEY})
    feed(net, {"duzeltmeler": [{"alinti": "Direnç artınca akım da artar.", "sorun": "ters", "dogrusu": "Direnç artınca akım azalır."}, {"alinti": "notta olmayan", "dogrusu": "uydurma metin"}], "eksik": ["birim"]})
    r = await c["notes.check"]({"id": n["id"]})
    assert len(r["duzeltmeler"]) == 1 and (await c["notes.list"]({}))[0]["metin"] == text
    f = r["duzeltmeler"][0]
    assert "akım azalır" in (await c["notes.fix"]({"id": n["id"], **f}))["metin"]
    with pytest.raises(ValueError, match="değişmiş"):
        await c["notes.fix"]({"id": n["id"], **f})
    with pytest.raises(ValueError):
        await c["notes.save"]({"metin": "x", "key": "yok/0/0"})


async def test_pdf_is_escaped_and_made_by_the_shell(app):
    c = app.commands
    with pytest.raises(ValueError, match="yok"):
        await c["notes.pdf"]({})
    await c["notes.save"]({"baslik": "<b>x", "metin": "<script>alert(1)</script> ğüşİ", "key": KEY})
    h = (await c["notes.pdf"]({}))["html"]
    assert "<script" not in h and "&lt;script&gt;" in h and "ğüşİ" in h and "<h2>Fizik" in h

    class Shell:
        async def call(self, op, timeout=0, **a):
            self.got = (op, a)
            return "C:/İndirilenler/not.pdf"
    app.egress.shell = Shell()
    assert (await c["notes.pdf"]({"ders": "fizik"}))["yol"].endswith("not.pdf") and app.egress.shell.got[0] == "pdf" and "/" not in app.egress.shell.got[1]["name"]
    assert "PDF yaptım" in (await say(app, "notlarımı pdf yap"))["text"]


async def test_voice_opens_notes_and_foundation(app):
    got = app.bus.open("ui.command")
    for text, arg in {"notlarımı aç": {"notlar": True}, "üslü sayıları temelden anlat": {"temel": "üslü sayıları"}}.items():
        await say(app, text)
        d = got._q.pop().data
        assert d["stage"] == "ders" and arg.keys() == d["arg"].keys(), text
