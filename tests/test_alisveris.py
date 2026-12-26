"""Alışveriş: gerçek tarayıcı, sahte mağazalar. Ödeme düğmesine asla basılmaz; doğrulama aşılmaz, kullanıcıya bırakılır."""
import asyncio
import re
from urllib.parse import unquote

import pytest

from conftest import answer, say
from gamm.bridges import alisveris, magazalar
from test_hesap import BROWSER

need = pytest.mark.skipif(not BROWSER, reason="tarayıcı yok")
CARD = '<div class="k"><a href="/{slug}"><img alt="{name}" width=40 height=40></a><a href="/{slug}"><h3 class="product-name">{name}</h3></a><del>999,00 TL</del><span class="fiyat">{price}</span><small>1500 TL üzeri kargo bedava</small><small>{note}</small></div>'
GOODS = {"robotistan": [("uno-klon", "Arduino Uno R3 Klon", "394,30 TL", ""), ("uno-kutu", "Arduino Uno Plastik Kutu", "20,00 TL", ""), ("mega", "Raspberry Pi 5", "10,00 TL", "")],
         "direnc": [("uno-dip", "Arduino Uno R3 DIP", "1.384,71 TL", ""), ("uno-ucuz", "Arduino Uno R3 SMD", "₺ 300,00", "Tükendi"), ("uno-fiyatsiz", "Arduino Uno Rev4", "", "")]}


def html(body: str) -> str:
    return f"<!doctype html><html><head><title>Mağaza</title></head><body><nav>{'<a href=/kategori/x>kategori</a>' * 30}</nav>{body}</body></html>"


@pytest.fixture
async def shop(make):
    app = await make(GAMM_TARAYICI=BROWSER, GAMM_TARAYICI_GIZLI="1")
    app.state = st = {"cart": {}, "paid": 0, "wall": set(), "price": {}}

    async def prepare(ctx):
        async def serve(route):
            u = route.request.url
            k, path = magazalar.shop_of(u), "/" + unquote(u.split("//")[1].split("/", 1)[1])
            goods = {g[0]: g for g in GOODS.get(k, [])}
            if k in st["wall"]:
                return await route.fulfill(status=403, content_type="text/html", body="<title>Attention Required!</title>Sorry, you have been blocked")
            if path.startswith("/ode"):
                st["paid"] += 1
            if path.startswith("/ekle/"):
                st["cart"].setdefault(k, []).append(goods[path[6:]][1])
                return await route.fulfill(status=200, body="ok")
            if path.startswith("/sepet"):
                body = "".join(f"<p>{n}</p>" for n in st["cart"].get(k, [])) + "<button onclick=\"location='/ode'\">Ödemeye geç</button>"
            elif path.startswith("/arama"):
                body = "<main>" + "".join(CARD.format(slug=s, name=n, price=p, note=x) for s, n, p, x in goods.values()) + "</main>"
            else:
                g = goods[path[1:]]
                body = (f"<h1>{g[1]}</h1><b>{st['price'].get(g[0], g[2])}</b><button onclick=\"location='/ode'\">Hemen al</button><button onclick=\"location='/ode'\">Satın al</button>"
                        f"<button onclick=\"fetch('/ekle/{g[0]}').then(()=>document.body.append('Ürün sepetinize eklendi'))\">Sepete Ekle</button>")
            await route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html(body))
        await ctx.route("**/*", serve)
    app.shopping.prepare, app.shopping.pace = prepare, .4
    return app


async def search(app, text="arduino uno", shops=("robotistan", "direnc")):
    lid = await app.commands["shop.new"]({"text": text, "shops": list(shops)})
    await app.shopping.task
    return app.shopping.get(lid)


