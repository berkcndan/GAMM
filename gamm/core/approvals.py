"""Kullanıcı onayı bekleyen işler. Cevap gelmezse sonuç her zaman 'deny'."""
from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass, field

from .bus import Bus
from .text import fold

# Sesli karar yalnızca görüşmede ve cümlenin tamamı buysa geçer; lafın içinde geçen "evet" onay sayılmaz.
_ADD = r"(?:lutfen|efendim|gamm|tabii|tabi|canim|abi|kanka)"
YES = re.compile(rf"(?:{_ADD} )*(?:evet|onayliyorum|onayla|kabul(?: ediyorum)?|izin (?:ver|veriyorum)|gonder|olur|tamam|yap|sil)(?: (?:evet|onayliyorum|onayla|gonder|olur|tamam|yap|sil|gitsin|{_ADD}))*")
NO = re.compile(rf"(?:{_ADD} )*(?:hayir|olmaz|yok|iptal(?: et)?|vazgec(?:tim)?|onaylama|onaylamiyorum|istemiyorum|gerek yok|yapma|gonderme|silme|bosver|bos ver|dur)(?: (?:hayir|istemiyorum|yapma|gonderme|silme|vazgectim|kalsin|{_ADD}))*")
_WORDS = ("onayliyorum", "onaylayin", "onayla", "gonder")


def _near(a: str, b: str) -> bool:
    """En çok bir harf farkı: ses tanıma "anaylıyorum" yazabiliyor."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]


def verdict(heard: str) -> bool | None:
    """Söylenen açık bir onay mı (True), ret mi (False), belirsiz mi (None)? Ret her zaman önce bakılır."""
    said = re.findall(r"\w+", fold(heard))
    if not said or NO.fullmatch(" ".join(said)) or any(re.match(r"(?:onaylam|gonderme|silme|yapma|istemi|vazgec)", w) for w in said):
        return False if said else None
    fixed = [next((g for g in _WORDS if _near(w, g)), w) for w in said]
    return True if YES.fullmatch(" ".join("onayla" if w == "onaylayin" else w for w in fixed)) else None


READ = 600                                                       # bundan uzun metin kulaktan onaylanmaz, ekranda okunup basılır


def speech(d: dict) -> str:
    """Telefonda okunacak soru. Gönderilecek mesaj eksiksiz okunur: duymadığın metni onaylamazsın."""
    flat = lambda t: " ".join(re.sub(r"[•*_#]+", " ", t).split())
    text = f"{flat(d['title']).rstrip('.?!')}. {flat(d['detail'])[:READ]}"
    if d["kind"] == "send":
        text += f". Mesaj şöyle: {flat(d['preview'])}"
    return text.rstrip(".") + "."


@dataclass
class Answer:
    choice: str
    extra: list[str] = field(default_factory=list)


class Approvals:
    def __init__(self, bus: Bus, timeout: float = 90):
        self.bus, self.timeout = bus, timeout
        self.remote = lambda: False                             # kullanıcı şu an telefonda mı? (hatirlat.py bağlar)
        self._open: dict[str, tuple[asyncio.Future, dict]] = {}

    async def ask(self, title: str, detail: str, options: list[tuple[str, str]], *,
                  extras: list[dict] | None = None, preview: str = "", image: str = "", kind: str = "action", spoken: bool = True) -> Answer:
        """options: (seçim, etiket). extras: isteğe bağlı kutucuklar, varsayılan işaretsiz."""
        aid = uuid.uuid4().hex
        fut: asyncio.Future[Answer] = asyncio.get_running_loop().create_future()
        wait = max(self.timeout, 180.0) if self.remote() else self.timeout      # telefonda okunması ve cevaplanması zaman alır
        data = {"kind": kind, "title": title, "detail": detail, "preview": preview, "image": image, "extras": extras or [],
                "options": [{"id": i, "label": l} for i, l in options], "timeout": wait}
        data |= {"spoken": spoken and kind != "diff" and not image and len(detail) + (len(preview) if kind == "send" else 0) <= READ, "speech": speech(data)}
        self._open[aid] = (fut, data)
        self.bus.publish("approval.request", data, src="approvals", id=aid)
        ans = Answer("deny")
        try:
            ans = await asyncio.wait_for(fut, wait)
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

    def by_voice(self, heard: str) -> bool:
        """Görüşmede söylenen söz bekleyen onayın cevabı mı? True: söz burada bitti, sohbete gitmez."""
        aid, (fut, d) = next(((i, x) for i, x in self._open.items() if not x[0].done()), (None, (None, None)))
        if aid is None:
            return False
        say = verdict(heard)
        if say is False:
            return self.answer(aid, "deny")
        if say and d["spoken"]:
            ids = [o["id"] for o in d["options"]]
            return self.answer(aid, next((c for c in ("yes", "session", "once") if c in ids), "deny"))
        d["unclear"] = d.get("unclear", 0) + 1
        if d["unclear"] > 3 and not say:         # başka bir şey konuşmak istiyor: yeni söz eskisini iptal eder
            return False
        self.bus.publish("approval.unclear", {"id": aid, "text": "Anlayamadım. Evet onaylıyorum ya da hayır istemiyorum deyin." if d["spoken"] else "Bunun için telefondaki onay düğmesine basmanız gerekiyor. İstemiyorsanız hayır deyin."}, src="approvals")
        return True

    def pending(self) -> list[dict]:
        """Sayfa yenilenirse bekleyen onaylar kaybolmasın."""
        return [{"id": i, **d} for i, (f, d) in self._open.items() if not f.done()]
