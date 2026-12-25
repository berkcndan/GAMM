"""Çıkartma, emoji ve tepkiler: okunur, +18 olan bilgisayarda elenir, izin olmadan resim çıkmaz."""
import base64
import json
import zlib

import pytest

pytest.importorskip("numpy")
import numpy as np

from conftest import answer
from gamm.bridges import cikartma as C
from gamm.bridges.suzgec import SIZE, Filter, words
from gamm.core.privacy import PrivacyBlocked
from gamm.memory.duygu import Msg, emojis, facts, features, laughs, mood_of
from test_hesap import linked, login                                                                               # noqa: F401


def face(col, up=True):
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    a = np.full((SIZE, SIZE, 3), 255, np.uint8)
    a[(x - 112) ** 2 + (y - 112) ** 2 < 90 ** 2] = col
    r = np.hypot(x - 112, y - (100 if up else 170))
    a[(abs(r - 45) < 5) & ((y > 115) if up else (y < 145))] = 30
    return a.tobytes()


def item(i, rgb=None, label="", pack="", emo=()):
    return {"id": i, "label": label, "pack": pack, "emojis": list(emo), "rgb": base64.b64encode(zlib.compress(rgb)).decode() if rgb else ""}


GUL, KALP, UZGUN = face((255, 210, 63)), face((255, 77, 109)), face((77, 141, 255), False)
ROWS = {"kareler": [{"no": 1, "anlam": "yerlere yatarak gülüyor", "duygu": "gülme"}, {"no": 2, "anlam": "üzülmüş, ağlıyor", "duygu": "üzgün"}]}


def test_filter_passes_plain_drawings():
    f = Filter()
    assert f.problem() is None and not any(f.unfit(x) for x in (GUL, KALP, UZGUN))
    s = f.scores(GUL)
    assert abs(sum(s.values()) - 1) < 1e-4 and s["uygun"] + s["cizim"] > .8
    with pytest.raises(ValueError):
        f.scores(b"123")


def test_adult_labels_are_caught_without_looking():
    for t in ("+18 paket", "🔞", "seks", "NSFW pack", "Porno", "çıplak"):
        assert words(t), t
    for t in ("sekiz", "18 yaşına girdi", "essex", "ünsüz", "kedi ağlıyor", "sexagenarian"[3:]):
        assert not words(t), t


def test_fingerprint_same_sticker_different_colour():
    a = C.fingerprint(GUL)
    noisy = np.clip(np.frombuffer(GUL, np.uint8).astype(int) + np.random.default_rng(1).integers(-2, 3, SIZE * SIZE * 3), 0, 255).astype(np.uint8).tobytes()
    assert C.near(a, C.fingerprint(noisy)) and not C.near(a, C.fingerprint(KALP)) and not C.near(a, C.fingerprint(UZGUN))


def test_page_data_of_wrong_size_is_refused():
    assert C.unpack(base64.b64encode(zlib.compress(b"\0" * 10_000_000)).decode()) == b"" and C.unpack("%%%") == b"" and C.unpack(base64.b64encode(b"x").decode()) == b""


async def test_images_need_consent_and_are_asked_once(make, net):
    app = await make()
    s, asked = app.stickers, answer(app, "deny", "always")
    items = [item("a", GUL), item("b", UZGUN), item("c", GUL)]
    r = await s.learn(items)
    assert not net.cloud and len(asked) == 1 and asked[0]["image"].startswith("iVBOR") and "bu bilgisayarda elendi" in asked[0]["detail"]
    assert r["a"] == {"skip": False, "text": "", "mood": ""}
    await s.learn(items)
    assert len(asked) == 1                                       # hayır dendi: bu oturumda bir daha sorulmaz
    s.off = False
    net.reply["groq"] = json.dumps(ROWS, ensure_ascii=False)
    r = await s.learn(items)
    body = json.loads(net.cloud[-1].content)
    assert r["a"]["text"] == r["c"]["text"] == "yerlere yatarak gülüyor" and r["b"]["mood"] == "uzgun"
    assert "data:image/png;base64,iVBOR" in str(body) and app.gate.granted("groq") == {"sticker"}      # sohbet izni istenmedi
    n = len(net.cloud)
    assert (await s.learn([item("z", GUL)]))["z"]["mood"] == "gulme" and len(net.cloud) == n                        # önbellekten
    assert "iVBOR" not in (app.cfg.data / "cikartma.json").read_text()


