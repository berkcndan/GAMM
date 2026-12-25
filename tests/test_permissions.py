import pytest

from gamm.core.permissions import ACTIONS, LEVELS
from conftest import answer


async def test_unknown_is_denied(make):
    p = (await make()).perms
    assert p.level("format.disk") == "deny" and p.level("note.write", "hacker") == "deny"


async def test_floor_cannot_be_lowered(make):
    p = (await make()).perms
    for a, spec in ACTIONS.items():
        got = p.set(a, "allow")
        assert LEVELS.index(got) >= LEVELS.index(spec.floor)
    for a in ("msg.send", "pc.command", "self.apply", "memory.delete"):
        assert p.level(a) == "ask" and p.level(a, "remote") == "deny"


async def test_user_setting_never_loosens_others(make):
    p = (await make()).perms
    p.set("camera.open", "allow")
    assert p.level("camera.open", "assistant") == "ask" and p.level("camera.open", "remote") == "deny"
    p.set("note.write", "deny")
    assert p.level("note.write", "assistant") == "deny"


@pytest.mark.parametrize("choice,ok", [("yes", True), ("deny", False), ("saçma", False)])
async def test_ask_flow(make, choice, ok):
    app = await make()
    answer(app, choice)
    assert await app.perms.allow("msg.send", "user", "x") is ok


async def test_settings_survive_and_unbuilt_actions_hidden(make):
    app = await make()
    app.perms.set("camera.open", "deny")
    app2 = await make()
    assert app2.perms.level("camera.open") == "deny"
    app2.perms.live.discard("pc.command")
    assert "pc.command" not in {r["id"] for r in app2.perms.table()}
