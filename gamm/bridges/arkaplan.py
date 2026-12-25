"""Arka planda kalma ve Windows'la açılma: tercihleri masaüstü kabuğuna iletir."""
from __future__ import annotations


def register(app) -> None:
    async def push(ev=None):
        if app.egress.shell and (ev is None or ev.data.get("what") == "orb"):
            v = app.prefs.value
            await app.egress.shell.call("background", on=v["background"], login=v["login"])

    async def boot():
        app.bus.on("settings.changed", handler=push, name="arkaplan")
        if app.egress.shell:
            app.spawn(push())

    async def front(d):
        if app.egress.shell:
            await app.egress.shell.call("front")
    app.command("shell.front", front)

    async def extend(ev):                                        # GAMM konuşurken uyanıklık süresi bitmesin
        if app.wake.on and app.wake.awake and ev.data["status"] == "ok":
            app.wake.touch()

    async def watch():
        import asyncio
        while True:
            app.wake.report()                                    # süre dolunca arayüz uykuya geçişi görsün
            await asyncio.sleep(2)

    async def boot2():
        app.bus.on("chat.done", handler=extend, name="uyanik")
        app.spawn(watch())
    app.starts += [boot, boot2]
