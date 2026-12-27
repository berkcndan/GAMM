"""Odayı tarama: yön ve uzaklıktan plan, tekrarlar, elle eklenenler, bozuk cevap."""
import base64
import json

import pytest

from gamm.eye.room import place

YAWS = [0, 40, 80, 120, 160, 200, 240, 280, 320]
JPG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 60).decode()


def test_directions_become_a_plan():
    r = place({"duvarlar": [{"kare": 1, "uzaklik": 3}, {"kare": 3, "uzaklik": 2}, {"kare": 7, "uzaklik": 2}],
               "esyalar": [{"kare": 1, "yatay": .5, "uzaklik": 2.5, "name": "Yatak", "w": 2, "d": 1, "h": .5}, {"kare": 2, "yatay": 0, "uzaklik": 2.4, "name": "yatak", "w": 2, "d": 1},
                           {"kare": 3, "yatay": .7, "uzaklik": 1.7, "name": "Masa", "w": 1.2, "d": .6}, {"kare": 99, "name": "yok"}, "bozuk"]}, YAWS)
    bed, desk = r["boxes"]
    assert len(r["boxes"]) == 2 and 3.5 < r["w"] < 4.6                 # aynı yatak iki karede: bir kez
    assert bed["y"] > r["d"] / 2 and desk["x"] > r["w"] / 2            # karşıda yatak, sağda masa
    assert (desk["w"], desk["d"]) == (.6, 1.2)                          # yan duvardaki eşya döner
    assert all(0 <= b["x"] and b["x"] + b["w"] <= r["w"] + .01 and 0 <= b["y"] and b["y"] + b["d"] <= r["d"] + .01 for b in r["boxes"])


def test_empty_answer_says_so():
    with pytest.raises(ValueError, match="seçilemedi"):
        place({}, YAWS)


async def test_tour_keeps_what_the_user_added(make, net):
    app = await make()
    app.gate.grant("groq", {"chat", "camera"}, "session")
    await app.commands["room.save"]({"room": {"w": 5, "d": 4, "boxes": [{"name": "Dolap", "x": 0, "y": 0, "w": 1, "d": .5, "h": 2}, {"name": "eski", "x": 1, "y": 1, "tag": "varsayim"}]}})
    net.queue["groq"] = [json.dumps({"esyalar": [{"kare": 1, "uzaklik": 2, "name": "Koltuk"}], "duvarlar": [{"kare": 1, "uzaklik": 3}]})]
    r = await app.commands["room.tour"]({"images": [JPG], "yaws": YAWS})
    assert [b["name"] for b in r["room"]["boxes"]] == ["Dolap", "Koltuk"] and "saat yönünde" in net.cloud[-1].content.decode()
    with pytest.raises(ValueError, match="okunamadı"):
        await app.commands["room.tour"]({"images": [JPG], "yaws": [0]})
