import asyncio

import pytest

from conftest import answer
from gamm.brain.debate import trim
from gamm.brain.games import clean


async def test_debate_prefetches_one_turn_and_finishes(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "session")
    net.reply["groq"] = "Destekleyen: Bu iyi bir fikir. " + "kelime " * 80
    sub = app.bus.open("debate.*")
    d = await app.commands["debate.start"]({"topic": "Kahve mi çay mı", "rounds": 2})
    await asyncio.sleep(.1)
    assert len(sub._q) == 2                                                     # 1 okunuyor + 1 hazır; fazlası üretilmez
    for n in range(1, 5):
        ev = await asyncio.wait_for(sub.get(), 1)
        assert ev.data["n"] == n and ev.data["side"] == (n - 1) % 2 and len(ev.data["text"].split()) <= 45 and not ev.data["text"].startswith("Dest")
        await app.commands["debate.heard"]({"id": d["id"], "n": n})
    assert (await asyncio.wait_for(sub.get(), 1)).type == "debate.done"


async def test_interjection_discards_prepared_turn(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "session")
    sub = app.bus.open("debate.turn")
    d = await app.commands["debate.start"]({"topic": "x", "rounds": 2})
    await sub.get(); await sub.get()
    await asyncio.sleep(.05)
    await app.commands["debate.say"]({"id": d["id"], "text": "peki ya maliyet?"})
    await asyncio.wait_for(sub.get(), 1)
    assert "peki ya maliyet?" in net.cloud[-1].content.decode() or "peki ya maliyet?" in net.cloud[-2].content.decode()
    await app.commands["debate.stop"]({})


async def test_debate_asks_once_for_all_turns_and_explains_failure(make, net):
    app = await make()
    asked = answer(app, "session")
    sub = app.bus.open("debate.turn", "debate.done")
    await app.commands["debate.start"]({"topic": "x", "rounds": 1})
    await sub.get(); await sub.get()
    assert len(asked) == 1 and "once" not in {o["id"] for o in asked[0]["options"]}
    await app.commands["debate.stop"]({})
    for p in ("groq", "gemini", "ollama"):
        net.fail[p] = "down"
    sub = app.bus.open("debate.done")
    await app.commands["debate.start"]({"topic": "x"})
    assert "Tartışma durdu" in (await asyncio.wait_for(sub.get(), 2)).data["error"]


def test_trim():
    assert trim("Kısa cümle.") == "Kısa cümle." and trim("Bir iki üç. Dört beş altı yedi", 5) == "Bir iki üç."


async def test_teacher_builtin_offline_and_model_rules_validated(make, net):
    app = await make()
    t = app.commands["games.teach"]
    assert await t({"name": "Satranç"}) == {"builtin": "satranc"} and not net.cloud
    app.gate.grant("groq", {"chat"}, "session")
    net.reply["groq"] = '{"tur":"dizme","ad":"Pente","rows":9,"cols":9,"k":5,"kurallar":["a"]}'
    g = await t({"name": "pente"})
    assert g["k"] == 5 and g["provider"] == "groq"
    for bad in ({"tur": "dizme", "rows": 999, "cols": 3, "k": 3}, {"tur": "alma", "piles": [0]}, {"tur": "yok"}, None, {"tur": "ders", "kurallar": []}):
        with pytest.raises(ValueError):
            clean(bad)
    q = clean({"tur": "ders", "kurallar": ["x"], "alistirma": [{"secenekler": ["a", "b"], "dogru": 5}, {"secenekler": ["a", "b"], "dogru": 1}]})
    assert len(q["alistirma"]) == 1
