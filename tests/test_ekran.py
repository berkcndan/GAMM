import pytest

from conftest import answer, say
from gamm.bridges import ekran, tarayici

I = lambda id, name, kind="Button", url="", y=0: {"id": id, "name": name, "kind": kind, "url": url, "x": 5, "y": y}
YT = [I("1", "YouTube Ana Sayfa", "Hyperlink", "https://www.youtube.com/"), I("2", "Ara"), I("3", "Barış Manço - Gülpembe 4 dakika", "Hyperlink", "https://www.youtube.com/watch?v=a&pp=1", 90), I("3b", "Barış Manço - Gülpembe", "Hyperlink", "https://www.youtube.com/watch?v=a", 95),
      I("4", "Barış Manço - Dağlar Dağlar", "Hyperlink", "https://www.youtube.com/watch?v=b", 200), I("5", "Abone ol"), I("6", "Ayarlar"), I("7", "Şimdi satın al"), I("8", "Abone ol düğmesinin yanında uzun bir açıklama yazısı", "Text")]


class Fake:
    def __init__(self):
        self.log, self.title = [], "barış manço - YouTube - Opera"

    def target(self):
        return 7, self.title

    def items(self, h):
        return YT

    def press(self, h, i):
        self.log.append(i["id"])
        return True

    def click(self, x=None, y=None, times=1):
        self.log.append(("fare", times))

    def keys(self, h, n):
        self.log.append(n)


@pytest.mark.parametrize("said,id", [("abone ol", "5"), ("ayarlara", "6"), ("Ayarlar", "6"), ("ilk videoya", "3"), ("ikinci video", "4"), ("son videoya", "4"), ("abone ol düğmesine", "5"), ("dağlar dağlar", "4"), ("satın al", "7"), ("beşinci video", None), ("uçan halı", None), ("abone olma", None)])
def test_what_you_name_is_what_gets_clicked(said, id):
    hit = ekran.choose(YT, said)
    assert (hit["id"] if hit else None) == id


@pytest.fixture
async def scr(make, monkeypatch):
    app = await make()
    app.screen, app.opened = Fake(), []
    monkeypatch.setattr(ekran.time, "sleep", lambda s: None)
    monkeypatch.setattr(tarayici, "show", lambda u, b: app.opened.append((u, b)))
    return app


async def test_spoken_clicks(scr):
    for t, want in (("abone ol'a tıkla", "5"), ("Ayarlar'a tıkla", "6"), ("abone ol butonuna bas", "5"), ("ikinci videoya tıkla", "4"), ("tıkla", ("fare", 1)), ("çift tıkla", ("fare", 2)), ("aşağı kaydır", "asagi"), ("geri dön", "geri"), ("sekmeyi kapat", "sekme_kapat")):
        await say(scr, t)
        assert scr.screen.log[-1] == want, t
    n = len(scr.screen.log)
    assert "göremedim" in (await say(scr, "uçan halıya tıkla"))["text"] and len(scr.screen.log) == n


async def test_buying_always_asks(scr):
    asked = answer(scr, "deny", "yes")
    await say(scr, "satın al'a tıkla")
    assert not scr.screen.log and "satın al" in str(asked[0])
    await say(scr, "satın al'a tıkla")
    assert scr.screen.log == ["7"]
    for name in ("Gönder", "Hesabı sil", "Send", "Siparişi onayla", "Kabul et", "Sepete ekle", "Ödemeye geç"):
        assert ekran.RISK.search(ekran.fold(name)), name
    for name in ("Abone ol", "Ayarlar", "Oynat", "Sonraki", "Silikon Vadisi belgeseli"):
        assert not ekran.RISK.search(ekran.fold(name)), name


async def test_video_opens_and_starts(scr):
    assert "Gülpembe" in (await say(scr, "operadan barış manço gülpembe videosunu aç"))["text"]
    assert scr.opened == [("https://www.youtube.com/results?search_query=bar%C4%B1%C5%9F%20man%C3%A7o%20g%C3%BClpembe", "opera")] and scr.screen.log == ["3"]
    scr.screen.title = "Not Defteri"
    monotonic = iter(range(0, 1000, 5))
    ekran.time.monotonic, old = (lambda: next(monotonic)), ekran.time.monotonic
    try:
        assert "kendim basamadım" in (await say(scr, "tarkan videosunu aç"))["text"]
    finally:
        ekran.time.monotonic = old


async def test_game_quests_get_a_guide_not_a_bot(scr):
    r = (await say(scr, "minecraft'ta ejderha görevini yap"))["text"]
    assert "yerine oynamam" in r and "minecraft%20ejderha" in scr.opened[0][0]


async def test_model_cannot_click(scr):
    assert not [t.name for t in scr.tools.pick("abone ol'a tıkla videosunu aç") if t.name in ("tikla", "video_ac", "ekran_hareket", "gorev_rehberi")]
    assert "yok" in (await scr.tools.call("tikla", {"ne": "Abone ol"}, "assistant"))[0]
