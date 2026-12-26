"""Aynı kişinin WhatsApp ve Instagram hesapları: birleştir, birlikte değerlendir, ayır."""
import time

import pytest

from conftest import say

B = {"level": "Yakın", "match": 60, "sure": "iyi", "summary": "", "mesafe": [], "baski": [], "ortak": [], "surtusme": [], "why": ["çok yazmış"], "fit": [], "trend": [], "read": {"mesaj": 50}, "ts": 1}


def card(app, src, name, close, n, memo):
    k = app.people.ensure(src, name.lower(), name)
    app.people.cards[k] |= {"character": {"traits": [{"title": f"{src} huyu", "text": "", "n": 3}], "from": n, "ts": time.time(), "stats": []}, "bond": {**B, "close": close, "sevgi": [{"text": f"{src} sevgi", "n": 2}], "memories": [{"text": memo, "ts": None}]}}
    return k


@pytest.fixture
async def two(make):
    app = await make()
    app.w, app.i, app.o = card(app, "whatsapp", "Ece Kaya", 80, 300, "deniz tatili"), card(app, "instagram", "ecekaya_", 40, 100, "konser"), card(app, "instagram", "mert.a", 50, 90, "maç")
    return app


async def view(app):
    return (await app.commands["memory_room.view"]({}))


async def test_merged_accounts_are_one_person_and_can_be_split(two):
    v = await view(two)
    assert len(v["branches"]) == 3 and {x["name"] for x in v["alike"]} == {"Ece Kaya", "ecekaya_"}      # önerir, kendiliğinden birleştirmez
    r = await two.commands["memory_room.merge"]({"a": two.i, "b": two.w})
    assert r["key"] == two.w and not r["reading"]                 # ana kart: daha çok mesaj okunan
    v = await view(two)
    b = next(x for x in v["branches"] if x["key"] == two.w)
    assert len(v["branches"]) == 2 and b["close"] == 70 and b["level"] == "Yakın" and b["waiting"] and v["alike"] is None
    assert {m["text"] for m in b["memories"]} == {"deniz tatili", "konser"} and len(b["sevgi"]) == 2 and [a["name"] for a in b["accounts"]] == ["Ece Kaya", "ecekaya_"]
    assert [c["name"] for c in two.people.match("ecekaya_ ne yapıyor")] == ["Ece Kaya"] and len([p for p in two.people.view() if p["also"]]) == 1
    assert "70/100" in (await say(two, "ecekaya_ bana ne kadar yakın"))["text"]
    await two.commands["memory_room.split"]({"key": two.i})
    assert len((await view(two))["branches"]) == 3 and two.people.cards[two.w]["bond"]["close"] == 80


async def test_joint_reading_uses_both_chats_and_split_restores(two, monkeypatch):
    from gamm.bridges import hesap_komut
    a, got = two.accounts, {}
    a.on.update(whatsapp=True, instagram=True)
    a.state.update(whatsapp="hazir", instagram="hazir")
    row = lambda who, t, ts: {"id": t, "who": who, "text": t, "ts": ts, "mine": not who, "kind": "", "react": []}

    async def read(k, chat, **_):
        return chat, [row(chat, f"{k} mesajı", 100.0 if k == "whatsapp" else None), row("", "benim", 101.0 if k == "whatsapp" else None)]

    async def study(app, src, msgs, who, patience):
        got.update(who=who, msgs=msgs)
        app.people.cards[two.w]["bond"] = {**B, "close": 66, "sevgi": [], "memories": []}
        return {"name": who, "key": two.w}
    monkeypatch.setattr(a, "read", read)
    monkeypatch.setattr(hesap_komut, "study", study)
    assert (await two.commands["memory_room.merge"]({"a": two.w, "b": two.i}))["reading"]
    await two.pool.task
    assert got["who"] == "Ece Kaya" and [m.text for m in got["msgs"] if m.who != "Ben"] == ["instagram mesajı", "whatsapp mesajı"] and {m.who for m in got["msgs"]} == {"Ece Kaya", "Ben"}
    b = next(x for x in (await view(two))["branches"] if x["key"] == two.w)
    assert b["close"] == 66 and not b["waiting"]
    await two.commands["memory_room.split"]({"key": two.w})       # ana hesap ayrılınca da eski değerlendirmeler döner
    assert {k: two.people.cards[k]["bond"]["close"] for k in (two.w, two.i)} == {two.w: 80, two.i: 40}


async def test_bad_merges_and_deleting(two):
    with pytest.raises(ValueError):
        await two.commands["memory_room.merge"]({"a": two.w, "b": two.w})
    await two.commands["memory_room.differ"]({"a": two.w, "b": two.i})
    assert (await view(two))["alike"] is None
    two.people.merge(two.w, two.i)
    two.people.merge(two.o, two.i)
    assert len(two.people.group(two.o)) == 3
    two.people.drop(source="whatsapp")                           # ana kart gitti: kalan iki hesap birleşik kalır
    assert set(two.people.cards) == {two.i, two.o} and len(two.people.group(two.i)) == 2
    two.people.drop(two.o)
    assert not two.people.cards


def test_name_hints():
    from gamm.memory.people import People

    class A:
        class cfg:
            from pathlib import Path
            data = Path("/yok")
    p = People(A)
    for w, i, same in (("Ece Kaya", "ecekaya_", True), ("Mehmet Can Yılmaz", "yilmazmehmetcan", True), ("Ali Demir", "alp.demirci", False), ("Annem", "ayse.k", False), ("Selin", "selin", True)):
        p.cards = {"whatsapp:a": {"name": w, "source": "whatsapp", "bond": 1}, "instagram:b": {"name": i, "source": "instagram", "bond": 1}}
        assert bool(p.alike()) is same, (w, i)
