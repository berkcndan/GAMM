import math

import pytest

from conftest import answer, say
from gamm.eye import room as R
from gamm.eye.world import km, parse


async def test_places_offline_and_marks_persist(make, net):
    app = await make()
    assert (await say(app, "İstanbul'a işaret koy: vapur"))["text"] == "İstanbul işaretlendi."
    again = await make()
    assert again.world.marks[0]["note"] == "vapur" and not net.cloud
    assert km((41.01, 28.96), (39.93, 32.86)) == pytest.approx(350, abs=5)
    assert app.world.geo.find("Uydurmaşehir") is None


async def test_feed_needs_consent_then_shows_in_scan(make, net):
    app = await make()
    net.web["earthquake.usgs.gov"] = {"features": [{"id": "a", "geometry": {"coordinates": [27.2, 38.4, 7]}, "properties": {"place": "İzmir açığı", "mag": 4.2, "time": 1.8e12}},
                                                   {"id": "bozuk", "geometry": {"coordinates": [999, 38]}, "properties": {"mag": 1, "time": 0}}, {"id": "c"}]}
    asked = answer(app, "deny", "once")
    with pytest.raises(ValueError, match="Yüklenmedi"):
        await app.commands["world.feed"]({"source": "usgs"})
    assert not net.cloud and "IP" in asked[0]["detail"]
    await app.commands["world.feed"]({"source": "usgs"})
    assert len(net.cloud) == 1 and net.cloud[0].content == b""
    s = app.world.scan(38.42, 27.14, 100)
    assert [h["name"] for h in s["hits"]] == ["İzmir açığı"] and s["missing"] == ["Doğa olayları"]
    app.gate.set_lock(True)
    app.world.feeds.clear()
    with pytest.raises(ValueError, match="kilid"):
        await app.commands["world.feed"]({"source": "usgs"})


def test_event_feed_parsing():
    d = {"events": [{"id": "E1", "title": "Yangın", "categories": [{"title": "Wildfires"}], "geometry": [{"type": "Point", "coordinates": [30, 37], "date": "2026-07-01T00:00:00Z"}]}, {"id": "E2"}]}
    assert parse("eonet", d) == [{"id": "eonet:E1", "lat": 37.0, "lon": 30.0, "layer": "olay", "name": "Yangın", "ts": None, "detail": "Wildfires · 2026-07-01"}]


async def test_curiosity_local_cards_need_no_model(make, net):
    app = await make()
    app.archive.add_note("Efes gezisi için otel bakılacak", "note")
    app.people.add("whatsapp", "selin", "Selin Kaya", "merhaba", 1.8e9)
    r = await app.commands["curiosity.quick"]({"text": "Selin Kaya 12 Mart 2026 tarihinde Ankara'da Efes müzesi için 1.500 TL ödedi"})
    q = {c["q"]: c["tag"] for c in r["cards"]}
    assert q["Selin Kaya"] == "veri" and q["Ankara haritada"] == "veri" and "12 Mart 2026 için not al" in q and "1.500 TL makul mü?" in q and not net.cloud


async def test_curiosity_model_cards_are_marked_and_consented(make, net):
    app = await make()
    asked = answer(app, "once")
    net.reply["groq"] = 'İşte: {"konu":"Efes","ozet":"Antik kent.","kartlar":[{"soru":"Kaç yaşında?","neden":"tarih"},{"bozuk":1}]}'
    r = await app.commands["curiosity.look"]({"text": "Efes antik kenti"})
    assert r["topic"] == "Efes" and r["cards"] == [{"q": "Kaç yaşında?", "why": "tarih", "tag": "cikarim"}] and "ekran" in asked[0]["detail"].lower()


# ---- oda: elle çözülebilir örnekler ----
def cam(**k):
    return {"kind": "kamera", "name": "K", "x": 0, "y": 0, "z": 1, "yaw": 0, "pitch": 0, "fov": 90, "range": 10, **k}


