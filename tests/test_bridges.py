import asyncio
import base64
import io
import json
import re
import sys
import zipfile

import pytest

from conftest import answer, say
from gamm.bridges import exports as X
from gamm.bridges import pc
from gamm.core.privacy import PrivacyBlocked


def discord(app, key="x" * 20):
    app.cfg.env["DISCORD_BOT_TOKEN"] = key
    d = app.discord
    d.dispatch("READY", {"user": {"id": "1"}})
    d.dispatch("GUILD_CREATE", {"name": "Ekip", "channels": [{"id": "10", "name": "genel", "type": 0}, {"id": "11", "name": "ses", "type": 2}, {"id": "12", "name": "duyuru", "type": 0}]})
    return d


def msg(cid="10", text="toplantı 15'te", **k):
    return {"channel_id": cid, "guild_id": "5", "author": {"id": "7", "username": "mert"}, "content": text, "timestamp": "2026-12-01T10:00:00+00:00", **k}


async def test_only_selected_channels_are_heard_and_nothing_hits_disk(make, tmp_path):
    app = await make()
    d = discord(app)
    d.take(msg())
    assert not d.recent
    d.listen.add("10")
    d.take(msg()); d.take(msg(author={"id": "8", "username": "b", "bot": True}))
    assert len(d.recent["10"]) == 1 and app.people.view()[0]["name"] == "mert"
    assert not any("toplantı 15" in p.read_text(errors="ignore") for p in (tmp_path / "data").iterdir() if p.suffix != ".db" and p.is_file())


async def test_send_always_asks_and_sends_exact_text(make, net):
    app = await make()
    discord(app)
    net.web["discord.com"] = {}
    app.gate.grant("discord", {"bot", "chat"}, "always")                       # geniş izin bile onayı atlatmaz
    app.perms.set("msg.send", "allow")
    asked = answer(app, "deny", "yes", "yes")
    send = app.commands["discord.send"]
    assert await send({"id": "10", "text": "selam @everyone"}) is False and not net.cloud
    assert await send({"id": "10", "text": "selam @everyone"}) is True
    body = json.loads(net.cloud[0].content)
    assert body == {"content": "selam @everyone", "allowed_mentions": {"parse": []}} and asked[1]["preview"] == "selam @everyone" and asked[1]["kind"] == "send"
    assert (await say(app, "discord genel yaz: geliyorum"))["text"] == "#genel kanalına gönderildi." and "geliyorum" in asked[2]["detail"]


async def test_lock_blocks_even_approved_send(make, net):
    app = await make()
    discord(app)
    answer(app, "yes")
    app.gate.set_lock(True)
    with pytest.raises(PrivacyBlocked):
        await app.commands["discord.send"]({"id": "10", "text": "x"})
    assert not net.cloud


async def test_summary_needs_contact_consent(make, net):
    app = await make()
    d = discord(app)
    d.listen.add("10"); d.take(msg(text="şifrem: kedi99 toplantı var"))
    app.gate.grant("groq", {"chat"}, "always")
    asked = answer(app, "deny", "once")
    assert await app.commands["discord.summary"]({"id": "10"}) == "yerel cevap" and not net.cloud and "Başkalarının" in asked[0]["detail"].replace("başkalarının", "Başkalarının")
    await app.commands["discord.summary"]({"id": "10"})
    assert "kedi99" not in net.cloud[0].content.decode()


class FakeWs:
    def __init__(self, frames):
        self.frames, self.sent = frames, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def send(self, t):
        self.sent.append(json.loads(t))

    async def __aiter__(self):
        for f in self.frames:
            yield json.dumps(f)
        await asyncio.sleep(9)


async def test_gateway_handshake_needs_consent_and_stops_on_revoke(make, monkeypatch):
    app = await make()
    app.cfg.env["DISCORD_BOT_TOKEN"] = "gizli-bot-anahtari"
    ws, urls = FakeWs([{"op": 10, "d": {"heartbeat_interval": 20}}, {"op": 0, "s": 1, "t": "READY", "d": {"user": {"id": "1"}}}]), []
    import websockets
    monkeypatch.setattr(websockets, "connect", lambda url, **k: urls.append(url) or ws)
    answer(app, "deny")
    app.discord.enabled = True
    app.discord.start()
    await asyncio.sleep(.05)
    assert app.discord.state == "error" and not urls
    app.gate.grant("discord", {"bot"}, "session")
    app.discord.start()
    await asyncio.sleep(.1)
    assert app.discord.state == "on" and ws.sent[0]["op"] == 2 and ws.sent[0]["d"]["token"] == "gizli-bot-anahtari" and any(m["op"] == 1 for m in ws.sent)
    app.gate.revoke("discord")
    n = len(ws.sent)
    await asyncio.sleep(.08)
    assert len(ws.sent) == n
    await app.discord.stop()


