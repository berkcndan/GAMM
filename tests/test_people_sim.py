import time

import pytest

from conftest import answer, say
from gamm.brain import simulate as S


def fill(app, n=30):
    base = time.mktime((2026, 3, 2, 21, 0, 0, 0, 0, -1))
    for i in range(n):
        app.people.add("discord", "9", "Ece", "proje sunumu hazır, GİZLİCÜMLE", base + i * 86400, save=False)
    app.people.save()


async def test_people_store_counts_never_messages(make, tmp_path):
    app = await make()
    fill(app)
    raw = "".join(p.read_text() for p in (tmp_path / "data").glob("people*"))
    assert "sunumu hazır" not in raw and "Ece" in raw
    f = {x["text"]: x["tag"] for x in app.people.view()[0]["facts"]}
    assert any("30 mesaj" in t and g == "veri" for t, g in f.items()) and any("akşam" in t and g == "cikarim" for t, g in f.items())


async def test_few_messages_do_not_become_habits(make):
    app = await make()
    fill(app, 5)
    assert not [x for x in app.people.view()[0]["facts"] if x["tag"] == "cikarim"]


async def test_location_is_only_what_user_wrote_and_delete_is_real(make, tmp_path):
    app = await make()
    app.people.add("discord", "9", "Ece", "İzmir çok güzel", 1.8e9)
    assert app.world.view()["people"] == []
    app.people.edit("discord:9", "iş arkadaşı", "Bursa")
    assert app.world.view()["people"][0]["lat"] == pytest.approx(40.2, abs=.2)
    answer(app, "yes")
    await app.commands["people.delete"]({"key": "discord:9", "name": "Ece"})
    assert not any("Ece" in p.read_text() for p in (tmp_path / "data").glob("people*"))


async def test_person_card_by_voice(make):
    app = await make()
    fill(app)
    assert "30 mesaj" in (await say(app, "Ece'nin kartını göster"))["text"]


# ---- simülasyon ----
def test_seed_repeats_and_math_is_right():
    m = {"title": "t", "vars": [S._v("a", "A", 0, 5, 10), S._v("b", "B", 2, 2, 2)], "steps": [{"id": "c", "label": "C", "expr": "a * b + 1"}], "goal": {"op": ">=", "value": 11}}
    r = S.run(m, 3)
    assert r == S.run(m, 3) and r != S.run(m, 4)
    assert r["result"]["p50"] == pytest.approx(11, abs=.4) and r["chance"] == pytest.approx(.5, abs=.03)
    assert r["result"]["p10"] == pytest.approx(1 + 2 * 10 * (.05 ** .5), abs=.4)            # üçgen dağılımın kapalı formülü
    assert [d["id"] for d in r["drivers"]] == ["a"] and r["guesses"] == ["A", "B"]


def test_driver_order_and_failure():
    m = {"vars": [S._v("x", "X", 0, 1, 2), S._v("y", "Y", 0, 50, 100)], "steps": [{"id": "z", "expr": "x - y"}]}
    d = S.run(m)["drivers"]
    assert d[0]["id"] == "y" and d[0]["effect"] < -.9
    with pytest.raises(ValueError, match="hesaplanamadı"):
        S.run({"vars": [S._v("x", "X", 0, 0, 0)], "steps": [{"id": "z", "expr": "1 / x"}]})


@pytest.mark.parametrize("bad", ["__import__('os').system('id')", "a.__class__", "a[0]", "(lambda: 1)()", "[1 for _ in a]", "9**9**9", "a ** a", "'x' * 9", "open('x')", "a if a else yok", "10**100"])
def test_formula_sandbox(bad):
    with pytest.raises(ValueError):
        S.clean({"vars": [S._v("a", "A", 1, 2, 3)], "steps": [{"id": "z", "expr": bad}]})


async def test_model_numbers_are_labelled_by_us(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "session")
    net.reply["groq"] = '{"title":"Kamp","vars":[{"id":"kayit","label":"Kayıt","low":12,"mode":12,"high":12,"tag":"veri"},{"id":"ek","label":"Ek","low":1,"mode":2,"high":4,"tag":"veri"}],"steps":[{"id":"son","label":"Toplam","expr":"kayit + ek*5"}]}'
    m = await app.commands["sim.draft"]({"text": "12 kişi kayıtlı, haftada birkaç kişi eklenirse 5 haftada?"})
    assert [v["tag"] for v in m["vars"]] == ["kullanici", "varsayim"]
    net.reply["groq"] = '{"vars":[{"id":"a","low":1,"mode":1,"high":1}],"steps":[{"id":"b","expr":"__import__"}]}'
    with pytest.raises(ValueError, match="taslağı kullanılamadı"):
        await app.commands["sim.draft"]({"text": "x"})


def test_all_templates_run():
    for t in S.TEMPLATES.values():
        assert S.run(t)["result"]["p50"] > 0


async def test_reply_time_model_uses_real_data(make):
    app = await make()
    fill(app)
    for h in (1, 2, 3, 4, 5, 6):
        app.people.reply("discord:9", h * 3600)
    m = await app.commands["sim.load"]({"person": "discord:9"})
    assert m["vars"][0]["tag"] == "veri" and m["vars"][0]["mode"] == 3 and m["vars"][1]["tag"] == "varsayim"
