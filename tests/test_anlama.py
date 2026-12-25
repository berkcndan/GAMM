"""Anlama motoru: karakteri bilinen sohbetlerde puanlar, kanıt ve denetim kuralları. Gerçek modelle ölçüm: tests/anlama_olc.py"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "ornek"))
from conftest import say
from gamm.memory import bag, karakter as K
from gamm.memory.duygu import Msg
from sohbetler import CHATS, NOW

EMPTY = {k: [] for k in bag.LISTS}


def points(who, **extra):
    return bag.score(who, CHATS[who]["msgs"], {**EMPTY, **extra}, NOW)


def test_closeness_order_matches_known_characters():
    s = {w: points(w)["close"] for w in CHATS}
    assert min(s["Zeynep Abla"], s["Deniz"], s["Mert Aydın"]) > 65 > 45 > max(s["Kemal Bey"], s["Selin Koç"], s["Can Yıldız"])


def test_flattery_with_a_request_is_not_closeness():
    why = " ".join(points("Selin Koç")["why"])
    assert "çoğu bir şey isterken" in why and "hiç cevap vermemiş" in why
    assert "tek kelimelik" in " ".join(points("Can Yıldız")["why"])


def test_recent_period_weighs_more():
    m = CHATS["Can Yıldız"]["msgs"]
    warm = [x for x in m if x.ts < NOW - 90 * 86400]
    assert bag.score("Can Yıldız", warm, EMPTY, warm[-1].ts)["close"] > points("Can Yıldız")["close"] + 15


def test_pressure_lowers_match():
    x = [{"text": "a", "n": 2}] * 2
    assert points("Selin Koç", baski=x)["match"] < points("Selin Koç")["match"]


def msgs():
    return [Msg("Ece" if i % 2 else "Ben", f"mesaj {i}", NOW - (60 - i) * 3600) for i in range(60)]


def test_claims_need_her_own_messages():
    m, idx = msgs(), list(range(60))
    ok = {"baslik": "Titiz", "metin": "Tarihleri hep netleştiriyor", "mesajlar": [2, 4, "6"]}
    j = {"ozellikler": [ok, {**ok, "mesajlar": [1, 3]}, {**ok, "mesajlar": [2]}, {**ok, "metin": "Depresif biri"}, {**ok, "mesajlar": list(range(1, 60))}, "bozuk"],
         "baski": [{"tur": "ısrar", "metin": "Aynı şeyi art arda sormuş", "mesajlar": [2, 4]}, {"tur": "ısrar", "metin": "Tam bir manipülatör", "mesajlar": [2, 4]}, {"tur": "Kısaca", "metin": "Sık hatırlatıyor", "mesajlar": [2, 4]}], "sevgi": [{"metin": "Hastayken her gün nasıl olduğunu sormuş", "mesajlar": [2, 4]}],
         "anilar": [{"metin": "Vapur gezisi", "mesajlar": [999]}, {"metin": "Sahilde çay", "mesajlar": [3]}]}
    r = K.check(j, "Ece", m, idx)
    assert [(x["kind"], x["text"]) for x in r] == [("ozellikler", "Tarihleri hep netleştiriyor"), ("baski", "Aynı şeyi art arda sormuş"), ("anilar", "Sahilde çay")] and r[0]["at"] == [1, 3, 5]


def test_harsh_claims_need_the_second_look():
    it = lambda k: {"kind": k, "title": "", "text": k, "tur": "", "at": [1, 3]}
    items = [it("ozellikler"), it("baski"), it("sevgi"), it("mesafe")]
    keep = lambda j: [x["kind"] for x in K.verdict(j, [dict(x) for x in items])]
    assert keep(None) == ["ozellikler", "sevgi"] and keep({"at": [], "kesin": []}) == ["ozellikler", "sevgi"]
    assert keep({"at": [{"no": 3, "neden": "şaka"}], "kesin": [2]}) == ["ozellikler", "baski"]
    two = [it("sevgi"), {**it("sevgi"), "at": [5, 7]}]
    r = K.verdict({"at": [], "kesin": [2], "ayni": [[1, 2]]}, two)
    assert len(r) == 1 and r[0]["at"] == [1, 3, 5, 7]


def test_long_chats_read_recent_plus_most_telling():
    m = [Msg("Ece" if i % 2 else "Ben", "ok tamam olur", NOW - 200 * 86400 + i * 3600) for i in range(600)]
    m[100:110] = [Msg("Ece", "canım çok merak ettim iyi misin, yanındayım ❤️", x.ts) for x in m[100:110]]
    w = K.windows(m)
    assert len(w) == 2 and w[1][-1] == 599 and 105 in w[0] and all(len(x) <= K.LINES for x in w) and not set(w[0]) & set(w[1])


def test_script_shows_stickers_reactions_and_gaps():
    m = [Msg("Ben", "geldim", NOW - 9 * 86400, "", ("❤️",)), Msg("Ece", "[çıkartma: sarılan ayı]", NOW, "cikartma", (), "sevgi")]
    assert K.script(m, [0, 1], "Ece") == "#1 Ben: geldim (tepki: ❤️)\n— 9 gün sonra —\n#2 Ece: [çıkartma: sarılan ayı]"


async def test_room_answers_without_verdicts(make, net):
    app = await make()
    who = "Selin Koç"
    kept = [{"kind": "baski", "title": "", "text": "Hayır deyince arkadaşlığını sorguluyor", "tur": "suçlu hissettirme", "at": [1, 2, 3]}]
    key = app.people.ensure("whatsapp", "selin koc", who)
    app.people.cards[key].update(character={"traits": [{"title": "İhtiyaç odaklı", "text": "x", "n": 3}], "stats": [], "tip": "", "from": 50, "ts": NOW}, bond=bag.build(who, CHATS[who]["msgs"], kept, [], "İhtiyacı olunca yazıyor", None))
    app.gate.set_lock(True)
    t = (await say(app, "Selin beni manipüle ediyor mu?"))["text"]
    assert "Suçlu hissettirme: Hayır deyince" in t and "3 mesajda" in t and "manipülatör" not in t
    t = (await say(app, "Selin beni seviyor mu"))["text"]
    assert "kimse bilemez" in t
    assert "Neye göre" in (await say(app, "Selin bana ne kadar yakın"))["text"] and "/100" in (await say(app, "Selin ile uyumlu muyuz"))["text"]
    ui = app.bus.open("ui.command")
    await say(app, "anı odasını aç")
    assert ui._q[-1].data["stage"] == "anilar"
    await say(app, "Selin'in dalına ekle: vapurda simit")
    assert app.people.cards[key]["memories"] == ["vapurda simit"] and not net.cloud


def test_plain_patterns_are_counted_without_a_model():
    from gamm.memory.isaret import spot
    got = {w: {(x["kind"], x["tur"]) for x in spot(w, c["msgs"])} for w, c in CHATS.items()}
    assert ("baski", "suçlu hissettirme") in got["Selin Koç"] and ("mesafe", "") in got["Can Yıldız"] and ("sevgi", "") in got["Zeynep Abla"]
    for w in ("Mert Aydın", "Deniz", "Kemal Bey", "Zeynep Abla"):
        assert not {k for k, _ in got[w]} & {"baski", "mesafe"}, w


def test_english_summary_is_dropped():
    assert not K.fine("Can is friendly and shows interest") and K.fine("Eskiden yakındı, son aylarda uzaklaşmış")