# ---- WhatsApp / Instagram ----
WA = "12.03.2026 21:45 - Mesajlar uçtan uca şifrelidir.\n12.03.2026 21:45 - Berk: naber\n12.03.2026 21:55 - Ayşe Yılmaz: iyiyim\nikinci satır: devam\n13.03.2026 09:00 - Berk: ok\n"


@pytest.mark.parametrize("text,who,n", [(WA, "Ayşe Yılmaz", 3), ("[12.03.2026 21:45:10] Ali: a\n\u200e[12.03.2026 21:46:10] Ali: \u200egörüntü dahil edilmedi\n", "Ali", 2), ("3/25/26, 9:45\u202fPM - Zoe: hi\n", "Zoe", 1)])
def test_whatsapp_formats(text, who, n):
    m = X.parse_whatsapp(text)
    assert len(m) == n and who in {x[1] for x in m}


def test_whatsapp_details():
    import time
    m = X.parse_whatsapp(WA)
    assert m[1][2] == "iyiyim\nikinci satır: devam" and m[1][0] - m[0][0] == 600
    assert time.localtime(X.parse_whatsapp("3/25/26, 9:45 PM - Zoe: hi")[0][0])[:5] == (2026, 3, 25, 21, 45)


def test_instagram_encoding_fixed():
    raw = json.dumps({"messages": [{"sender_name": "Çağrı".encode().decode("latin-1"), "timestamp_ms": 1.8e12, "content": "görüşürüz".encode().decode("latin-1")}, {"sender_name": "x", "timestamp_ms": 1}]})
    assert X.parse_instagram(raw) == [(1.8e9, "Çağrı", "görüşürüz")]


async def test_import_flow_off_by_default_zip_and_reimport(make, tmp_path, net):
    app = await make()
    c, b = app.commands, io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("_chat.txt", WA); z.writestr("../../kotu.txt.exe", "x")
    data = {"kind": "whatsapp", "name": "s.zip", "data": base64.b64encode(b.getvalue()).decode()}
    with pytest.raises(ValueError, match="kapalı"):
        await c["exports.load"](data)
    await c["exports.enable"]({"kind": "whatsapp", "on": True})
    for _ in range(2):
        r = await c["exports.load"](data)
        await c["exports.finish"]({"token": r["token"], "me": "Berk"})
    card = app.people.cards["whatsapp:ayse yilmaz"]
    assert r["people"] == ["Berk", "Ayşe Yılmaz"] and card["count"] == 1 and card["reply"] == [600] and "whatsapp:berk" not in app.people.cards
    assert not any("iyiyim" in p.read_text(errors="ignore") for p in (tmp_path / "data").glob("*.json*")) and not net.cloud


async def test_drafts_open_only_after_approval(make):
    app = await make()
    app.exports.enable("whatsapp", True)
    asked, op = answer(app, "deny", "yes"), app.commands["exports.open"]
    d = {"kind": "whatsapp", "text": "geliyorum & görüşürüz", "user": "+90 555 111 22 33"}
    assert await op(d) is None and asked[0]["preview"] == d["text"]
    assert await op(d) == "https://wa.me/905551112233?text=geliyorum%20%26%20g%C3%B6r%C3%BC%C5%9F%C3%BCr%C3%BCz"
    with pytest.raises(ValueError):
        X.link("instagram", "x", "a/../b")


# ---- PC ----
async def test_command_runs_only_after_approval_without_keys(make, tmp_path, monkeypatch):
    app = await make()
    monkeypatch.setenv("GROQ_API_KEY", "sizmamali"); monkeypatch.setenv("BENIM_TOKEN", "sizmamali")
    py = f'"{sys.executable}" -c "import os;print(sorted(k for k,v in os.environ.items() if v==\'sizmamali\'), 6*7)"'
    asked = answer(app, "deny", "yes")
    assert "İzin verilmedi" in (await say(app, f"komut: {py}"))["text"]
    t = (await say(app, f"komut: {py}"))["text"]
    assert "[] 42" in t and "Çıkış kodu 0" in t and py in asked[0]["detail"]
    assert set(app.archive.messages(app.assistant.session)[-1]["classes"].split(",")) == {"screen"}


def test_app_lookup_never_passes_free_text():
    known = {"Spotify": "/s", "Spotify Kaldır": "/k", "Visual Studio Code": "/v"}
    assert pc.find_app("spotify", known) == ("Spotify", "/s") and pc.find_app("studio", known)[1] == "/v"
    for bad in ("; rm -rf /", "x", "calc & del"):
        with pytest.raises(pc.ToolError):
            pc.find_app(bad, known)


async def test_status(make):
    t = (await say(await make(), "bilgisayar nasıl"))["text"]
    assert re.search(r"disk %\d+", t)


async def test_status_survives_unreadable_sensors(make, monkeypatch):
    def broken(*a, **k):
        raise OSError("okunamıyor")
    monkeypatch.setattr(pc.shutil, "disk_usage", broken)
    monkeypatch.setattr("psutil.cpu_percent", broken)
    assert "bellek %" in (await say(await make(), "bilgisayar nasıl"))["text"]
