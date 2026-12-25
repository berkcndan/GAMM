"""Hafıza bakıcısı: profil süzme + eski sohbet özetleme. Özet için YALNIZCA yerel model kullanılır."""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from .archive import Archive
from .profile import Profile

log = logging.getLogger("gamm.keeper")


def extractive(msgs: list[dict]) -> str:
    """Yerel model yoksa: kullanıcının en bilgi yüklü üç cümlesi."""
    u = [" ".join(m["text"].split()) for m in msgs if m["role"] == "user"]
    top = sorted(sorted(range(len(u)), key=lambda i: -len(set(u[i].lower().split())))[:3])
    return " · ".join(u[i][:160] for i in top)


class Keeper:
    def __init__(self, archive: Archive, profile: Profile, local_llm: Callable[[str], Awaitable[str | None]]):
        self.archive, self.profile, self.llm = archive, profile, local_llm

    async def once(self) -> dict:
        gone, done = self.profile.sweep(), 0
        for sid in self.archive.stale_sessions():
            msgs = self.archive.messages(sid, 80)
            body = "\n".join(f"{m['role']}: {m['text'][:500]}" for m in msgs)
            text = await self.llm("Bu sohbeti en fazla üç kısa Türkçe cümleyle özetle; kararları ve isimleri koru:\n\n" + body)
            self.archive.set_summary(sid, (text or extractive(msgs)).strip() or "(boş)")
            done += 1
        return {"filtered": gone, "summarized": done}

    async def run(self, every: float = 3600) -> None:
        while True:
            try:
                await self.once()
            except Exception:
                log.exception("bakım turu başarısız")
            await asyncio.sleep(every)