async def test_adult_sticker_never_leaves(make, net):
    app = await make()
    s = app.stickers
    app.gate.grant("groq", {"sticker"}, "session")
    s.filter.unfit = lambda rgb: rgb == KALP
    net.reply["groq"] = json.dumps(ROWS)
    r = await s.learn([item("x", KALP), item("y", None, label="+18 paket"), item("g", GUL)])
    assert r["x"]["skip"] and r["y"]["skip"] and not r["g"]["skip"]
    png = base64.b64decode(str(json.loads(net.cloud[-1].content)).split("base64,")[1].split("'")[0])
    w, h = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    assert (w, h) == (SIZE + 8, SIZE + 8)                         # tabloda yalnızca uygun olan var
    net.reply["groq"] = json.dumps({"kareler": [{"no": 1, "atla": True}]})
    assert (await s.learn([item("u", UZGUN)]))["u"]["skip"]       # model de uygunsuz derse atlanır


async def test_turned_off_in_settings_never_asks(make, net):
    app = await make()
    app.prefs.update({"stickers": "hayir"})
    asked = answer(app)
    r = await app.stickers.learn([item("a", GUL, emo=["😂"])])
    assert not asked and not net.cloud and r["a"] == {"skip": False, "text": "😂", "mood": "gulme"}


async def test_real_page_stickers_reactions_media(linked, net):
    app = linked
    a, look = await login(app), {}
    name, msgs = await a.read("whatsapp", "Çıkartmacı Can", screens=30, limit=200, look=look)
    kinds = [m["kind"] for m in msgs]
    assert name == "Çıkartmacı Can" and kinds.count("cikartma") == 9 and kinds.count("foto") == 1 and kinds.count("ses") == 1 and len(look) == 9
    assert sum(m["react"] == ["❤️"] for m in msgs) == 8 and all(not m["react"] for m in msgs if not m["mine"])
    st = [m for m in msgs if m["kind"] == "cikartma"]
    assert [m["mine"] for m in st].count(True) == 1 and all(m["ts"] for m in msgs)
    labels = sorted(s["label"] for s in look.values() if s["label"])
    assert labels == ["+18 paket", "kedi ağlıyor"] and all(len(C.unpack(s["rgb"])) == SIZE * SIZE * 3 for s in look.values())
    app.gate.grant("groq", {"sticker", "contact", "chat"}, "session")
    seen = []
    app.brain.ask = fake(app, seen)
    r = await a.inspect("whatsapp", "Çıkartmacı Can")
    text = seen[0]
    assert "[çıkartma: sırıtan sarı yüz]" in text and "(tepki: ❤️)" in text and "kedi ağlıyor" not in text and "+18" not in text and "[ses kaydı]" in text
    b = app.people.cards[r["key"]]["bond"]
    assert b["read"]["çıkartma"] == 8 and b["read"]["tepki"] == 8 and any("tepki" in s for s in r["stats"])


def fake(app, seen):
    async def ask(prompt, *, needs=(), images=(), **k):
        if images:
            return json.dumps({"kareler": [{"no": i, "anlam": "sırıtan sarı yüz", "duygu": "gülme"} for i in range(1, 4)]})
        seen.append(prompt)
        if "denetçi" in prompt:
            return json.dumps({"at": [], "kesin": [1], "ozet": "Seninle takılan biri", "yaklasim": "Maça çağır"})
        nums = [int(l.split(".")[0]) for l in prompt.split("\n") if "Çıkartmacı:" in l and l[0].isdigit()]
        return json.dumps({"ozellikler": [{"baslik": "Neşeli", "metin": "hep maça çağırıyor", "mesajlar": nums[:4]}]})
    return ask


def test_emoji_and_laugh_counting():
    m = [Msg("Ece", "sjsjsj çok komik 😂😂"), Msg("Ben", "ahahah"), Msg("Ben", "geldim", None, "", ("❤️",)), Msg("Ece", "[çıkartma: sarılan ayı]", None, "cikartma", (), "sevgi"), Msg("Ece", "canım nasılsın ❤️")]
    f = features("Ece", m)
    assert f["his"]["emoji"]["😂"] == 2 and f["shared"] == 1 and f["his"]["react"]["❤️"] == 1 and f["warm_his"] == 4 and f["his"]["care"] == 1
    assert any("❤️" in x for x in facts(f))
    assert emojis("👨‍👩‍👧 🇹🇷 👍🏽 12:30") == ["👨‍👩‍👧", "🇹🇷", "👍🏽"] and mood_of("👍🏽") == "onay"
    for t in ("ahahah", "sjsjsj", "kfjskfjs", "asdfghj", "xD", "random"):
        assert laughs(t), t
    for t in ("eksik asker", "daha hazır değil", "sabah kahve", "muhakkak", "kaskal", "taksit"):
        assert not laughs(t), t


async def test_blocked_without_sticker_class(make):
    app = await make()
    app.gate.grant("groq", {"chat", "contact"}, "session")
    with pytest.raises(PrivacyBlocked):
        app.gate.check("groq", {"sticker"}, "https://api.groq.com/x", b"")
