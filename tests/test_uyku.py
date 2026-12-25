import time

import pytest

from conftest import say
from gamm import __version__
from gamm.bridges import uyku


@pytest.fixture
async def night(make):
    app = await make()
    u = app.updater
    app.v = {"new": "99.0.0", "notes": ["Yeni özellik"], "edited": False, "full": None, "installed": True}
    app.ran = []

    async def check(*_):
        return app.v

    async def apply():
        app.ran.append(app.v["new"])
        u._set("yeniden")
    u.check, u.apply, u.view = check, apply, lambda: app.v
    app.commands["update.check"] = check
    app.spawn = lambda c: c.close()
    return app


async def test_nothing_is_installed_unless_asleep(night):
    await night.sleep.step()
    assert not night.ran
    assert "İyi uykular" in (await say(night, "ben uyuyorum"))["text"]
    await night.sleep.step()
    await night.sleep.step()
    assert night.ran == ["99.0.0"]                                # aynı sürüm ikinci kez denenmez


async def test_morning_report_survives_the_restart(night, monkeypatch):
    await say(night, "uyuyorum")
    await night.sleep.step()
    again = uyku.Sleep(night)                                    # yeniden açılış
    assert again.on
    monkeypatch.setattr(uyku, "__version__", "99.0.0")
    assert __version__ in again.report() and "Yeni özellik" in again.report()
    assert "güncelledim" in (await say(night, "günaydın"))["text"] and not night.sleep.on
    night.v["new"] = "99.0.1"
    await night.sleep.step()
    assert night.ran == ["99.0.0"]


async def test_own_patches_are_kept_and_sleep_ends(night):
    night.v["edited"] = True
    await say(night, "ben yatıyorum")
    await night.sleep.step()
    assert not night.ran and "yaman" in night.sleep.report()
    night.sleep.save(since=time.time() - uyku.LONGEST - 1)
    assert not night.sleep.on
    assert night.tools.match("uyuyor musun") is None and night.tools.match("günaydın annemlere yaz") is None