def test_field_of_view_edges():
    c = cam(x=2, y=2)
    assert R.in_view(c, (4, 2, 1)) and R.in_view(c, (4, 3.99, 1)) and not R.in_view(c, (4, 4.02, 1)) and not R.in_view(c, (1, 2, 1))
    assert not R.in_view(cam(x=2, y=2, range=1.5), (4, 2, 1))
    v = 2 * math.tan(math.atan(9 / 16))                                         # 2 m ileride dikey yarı görüş
    assert R.in_view(c, (4, 2, 1 + v - .01)) and not R.in_view(c, (4, 2, 1 + v + .01))
    down = cam(x=0, y=0, z=2, pitch=-45)
    assert R.in_view(down, (2, 0, 0)) and not R.in_view(down, (2, 0, 2.5))


def test_wall_blocks_sight_and_low_furniture_does_not():
    b = {"x": 1, "y": -1, "w": .2, "d": 2, "h": 2}
    assert not R.clear((0, 0, 1), (3, 0, 1), [b]) and R.clear((0, 0, 1), (3, 0, 1), [{**b, "h": .9}]) and R.clear((0, 0, 1), (3, 0, 1), [{**b, "h": 1}])
    assert R.clear((0, 0, 2.5), (.9, 0, 0), [b])


def test_coverage_half_room_and_suggestion_improves():
    r = R.clean({"w": 6, "d": 4, "h": 2.6, "devices": [cam(x=3, y=2, fov=178, range=20)]})
    c = R.coverage(r)
    assert c["percent"] == pytest.approx(50, abs=3) and c["blind_m2"] == pytest.approx(12, abs=.8)
    room = R.clean({"w": 6, "d": 5, "h": 2.6, "boxes": [{"name": "dolap", "x": 2.5, "y": 0, "w": .6, "d": 3, "h": 2.4}]})
    one = R.suggest(room, "kamera")["devices"]
    two = R.suggest(room, "kamera", 2)["devices"]
    p1, p2 = R.coverage({**room, "devices": one})["percent"], R.coverage({**room, "devices": two})["percent"]
    assert p1 > 50 and p2 > p1 and p2 > 90


def test_hub_prefers_seeing_devices():
    room = R.clean({"w": 5, "d": 4, "h": 2.6, "boxes": [{"name": "dolap", "x": 2, "y": 0, "w": .4, "d": 2.5, "h": 2.6}], "targets": [{"name": "TV", "x": .1, "y": .3, "z": 1}, {"name": "Klima", "x": 4.9, "y": .3, "z": 2.2}]})
    hub = R.suggest(room, "hub")["devices"]
    assert all(t["by"] for t in R.coverage({**room, "devices": hub})["targets"])


def test_floor_measurement_inverts_projection():
    fov, h, tilt, ratio = 65, 1.5, math.radians(12), .5625
    f = .5 / math.tan(math.radians(fov) / 2)
    want, px = [(-1.5, 3), (1.5, 3), (0, 2), (2, 5)], []
    for x, y in want:                                                           # ileri izdüşüm
        fwd, down = y * math.cos(tilt) + h * math.sin(tilt), h * math.cos(tilt) - y * math.sin(tilt)
        px.append((.5 + f * x / fwd, .5 + f * down / fwd / ratio))
    got = R.floor_points(px, fov, h, .5 - f * math.tan(tilt) / ratio, ratio)
    assert all(math.dist(a, b) < .02 for a, b in zip(got, want))
    with pytest.raises(ValueError):
        R.floor_points([(.5, .1)], fov, h, .4, ratio)


def test_room_input_is_bounded():
    r = R.clean({"w": 1e9, "d": "x", "h": float("nan"), "boxes": [{"x": -5, "w": 99}, 3], "devices": [{"kind": "bomba"}, {"kind": "hub"}]})
    assert r["w"] == 30 and r["d"] == 4 and r["h"] == 2.6 and len(r["boxes"]) == 1 and len(r["devices"]) == 1
