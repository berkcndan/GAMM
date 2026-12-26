"""Hesap köprüsü gerçek bir tarayıcıyla, sitelerin yapı taklidi üzerinde. Tarayıcı ya da playwright yoksa atlanır."""
import asyncio
import json
import os
import shutil
from pathlib import Path

import pytest

from conftest import answer, say
from gamm.bridges.hesap import pick, tidy, when
from gamm.memory import karakter as K

HERE = Path(__file__).parent / "ornek"
BROWSER = os.environ.get("GAMM_TARAYICI") or next((p for p in ("/opt/pw-browsers/chromium", shutil.which("google-chrome"), shutil.which("chromium")) if p and Path(p).exists()), "")


@pytest.fixture
async def linked(make, net):
    pytest.importorskip("playwright")
    if not BROWSER:
        pytest.skip("tarayıcı yok")
    app = await make(GAMM_TARAYICI=BROWSER, GAMM_TARAYICI_GIZLI="1")
    app.outside = []

    async def fake(ctx):                                        # internet yok: iki site yerel dosyadan
        async def serve(route):
            host = route.request.url.split("/")[2]
            f = {"web.whatsapp.com": "whatsapp.html", "www.instagram.com": "instagram.html"}.get(host)
            if not f:
                app.outside.append(route.request.url)
                return await route.abort()
            await route.fulfill(path=HERE / f, content_type="text/html; charset=utf-8")
        await ctx.route("**/*", serve)
    app.accounts.prepare, app.accounts.pace = fake, .15
    for s in app.starts:
        await s()
    return app


async def until(fn, s=12):
    for _ in range(int(s / .05)):
        if fn():
            return
        await asyncio.sleep(.05)
    raise AssertionError("beklenen olmadı")


async def login(app):
    a = app.accounts
    app.gate.grant("whatsapp", {"account"}, "session")
    await a.enable("whatsapp", True)
    await until(lambda: a.state["whatsapp"] == "giris")
    await a.win["whatsapp"].page.evaluate("login()")
    await until(lambda: a.state["whatsapp"] == "hazir")
    return a


async def test_no_window_without_consent(make):
    app = await make()
    asked = answer(app, "deny")
    await app.accounts.enable("whatsapp", True)
    assert not app.accounts.win and "izin yok" in app.accounts.view()["whatsapp"]["why"] and "kısıtlanabilir" in asked[0]["detail"]
    assert "once" not in {o["id"] for o in asked[0]["options"]}


async def test_whatsapp_read_summary_and_counts(linked, net, tmp_path):
    app, a = linked, await login(linked)
    assert (await say(app, "whatsapp'ta kim yazmış"))["text"] == "WhatsApp: Ece Kaya (3), Ece Yılmaz (1) yazmış."
    assert await a.win["whatsapp"].page.evaluate("cur") is None                     # kim yazmış sorusu sohbet AÇMAZ
    with pytest.raises(ValueError, match="Birden çok"):
        await a.read("whatsapp", "Ece")
    name, msgs = await a.read("whatsapp", "ece kaya", screens=12)
    assert name == "Ece Kaya" and len(msgs) == 60 and [m["text"].split("#")[1] for m in msgs] == [str(i) for i in range(60)]
    assert [m["mine"] for m in msgs[:6]] == [False, False, True, False, False, True] and "🙂" in msgs[1]["text"] and "ALINTI" not in msgs[7]["text"]
    assert app.people.cards["whatsapp:ece kaya"]["count"] == 40
    await a.read("whatsapp", "ece kaya", screens=12)
    assert app.people.cards["whatsapp:ece kaya"]["count"] == 40                 # ikinci okuma yeniden saymaz
    asked = answer(app, "once")
    out = await app.commands["account.summary"]({"kind": "whatsapp", "chat": "Ece Kaya"})
    assert out == "groq cevabı" and "başkalarının" in asked[0]["detail"].lower() and "Ben: Kaçta geliyorsun?" in net.cloud[-1].content.decode()
    disk = "".join(p.read_text(errors="ignore") for p in (tmp_path / "data").glob("*.json*"))
    assert "sunumu bitirelim" not in disk and not app.outside


async def test_whatsapp_send_needs_exact_approval(linked, net):
    app, a = linked, await login(linked)
    page, send = a.win["whatsapp"].page, app.commands["account.send"]
    asked = answer(app, "deny", "yes", "yes", "yes")
    d = {"kind": "whatsapp", "chat": "Ece Kaya", "text": "Geliyorum\nbeş dakikaya"}
    assert await send(d) is False and await page.evaluate("sent") == []
    assert await send(d) is True and await page.evaluate("sent") == [["Ece Kaya", "Geliyorum\nbeş dakikaya"]] and asked[1]["preview"] == d["text"]
    await page.evaluate("bozuk = true; show('Aile Grubu')")                      # sayfa metni değiştirirse gönderme
    await page.evaluate("cur = null")
    with pytest.raises(ValueError, match="aynı görünmüyor"):
        await send({**d, "chat": "Aile Grubu"})
    with pytest.raises(ValueError, match="yarım kalmış"):
        await page.evaluate("bozuk = false; document.querySelector('footer [role=textbox]').textContent = 'taslağım'; show = () => {}")
        await send({**d, "chat": "Aile Grubu"})
    assert len(await page.evaluate("sent")) == 1


