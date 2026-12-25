import json
import time

import httpx
import pytest

from conftest import answer, say
from gamm.eye import canli as C
from gamm.eye.brifing import scenes
from gamm.voice.baglam import follow_up, repair

W = {"current": {"temperature_2m": 11.6, "apparent_temperature": 9.2, "wind_speed_10m": 20, "weather_code": 61}, "daily": {"time": ["2026-12-25"], "temperature_2m_min": [7.1], "temperature_2m_max": [13.4], "weather_code": [61], "precipitation_probability_max": [80]}}
KUR = '<?xml version="1.0"?><Tarih_Date><Currency CurrencyCode="USD"><Unit>1</Unit><ForexSelling>{}</ForexSelling></Currency><Currency CurrencyCode="EUR"><Unit>1</Unit><ForexSelling>50.5</ForexSelling></Currency><Currency CurrencyCode="JPY"><Unit>100</Unit><ForexSelling>30</ForexSelling></Currency></Tarih_Date>'
RSS = '<rss><channel><item><title><![CDATA[{}]]></title><link>https://x.test/1</link><description>&lt;p&gt;Metin&lt;/p&gt;</description><pubDate>Fri, 25 Dec 2026 10:00:00 +0300</pubDate></item></channel></rss>'


@pytest.fixture
async def live(make, net):
    app = await make()
    old, app.up = net.handle, True

    async def web(req):
        h = req.url.host
        if h not in ("api.open-meteo.com", "www.tcmb.gov.tr") and h not in C.FEEDS.__repr__():
            return await old(req)
        net.sent.append(req)
        if not app.up:
            raise httpx.ConnectError("kapalı")
        if "meteo" in h:
            return httpx.Response(200, json=W)
        if "tcmb" in h:
            return httpx.Response(200, text=KUR.format("43.1" if "today" in str(req.url) else "42.0")) if not str(req.url).endswith("20122026.xml") else httpx.Response(404)
        if not any(x in h for x in ("aa.com", "ntv", "trthaber")):
            return httpx.Response(503)
        return httpx.Response(200, text=RSS.format("İzmir Ankara hızlı tren hattında seferler %20 arttı" if "aa.com" in h else "Hızlı tren İzmir Ankara hattında yeni seferler" if "ntv" in h else "Van gölünde ölçüm başladı"))
    app.egress._cloud._transport.handler = web
    return app


async def test_live_needs_one_consent_and_sends_only_city(live, net):
    asked = answer(live, "deny", "session")
    with pytest.raises(ValueError, match="kapalı kaldı"):
        await live.commands["live.set"]({"on": True})
    assert not net.cloud
    v = await live.commands["live.set"]({"on": True})
    assert len(asked) == 2 and v["hava"]["data"]["temp"] == 12 and v["doviz"]["data"]["now"]["USD"] == 43.1
    q = [r for r in net.cloud if "meteo" in r.url.host][0].url.params
    assert q["latitude"] == "41.0" and all(not r.content for r in net.cloud)
    assert v["haber"]["data"][0]["sources"] == ["AA", "NTV"]
    assert (await say(live, "dolar kaç"))["text"].startswith("TCMB satış kuru: Dolar 43,10 TL, Euro 50,50 TL")
    assert (await say(live, "Ankara'da hava nasıl"))["text"].startswith("Ankara: 12 derece, hafif yağmurlu")


async def test_failure_keeps_last_data_and_says_so(live, make):
    answer(live, "always")
    await live.commands["live.set"]({"on": True})
    live.up = False
    v = await live.commands["live.set"]({"force": True})
    assert v["doviz"]["data"]["now"]["USD"] == 43.1 and "ulaşılamadı" in v["doviz"]["error"] and "güncellenemedi" in (await say(live, "dolar kaç"))["text"]
    v = await live.commands["live.set"]({"city": "İzmir", "force": True})
    assert v["hava"]["data"] is None and v["hava"]["error"]                     # İstanbul'un havası İzmir diye gösterilmez
    again = await make()
    assert again.live.view()["doviz"]["data"]["now"]["USD"] == 43.1             # önbellek diskte


