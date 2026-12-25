import asyncio

import pytest

from conftest import say
from gamm.bridges import el
from gamm.eye import sekil


class Fake:
    def __init__(self, title=""):
        self.log, self.name = [], title

    def move(self, x, y):
        self.log.append(("move", round(x, 2), round(y, 2)))

    def button(self, f):
        self.log.append(f)

    def wheel(self, n):
        self.log.append(("wheel", n))

    def key(self, k):
        self.log.append(k)

    def title(self):
        return self.name


@pytest.mark.parametrize("title,way,key", [("Instagram - Opera", "sag", "asagi"), ("(2) Instagram", "sol", "yukari"), ("Komik videolar - YouTube Shorts", "yukari", "asagi"), ("ders-notu.pdf - Adobe Acrobat", "sag", "sag"), ("Sunum1 - PowerPoint", "sol", "sol"),
                                           ("Haberler - Google Chrome", "sag", "sayfa_asagi"), ("Haberler - Google Chrome", "asagi", "sayfa_yukari"), ("kitap.pdf", "yukari", "sayfa_asagi")])
def test_swipe_means_what_the_front_window_needs(title, way, key):
    assert el.meaning(title, way) == key


async def test_mouse_only_when_switched_on(make):
    app = await make()
    app.hand.mouse = m = Fake("Instagram")
    do, desk = app.commands["hand.do"], app.commands["hand.desk"]
    with pytest.raises(ValueError):
        await do({"what": "tap", "x": .5, "y": .5})
    assert not m.log and (await desk({"on": True}))["on"]
    await do({"what": "tap", "x": 9, "y": .5})
    await do({"what": "swipe", "dir": "sag"})
    assert m.log == [("move", 1.0, .5), 0x0002, 0x0004, "asagi"]
    for bad in ({"what": "type", "text": "x"}, {"what": "swipe", "dir": "enter"}):
        with pytest.raises(ValueError):
            await do(bad)
    await desk({"on": False})
    with pytest.raises(ValueError):
        await do({"what": "move", "x": 0, "y": 0})


async def test_button_never_stays_pressed(make, monkeypatch):
    monkeypatch.setattr(el, "STUCK", .05)
    app = await make()
    app.hand.mouse = m = Fake()
    await app.commands["hand.desk"]({"on": True})
    await app.commands["hand.do"]({"what": "down", "x": .1, "y": .1})
    await asyncio.sleep(.12)
    assert m.log[-1] == 0x0004 and not app.hand.pressed
    await app.commands["hand.do"]({"what": "down", "x": .1, "y": .1})
    await app.commands["hand.desk"]({"on": False})
    assert m.log[-1] == 0x0004 and not app.hand.pressed


async def test_spoken_switches(make):
    app = await make()
    for t, want in (("elle fareyi aç", {"ac": True, "fare": True}), ("el takibini aç", {"ac": True}), ("elle kontrolü kapat", {"ac": False}), ("kamerayla mouse kontrolünü aç", {"ac": True, "fare": True})):
        assert app.tools.match(t)[1] == want, t
    assert "elle_kontrol" not in [t.name for t in app.tools.pick("elle fareyi aç")]      # model fareyi asla açamaz


def test_shape_list_is_cleaned():
    got = sekil.clean([{"t": "küp", "p": [0, 1, 0], "s": [1, 1, 999], "c": "kırmızı"}, {"t": "script"}, {"t": "kure", "p": [float("nan"), 0, 0]}, {"t": "cizgi", "pts": [[0, 0, 0]]}, {"t": "cizgi", "pts": [[0, 0, 0], [1, 1, 1]], "p": [0, 0, 0]}, 5])
    assert [x["t"] for x in got] == ["kup", "cizgi"] and got[0]["s"][2] == 20 and got[0]["c"] == "#e2574c"
    assert sekil.simple("büyük mavi küre")["s"] == [2, 2, 2] and sekil.simple("kırmızı araba") is None


async def test_shape_draft_and_save(make, monkeypatch):
    app = await make()

    async def ask(prompt, **k):
        return 'Tamam: {"parcalar":[{"t":"kup","p":[0,1,0],"r":[0,0,0],"s":[2,1,1],"c":"#ff0000"},{"t":"silindir","p":[1,0.3,1],"s":[0.6,0.2,0.6],"c":"siyah"}]}'
    monkeypatch.setattr(app.brain, "ask", ask)
    assert (await app.commands["shape.draft"]({"text": "mavi küp"}))["add"]
    r = await app.commands["shape.draft"]({"text": "araba"})
    assert len(r["items"]) == 2 and not r["add"]
    await app.commands["shape.save"](r)
    assert (await app.commands["shape.view"]({}))["items"] == r["items"]
    assert app.tools.match("bana 3b kırmızı bir araba yap")[1] == {"ne": "kırmızı bir araba"}
    assert "atölye" in (await say(app, "3b atölyeyi aç"))["text"]


async def test_held_object_is_read_and_price_is_bounded(make, monkeypatch):
    from gamm.eye import eldeki
    app = await make()
    seen = {}

    async def ask(prompt, **k):
        seen.update(k)
        return '{"nesne":"Logitech M185 fare","emin":"orta","ozellikler":["Kablosuz","Gri"],"fiyat":{"en_az":600,"en_cok":400},"arama":"logitech m185"}'
    monkeypatch.setattr(app.brain, "ask", ask)
    r = await app.commands["held.look"]({"image": "/9j/4AAQ"})
    assert r["price"] == [400, 600] and r["features"] == ["Kablosuz", "Gri"] and seen["needs"] == {"camera"} and seen["only"]      # sohbet kareyle birlikte gitmez
    with pytest.raises(ValueError):
        await app.commands["held.look"]({"image": "aGVsbG8="})
    assert eldeki.clean({"nesne": "", "fiyat": {"en_az": "x"}}) == {"name": "", "sure": "dusuk", "price": None, "features": [], "search": ""}
    for t in ("elimde ne var", "bu ne kadar", "elimdekinin fiyatı ne"):
        assert app.tools.match(t)[0].name == "elimde_ne_var", t


async def test_scanned_mesh_is_kept_and_checked(make):
    import base64
    app = await make()
    e = lambda n: base64.b64encode(bytes(n)).decode()
    good = {"pos": e(18), "col": e(9), "idx": e(12)}
    i = await app.commands["shape.mesh_put"](good)
    assert await app.commands["shape.mesh_get"]({"id": i}) == good
    assert sekil.clean([{"t": "tarama", "id": i}])[0]["id"] == i and not sekil.clean([{"t": "tarama", "id": "../../x"}])
    for bad in ({**good, "col": e(6)}, {**good, "pos": "!"}, {}):
        with pytest.raises(ValueError):
            await app.commands["shape.mesh_put"](bad)
    with pytest.raises(ValueError):
        await app.commands["shape.mesh_get"]({"id": "../sekil"})
    for t in ("bunu tara", "kamerayla tara", "bunu 3b tara", "elimdekinin 3d modelini çıkar"):
        assert app.tools.match(t)[0].name == "nesne_tara", t
