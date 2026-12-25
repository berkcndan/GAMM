"""Uyku kipi: "ben uyuyorum" dersen GAMM gece çıkan yeni sürümü kendisi kurar, "günaydın" deyince ne değiştiğini söyler.

Uyuyorum demek, o gece için kurma onayıdır; sabah ya da en çok 14 saat sonra biter. Paket yine özetiyle doğrulanır, ayrı klasörde
denenir ve açılmazsa geri alınır (guncelle.py). Kendi yamanı uyguladıysan üzerine yazmaz; başarısız olan sürümü yeniden denemez.
"""
from __future__ import annotations

import asyncio
import time

from .. import __version__
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.tools import Tool

LONGEST, EVERY = 14 * 3600, 15 * 60


class Sleep:
    def __init__(self, app):
        self.app, self.path = app, app.cfg.data / "uyku.json"
        d = read_json(self.path, {}, use_backup=False)
        self.d = d if isinstance(d, dict) else {}

    @property
    def on(self) -> bool:
        return bool(self.d.get("since")) and 0 <= time.time() - self.d["since"] < LONGEST

    def save(self, **k) -> None:
        self.d = {**self.d, **k}
        write_json(self.path, self.d)

    async def step(self) -> None:
        if not self.on:
            return
        u = self.app.updater
        try:
            await u.check()
        except (ValueError, KeyError, TypeError, PrivacyBlocked):
            return                                               # ağ yoksa sonra yeniden bakar
        v = u.view()
        if not v["new"] or v["new"] in self.d.get("tried", []):
            return
        why = "bilgisayarında kendi yaman uygulanmış; üzerine yazmadım" if v["edited"] else "tam kurulum istiyor" if v["full"] else "" if v["installed"] else "bu kopya kurulu uygulama değil"
        self.save(tried=[*self.d.get("tried", []), v["new"]][-20:], last={"to": v["new"], "why": why}, notes_for=v["new"], notes=v["notes"])
        if why:
            return
        try:
            await u.apply()                                      # başarılıysa GAMM yeniden açılır; uyku kaydı diskte durur
        except (ValueError, PrivacyBlocked) as e:
            self.save(last={"to": v["new"], "why": str(e)[:200]})

    async def loop(self) -> None:
        await asyncio.sleep(20)
        while True:
            await self.step()
            await asyncio.sleep(EVERY)

    def report(self) -> str:
        was, last = self.d.get("from"), self.d.get("last") or {}
        if was and was != __version__:
            notes = self.d.get("notes_for") == __version__ and self.d.get("notes") or []
            return f"Sen uyurken kendimi {was} sürümünden {__version__} sürümüne güncelledim." + (" Yenilikler: " + "; ".join(notes[:4]) + "." if notes else "")
        if last.get("why"):
            return f"{last['to']} sürümü çıktı ama kurmadım: {last['why']}."
        return "Gece yeni sürüm çıkmadı."


def register(app) -> None:
    s = app.sleep = Sleep(app)

    async def boot():
        app.spawn(s.loop())
    app.starts.append(boot)

    async def night() -> str:
        try:
            await app.commands["update.check"]({})
        except ValueError as e:
            return f"İyi uykular. Bu gece kendimi güncelleyemem: {e}"
        s.save(since=time.time(), last=None, tried=[], **{"from": __version__})
        app.spawn(s.step())
        return "İyi uykular efendim. Gece yeni sürüm çıkarsa kendim kurarım; bilgisayarın açık kalsın, uykuya geçmesin."

    def morning() -> str:
        r = s.report()
        s.save(since=0)
        return f"Günaydın efendim. {r}"
    app.tools.add(Tool("uyku", "", night, None, says=((r"(?:tamam |hadi )?(?:ben )?(?:uyuyorum|yatıyorum|uyumaya gidiyorum|uyuyacağım|yatmaya gidiyorum)(?: artık| gamm| ben)?[.!]*(?:,? iyi geceler[.!]*)?", lambda m: {}),), model=False),
                  Tool("uyandim", "", morning, None, says=((r"(?:günaydın|uyandım|kalktım|ben uyandım|ben kalktım)(?: gamm)?[.!]*", lambda m: {} if s.d.get("since") else None),), model=False))
