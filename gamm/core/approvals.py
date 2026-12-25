"""Kullanıcı onayı bekleyen işler. Cevap gelmezse sonuç her zaman 'deny'."""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field

from .bus import Bus


@dataclass
class Answer:
    choice: str
    extra: list[str] = field(default_factory=list)


class Approvals:
    def __init__(self, bus: Bus, timeout: float = 90):
        self.bus, self.timeout = bus, timeout
        self._open: dict[str, tuple[asyncio.Future, dict]] = {}

    async def ask(self, title: str, detail: str, options: list[tuple[str, str]], *,
                  extras: list[dict] | None = None, preview: str = "", image: str = "", kind: str = "action") -> Answer:
        """options: (seçim, etiket). extras: isteğe bağlı kutucuklar, varsayılan işaretsiz."""
        aid = uuid.uuid4().hex
        fut: asyncio.Future[Answer] = asyncio.get_running_loop().create_future()
        data = {"kind": kind, "title": title, "detail": detail, "preview": preview, "image": image, "extras": extras or [],
                "options": [{"id": i, "label": l} for i, l in options], "timeout": self.timeout}
        self._open[aid] = (fut, data)
        self.bus.publish("approval.request", data, src="approvals", id=aid)
        ans = Answer("deny")
        try:
            ans = await asyncio.wait_for(fut, self.timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            self._open.pop(aid, None)
            self.bus.publish("approval.closed", {"id": aid, "choice": ans.choice}, src="approvals")
        return ans

    def answer(self, aid: str, choice: str, extra: list[str] | None = None) -> bool:
        item = self._open.get(aid)
        if not item or item[0].done():
            return False
        fut, data = item
        if choice not in {o["id"] for o in data["options"]}:
            choice = "deny"
        known = {e["id"] for e in data["extras"]}
        fut.set_result(Answer(choice, [e for e in extra or [] if e in known]))
        return True

    def pending(self) -> list[dict]:
        """Sayfa yenilenirse bekleyen onaylar kaybolmasın."""
        return [{"id": i, **d} for i, (f, d) in self._open.items() if not f.done()]
