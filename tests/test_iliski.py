import random
from datetime import datetime

import pytest

from conftest import say
from gamm.memory import iliski as I

NOW = datetime(2026, 12, 25, 20).timestamp()
H = 3600


def talk(weeks_old=6, old=5, new=5, starter="his", wait_old=5, wait_new=5, his_open="naber nasılsın", mine_new=None, seed=1):
    """Günde bir konuşma; old/new: konuşma başına onun mesaj sayısı."""
    r, out = random.Random(seed), []
    for d in range(weeks_old * 7 + 14, 0, -1):
        recent = d <= 14
        n, w = (new, wait_new) if recent else (old, wait_old)
        t = NOW - d * I.DAY + r.random() * H
        st = starter if isinstance(starter, str) else starter[recent]
        if st == "his" and n:
            out.append((False, his_open, t)); t += 120
        for i in range(max(n, mine_new or n) if recent else n):
            out.append((True, "tamam bakarım", t)); t += w * 60
            if i < n - (st == "his"):
                out.append((False, "olur", t)); t += 60
    return out


def signs(msgs):
    c = {"name": "Ece", "kind": "whatsapp", "days": {}, "told": {}}
    I.fold_in(c, msgs)
    return {s["id"] for s in I.read_signs(c, NOW)["signs"]}, c


def test_steady_friend_raises_nothing_bad():
    s, _ = signs(talk())
    assert s <= {"ilgili"}


def test_fading_interest_is_noticed():
    s, c = signs(talk(old=6, new=2, mine_new=6, starter=["his", "mine"], wait_old=5, wait_new=170))
    assert {"azaldi", "gec", "baslatmiyor"} <= s
    assert "haftada" in " ".join(x["text"] for x in I.read_signs(c, NOW)["signs"])


def test_both_busy_is_not_blamed_on_them():
    s, _ = signs(talk(old=6, new=2))
    assert "ikiniz" in s and "azaldi" not in s


def test_only_writes_when_needing_something():
    s, c = signs(talk(his_open="kanka bana 200 lira borç atar mısın"))
    assert "istek" in s
    assert "kullanıyor" not in str(I.read_signs(c, NOW))
    assert "istek" not in signs(talk(his_open="akşam kahve içelim mi"))[0]
    assert not I._ASK.search("cay ister misin") and not I._ASK.search("iyi misin")


def test_short_history_never_claims_a_trend():
    s, c = signs(talk(weeks_old=0, new=1))
    assert not I.read_signs(c, NOW)["enough"] and not s & {"azaldi", "artti", "gec", "baslatmiyor"}


def test_reading_twice_counts_once_and_a_gap_resets():
    m = talk()
    _, c = signs(m)
    before = I._sum(c, 0, NOW + I.DAY)
    assert I.fold_in(c, m[-50:]) == 0 and I._sum(c, 0, NOW + I.DAY) == before
    I.fold_in(c, [(False, "selam", NOW + 40 * I.DAY)])           # arası okunamadı
    assert c["since"] == NOW + 40 * I.DAY and len(c["days"]) == 1


class Fake:
    def __init__(self, msgs):
        self.msgs, self.state, self.reads = msgs, {"whatsapp": "hazir"}, 0
        self.chats = {"whatsapp": [{"name": "Ece Kaya", "unread": 1}]}

    async def read(self, k, want, screens=6, limit=80):
        self.reads += 1
        return "Ece Kaya", [{"mine": a, "who": "" if a else "Ece Kaya", "text": t, "ts": ts} for a, t, ts in self.msgs]


async def test_nudge_once_waits_for_unread_and_stores_no_text(make, net, tmp_path):
    app = await make()
    r, r_msgs = app.relations, talk(old=6, new=2, mine_new=6)
    r.clock = lambda: NOW
    app.accounts = f = Fake([m for m in r_msgs if m[2] < NOW - 14 * I.DAY])
    out = (await say(app, "Ece Kaya'yı takip et"))["text"]
    assert "takipte" in out and f.reads == 1
    f.msgs, r.cards["whatsapp:ece kaya"]["seen"] = r_msgs, 0
    await r.tick()
    assert f.reads == 1                                          # okunmamış mesajı varken sohbet açılmaz
    f.chats["whatsapp"][0]["unread"] = 0
    await r.tick()
    last = app.archive.messages(app.assistant.session)[-1]
    assert "Ece Kaya hakkında" in last["text"] and "az yazıyor" in last["text"] and last["classes"] == "contact"
    n = len(app.archive.messages(app.assistant.session))
    r.cards["whatsapp:ece kaya"]["seen"] = 0
    await r.tick()
    assert len(app.archive.messages(app.assistant.session)) == n and not net.cloud
    assert "bakarım" not in (tmp_path / "data" / "iliski.json").read_text(encoding="utf-8")
    t = (await say(app, "insanları değerlendir"))["text"]
    assert "Dikkatimi çekenler" in t and "niyet" in t
    assert "Ece Kaya" in (await say(app, "Ece Kaya beni kullanıyor mu?"))["text"]


@pytest.mark.parametrize("cmd,who,text", [("Ece'ye yaz: geliyorum", "Ece", "geliyorum"), ("anneme mesaj at: yoldayım", "annem", "yoldayım"), ("Ahmet abiye whatsapptan yaz: tamam abi", "Ahmet abi", "tamam abi")])
async def test_natural_send_command_asks_first(make, cmd, who, text):
    app = await make()
    sent = []

    class A:
        async def deliver(self, *a):
            sent.append(a)
            return a[1]
    app.accounts.deliver = A().deliver
    from conftest import answer
    asked = answer(app, "deny", "yes")
    await say(app, cmd)
    assert not sent and text in str(asked[0])
    await say(app, cmd)
    assert sent == [("whatsapp", who, text)]


async def test_notes_are_not_messages(make):
    app = await make()
    app.accounts.deliver = None
    r = await say(app, "bana yaz: süt al")
    assert "gönderildi" not in r["text"]