async def test_lock_closes_window_and_session_can_be_deleted(linked, tmp_path):
    app, a = linked, await login(linked)
    assert (a.dir / "whatsapp").exists()
    app.gate.set_lock(True)
    await until(lambda: "whatsapp" not in a.win)
    assert "izin geri" in a.why["whatsapp"]
    answer(app, "yes")
    await app.commands["account.forget"]({"kind": "whatsapp"})
    assert not (a.dir / "whatsapp").exists() and a.on["whatsapp"] is False


async def test_instagram_read_and_send(linked, net):
    app, a = linked, linked.accounts
    app.gate.grant("instagram", {"account"}, "session")
    await a.enable("instagram", True)
    await until(lambda: a.state["instagram"] == "hazir")
    assert (await say(app, "instagram mesajlarım"))["text"] == "Instagram: Selin yazmış."
    name, msgs = await a.read("instagram", "deniz")
    assert name == "deniz.k" and len(msgs) == 24 and [m["mine"] for m in msgs[:4]] == [False, False, False, True] and msgs[0]["who"] == "deniz.k"
    answer(app, "yes")
    assert (await say(app, "instagram deniz.k yaz: süper olmuş"))["text"] == "deniz.k kişisine gönderildi."
    assert await a.win["instagram"].page.evaluate("sent") == [["deniz.k", "süper olmuş"]]


async def test_what_kind_of_person(linked, net, tmp_path):
    app = linked
    await login(app)
    app.gate.grant("groq", {"chat", "contact"}, "session")
    net.reply["groq"] = json.dumps({"ozellikler": [
        {"baslik": "Sorumluluk alıyor", "aciklama": "İşi üstlenip karşısındakini rahatlatıyor", "mesajlar": [2, 7, 17]},
        {"baslik": "Uydurma", "aciklama": "dayanağı yok", "mesajlar": [3, 6]},                  # ikisi de BENİM mesajım
        {"baslik": "Depresif", "aciklama": "x", "mesajlar": [1, 2, 4]}, {"baslik": "Tek", "aciklama": "x", "mesajlar": [1]}, "bozuk"], "yaklasim": "Net saat ver."})
    t = (await say(app, "whatsapp ece kaya nasıl biri"))["text"]
    assert "Sorumluluk alıyor" in t and "3 mesaja dayanıyor" in t and "Net saat ver" in t and not any(x in t for x in ("Uydurma", "Depresif", "Tek:"))
    assert "Sorumluluk alıyor" in (await say(app, "Ece Kaya nasıl biri"))["text"]                # sonra karttan, sohbet açmadan
    assert "sunumu bitirelim" not in (tmp_path / "data/people.json").read_text()
    r = await app.commands["account.study"]({"kind": "whatsapp", "chat": "Aile Grubu"})
    assert set(r["choose"]) == {"Anne", "Abi"}
    with pytest.raises(ValueError, match="yetmez"):
        await app.commands["account.study"]({"kind": "whatsapp", "chat": "Aile Grubu", "who": "Yok"})


def test_measurements_and_time_parsing():
    day = 86400
    msgs = [("Ece" if i % 2 == 0 else "Ben", "naber?" if i % 4 == 0 else "iyi 🙂", (i // 2) * day + i % 2) for i in range(24)]
    m = " | ".join(K.measure("Ece", msgs))
    assert "%50 emojili, %50 soru" in m and "%50 kadarını" in m and "%100 oranında o başlatmış" in m
    assert when("14:27", "22.10.2026", False) == when("2:27 PM", "10/22/2026", True) and when("", "", False) is None and when("25:99", "1.1.2026", False) is None
    t = tidy([{"who": "Berk", "mine": True, "text": "a", "time": "2:27 PM", "date": "10/5/2026"}, {"who": "Berk", "mine": False, "text": "b", "time": "2:28 PM", "date": "10/5/2026"}])
    assert t[1]["mine"] and t[1]["ts"] - t[0]["ts"] == 60
    assert pick(["Ece Kaya", "Ece"], "ece") == "Ece"


async def test_instagram_whole_list_is_scanned_and_far_chat_is_found(linked, net):
    app, a = linked, linked.accounts
    app.gate.grant("instagram", {"account"}, "session")
    await a.enable("instagram", True)
    await until(lambda: a.state["instagram"] == "hazir")
    await a.win["instagram"].page.evaluate("uzat()")
    seen = await a.js("instagram", "chats")
    assert len(seen) < 12 and "Notun" not in {c["name"] for c in seen}      # site yalnızca görünen satırları çizer
    got = {c["name"]: c for c in await a.every("instagram")}
    assert len(got) == 28 and got["ecekaya_"]["unread"] == 0 and got["Ali, Veli ve 2 diğer"]["group"]      # bütün adlar kalınsa kalınlık "okunmamış" sayılmaz
    name, msgs = await a.read("instagram", "ecekaya")
    assert name == "ecekaya_" and len(msgs) == 30