async def test_lock_stops_live_and_demo_is_offline_and_labelled(live, net):
    live.gate.set_lock(True)
    with pytest.raises(ValueError, match="Dışarıya kapalı"):
        await live.commands["live.set"]({"on": True})
    v = await live.commands["live.set"]({"demo": True})
    assert v["demo"] and "DEMO" in (await say(live, "dolar kaç"))["text"] and not net.cloud
    assert (await live.commands["brief.build"]({}))["demo"] is True


async def test_brief_scenes_only_from_data(live):
    answer(live, "session")
    b = await live.commands["brief.build"]({})
    t = [s["type"] for s in b["scenes"]]
    assert t[:2] == ["hava", "grafik"] and "karsilastirma" in t and t[-1] == "harita"
    comp = b["scenes"][t.index("karsilastirma")]
    assert comp["data"]["numbers"] == ["%20"] and len(comp["data"]["items"]) == 2 and "2 kaynak" in comp["say"]
    assert {p["name"] for p in b["scenes"][-1]["data"]["places"]} >= {"İzmir", "Ankara"} and "yükseldi" in b["scenes"][1]["say"]
    live.live.data = {}
    assert [s["type"] for s in scenes(live.live, live.world.geo)] == ["baslik"]


def test_hostile_feeds():
    with pytest.raises(ValueError):
        C.xml(b'<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    i = C.parse_feed("x", RSS.format("<script>alert(1)</script>Başlık").replace("https://x.test/1", "javascript:alert(1)").encode())[0]
    assert i["url"] == "" and "<" not in i["title"] and i["text"] == "Metin"
    a = C.parse_feed("x", '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link href="https://a.test"/><updated>2026-12-25T10:00:00Z</updated></entry></feed>'.encode())[0]
    assert a["url"] == "https://a.test" and a["ts"]


# ---- bağlamlı ses ----
def test_name_and_context_repair():
    assert repair("Gam, hava nasıl", []) == "GAMM, hava nasıl" and repair("kem bana not al", []) == "GAMM bana not al" and repair("Gam yükü arttı", []) == "Gam yükü arttı"
    recent = ["Göbeklitepe kazısı hakkında konuşalım", "Bugün Schmidt ile görüştüm"]
    assert repair("göbekletepe ne zaman bulundu", recent) == "Göbeklitepe ne zaman bulundu"
    assert repair("dün geldin mi", ["yarın geldim"]) == "dün geldin mi" and repair("kitabı okudum", ["kitapı okudun"]) == "kitabı okudum"


def test_follow_up_detection():
    assert all(map(follow_up, ("peki neden", "normal mi", "ya yarın", "daha kısa"))) and not any(map(follow_up, ("bu projeyi cuma gününe kadar bitirmem gerekiyor", "kahve sevmem", "not al: süt")))


async def test_short_follow_up_gets_previous_topic(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "session")
    await say(app, "kasa kararım neydi arşivde")
    await say(app, "peki neden")
    b = json.loads(net.cloud[-1].content)
    assert "devam sorusu" in b["messages"][0]["content"] and any(t["function"]["name"] == "arsivde_ara" for t in b["tools"])


async def test_stt_context_only_with_chat_consent(make, net):
    app = await make()
    await say(app, "saat kaç")
    app.gate.grant("groq", {"audio"}, "session")
    g = app.stt.engines[1]
    await g.transcribe(b"\0\0" * 100)
    assert b"prompt" not in net.cloud[-1].content
    app.gate.grant("groq", {"chat"}, "session")
    await g.transcribe(b"\0\0" * 100)
    assert b'name="prompt"' in net.cloud[-1].content and "saat kaç".encode() in net.cloud[-1].content