@need
async def test_finds_the_cheapest_real_product_and_fills_the_cart(shop):
    asked = answer(shop, "session")
    lst = await search(shop)
    i = lst["items"][0]
    by = {x["name"]: x for x in i["found"]}
    assert "Satın alma ve ödeme adımına dokunulmaz" in asked[0]["detail"]
    assert by["Arduino Uno R3 Klon"]["price"] == 394.3 and by["Arduino Uno R3 DIP"]["price"] == 1384.71 and "Raspberry Pi 5" not in by
    assert by["Arduino Uno Plastik Kutu"]["side"] and not by["Arduino Uno R3 SMD"]["stock"] and "Arduino Uno Rev4" not in by      # fiyatsız ürün komşusunun fiyatını almaz
    assert i["best"] == by["Arduino Uno R3 Klon"]["url"]
    r = await shop.commands["shop.add"]({"id": lst["id"], "item": i["id"], "url": i["best"]})
    assert r["ok"] and r["sure"] and shop.state["cart"] == {"robotistan": ["Arduino Uno R3 Klon"]} and not shop.state["paid"]
    again = alisveris.Shopping(shop)
    assert again.lists[0]["items"][0]["added"][0]["shop"] == "robotistan"
    await shop.commands["shop.cart"]({"shop": "robotistan"})
    assert "/sepet" in await shop.shopping.win.js("location.href")


@need
async def test_price_rise_is_asked_and_blocked_shop_is_skipped(shop):
    answer(shop, "session")
    shop.state["wall"].add("direnc")
    lst = await search(shop)
    assert "engelledi" in shop.shopping.skip["direnc"] and lst["items"][0]["found"]
    shop.state["price"]["uno-klon"] = "500,00 TL"
    a = {"id": lst["id"], "item": lst["items"][0]["id"], "url": lst["items"][0]["best"]}
    r = await shop.commands["shop.add"](a)
    assert not r["ok"] and r["price"] == 500 and not shop.state["cart"]
    assert (await shop.commands["shop.add"]({**a, "price_ok": True}))["ok"]


async def test_no_consent_no_search(make):
    app = await make()
    answer(app, "deny")
    await search(app)
    assert "Açılmadı" in app.shopping.status["text"] and app.shopping.win is None


def test_requests_are_understood():
    assert magazalar.parse("kablosuz kulaklığı")[0]["q"] == "kablosuz kulaklık"
    p = magazalar.parse("2 tane arduino uno, hc-sr04 ve jumper kablo x3")
    assert [(x["q"], x["n"]) for x in p] == [("arduino uno", 2), ("hc-sr04", 1), ("jumper kablo", 3)]
    assert "robotistan" in magazalar.suggest(["arduino"]) and "robotistan" not in magazalar.suggest(["ayakkabı"]) and "itopya" in magazalar.suggest(["rtx 4060 ekran kartı"])


async def test_sentences(make):
    app = await make()
    for t, q in (("arduino uno almak istiyorum en ucuzunu bul", "arduino uno"), ("kablosuz kulaklığı almak istiyorum", "kablosuz kulaklığı"), ("proje için arduino uno, servo motor lazım", "arduino uno, servo motor"), ("ssd en ucuzunu bul", "ssd"), ("sepet oluştur: vida, matkap", "vida, matkap")):
        h = app.tools.match(t)
        assert h and h[0].name == "alisveris_ara" and h[1]["ne"].startswith(q), (t, h)
    assert app.tools.match("robotistan sepetini aç")[0].name == app.tools.match("sepetlerimi göster")[0].name == "sepetler"
    for t in ("randevu almak istiyorum", "bu proje için ne düşünüyorsun", "seni almak"):
        h = app.tools.match(t)
        assert not h or h[0].name != "alisveris_ara", t


def test_shell_and_core_know_the_same_shops():
    from pathlib import Path
    js = (Path(__file__).parents[1] / "masaustu/main.js").read_text(encoding="utf-8")
    rx = re.search(r"alisveris: /(.+?)/ \}", js)[1]
    for v in magazalar.SHOPS.values():
        for u in filter(None, v[1:3]):
            assert re.search(rx, u.split("/")[2]) and magazalar.shop_of(u), u
    assert not re.search(rx, "trendyol.com.kotu.net") and not magazalar.shop_of("https://kotu.net/trendyol.com")
