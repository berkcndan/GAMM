import pytest

from conftest import answer, say
from gamm.bridges import muzik, tarayici


@pytest.fixture
async def chat(make):
    app = await make()
    app.gate.set_lock(True)
    app.accounts.chats["whatsapp"] = [{"name": "Ece Kaya", "unread": 0}, {"name": "Annem", "unread": 0}, {"name": "Ahmet Abi", "unread": 0}]
    app.sent = []

    async def deliver(*a):
        app.sent.append(a)
        return a[1]
    app.accounts.deliver = deliver
    return app


@pytest.mark.parametrize("t,who,text", [("Ece'ye naber yaz", "Ece", "naber"), ("ece'ye mesaj at naber nasılsın", "ece", "naber nasılsın"), ("whatsapp'tan Ece'ye geliyorum de", "Ece", "geliyorum"), ("anneme yoldayım yaz", "annem", "yoldayım"),
                                        ("Ahmet abiye yaz geliyorum", "Ahmet abi", "geliyorum"), ("Ece'ye yaz: naber", "Ece", "naber"), ("anneme mesaj gönder yoldayım", "annem", "yoldayım")])
async def test_spoken_commands_send_after_approval(chat, t, who, text):
    asked = answer(chat, "deny", "yes")
    await say(chat, t)
    assert not chat.sent and text in str(asked[0])
    await say(chat, t)
    assert chat.sent == [("whatsapp", who, text)]


async def test_asks_what_to_write(chat):
    answer(chat, "yes")
    assert "ne yazayım" in (await say(chat, "Ece'ye mesaj at"))["text"]
    await say(chat, "akşam geç geleceğim")
    assert chat.sent == [("whatsapp", "Ece", "akşam geç geleceğim")]
    await say(chat, "Ece'ye mesaj at")
    await say(chat, "vazgeç")
    await say(chat, "hava güzel bugün")
    assert len(chat.sent) == 1


@pytest.mark.parametrize("t", ["bana bir şiir yaz", "köşeye saati yaz", "Ece'ye bir şiir yaz", "defterime süt yaz", "patrona istifa mektubu yaz", "nereye gitsek de eğlensek", "kendime not yaz süt"])
async def test_other_sentences_are_not_messages(chat, t):
    hit = chat.tools.match(t)
    assert not hit or hit[0].name != "sohbete_gonder"


async def test_music_plays_and_says_so_only_when_seen(chat, monkeypatch):
    got, seen = [], [True]
    monkeypatch.setattr(muzik.sys, "platform", "win32")
    monkeypatch.setattr(muzik, "launch", got.append)
    monkeypatch.setattr(muzik, "start", lambda q: (got.append(q), seen[0])[1])
    assert "açtım" in (await say(chat, "spotify aç"))["text"]
    assert "çalıyor" in (await say(chat, "spotifydan rahatlatıcı birşeyler aç"))["text"]
    seen[0] = False
    assert "göremedim" in (await say(chat, "sezen aksu çal"))["text"]
    await say(chat, "Spotify'dan bana rahatlatıcı bir şeyler çal")
    assert got == ["spotify:", "rahatlatıcı müzik", "sezen aksu", "rahatlatıcı müzik"]
    assert chat.tools.match("müziği durdur")[0].name == chat.tools.match("sonraki şarkı")[0].name == "ses_ve_medya"


def test_right_play_button(monkeypatch):
    b = lambda i, n, x, y: {"id": i, "name": n, "x": x, "y": y}
    v = {"title": "Spotify Free", "w": 1280, "h": 800, "buttons": [b("cubuk", "Çal", 640, 745), b("kitaplik", "Çal Eski Liste", 90, 300), b("liste", "Playlist oluştur", 500, 90), b("dur", "Duraklat", 500, 200), b("ikinci", "Çal Başka", 900, 260), b("ilk", "Rahatlatıcı Müzik çal", 420, 330)]}
    assert muzik.choose(v, "rahatlatıcı müzik") == "ilk" and muzik.choose(v, "tarkan") == "ikinci" and muzik.choose({}, "x") == ""
    pressed, titles = [], iter(["Eski - Şarkı", "Eski - Şarkı", "Yeni - Şarkı"])
    monkeypatch.setattr(muzik, "launch", lambda u: None)
    monkeypatch.setattr(muzik.time, "sleep", lambda s: None)
    monkeypatch.setattr(muzik, "ask", lambda s, button="": pressed.append(button) or {} if button else v if s == muzik._LIST else {"title": next(titles)})
    assert muzik.start("rahatlatıcı müzik") and pressed == ["ilk"]


@pytest.mark.parametrize("t,browser,url", [("operadan youtube aç", "opera", "https://www.youtube.com"), ("Opera'dan ekşi sözlük aç", "opera", "https://eksisozluk.com"), ("chrome'da hava durumu aç", "chrome", "https://www.google.com/search?q=hava%20durumu"),
                                           ("opera gx'ten hurriyet.com.tr aç", "opera gx", "https://hurriyet.com.tr"), ("youtube aç", "", "https://www.youtube.com"), ("YouTube'u aç", "", "https://www.youtube.com"), ("operadan youtube sitesini aç", "opera", "https://www.youtube.com")])
async def test_sites_open_in_the_named_browser(chat, monkeypatch, t, browser, url):
    got = []
    monkeypatch.setattr(tarayici, "show", lambda u, b: (got.append((b, u)), "Orada")[1])
    await say(chat, t)
    assert got == [(browser, url)]


async def test_site_edges(chat, monkeypatch):
    ran = []
    monkeypatch.setattr(tarayici, "browsers", lambda: {"Opera Stable": r"C:\\o\\opera.exe", "Google Chrome": "chrome.exe"})
    monkeypatch.setattr(tarayici.subprocess, "Popen", lambda a, **k: ran.append(a))
    assert "Hangi siteyi" in (await say(chat, "operadan bir site aç"))["text"]
    assert "bulamadım" in (await say(chat, "firefox'tan youtube aç"))["text"]
    await say(chat, "operadan --kotu-secenek aç")
    assert ran == [[r"C:\\o\\opera.exe", "https://www.google.com/search?q=--kotu-secenek"]]
    for t in ("operayı aç", "not defterini aç", "ışığı aç", "sesi aç"):
        hit = chat.tools.match(t)
        assert not hit or hit[0].name != "site_ac", t
    assert all(tarayici.address(x).startswith("https://") for x in ("javascript:alert(1)", "file:///c:/x", "http://a.com/b"))
