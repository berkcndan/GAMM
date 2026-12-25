"""WhatsApp ve Instagram köprüleri. Bilinçli olarak OTOMASYONSUZ: hesaba giriş yapılmaz, sayfa kazınmaz, ban riski doğmaz.

Okuma: uygulamaların resmî "sohbeti dışa aktar" dosyası. Yazma: taslak + uygulamayı açan resmî bağlantı; göndere sen basarsın.
İkisi ayrı ayrı açılıp kapanır, varsayılan kapalıdır. Dosyadaki metinler diske yazılmaz.
"""
from __future__ import annotations

import base64
import io
import json
import re
import uuid
import zipfile
from datetime import datetime
from urllib.parse import quote

from ..core.store import read_json, write_json
from ..core.text import fold
from ..memory.karakter import study
from .common import draft, summarize

LABEL = {"whatsapp": "WhatsApp", "instagram": "Instagram"}
_LINE = re.compile(r"^\[?(\d{1,2})([./-])(\d{1,2})[./-](\d{2,4}),?\s+(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s*([AaPp]\.?[Mm]\.?)?\]?\s*(?:-\s+)?([^:]{1,60}):\s(.*)$")
_HEAD = re.compile(r"^\[?\d{1,2}[./-]\d{1,2}[./-]\d{2,4},?\s+\d{1,2}[:.]\d{2}")
MAX = 60 << 20


def parse_whatsapp(text: str) -> list[tuple[float, str, str]]:
    lines = re.sub("[\u200e\u200f\u202a-\u202e\ufeff]", "", text).replace("\u202f", " ").replace("\xa0", " ").splitlines()
    rows = [(m, l) if (m := _LINE.match(l)) else (None, l) for l in lines]
    # 13'ten büyük ikinci sayı varsa tarih ay/gün sırasındadır (ABD biçimi)
    us = any(m and int(m[3]) > 12 for m, _ in rows)
    out: list[list] = []
    for m, l in rows:
        if m:
            day, month = (int(m[3]), int(m[1])) if us else (int(m[1]), int(m[3]))
            y, h = int(m[4]) + (2000 if len(m[4]) == 2 else 0), int(m[5])
            if m[8]:
                h = h % 12 + (12 if m[8][0] in "pP" else 0)
            try:
                ts = datetime(y, month, day, h, int(m[6]), int(m[7] or 0)).timestamp()
            except (ValueError, OverflowError, OSError):
                continue
            out.append([ts, m[9].strip(), m[10]])
        elif out and not _HEAD.match(l):                      # çok satırlı mesajın devamı; sistem satırları atlanır
            out[-1][2] += "\n" + l
    return [tuple(x) for x in out]


def _fix(s: str) -> str:
    """Instagram dışa aktarımı UTF-8'i Latin-1 diye yazar: 'Ã§' -> 'ç'."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def parse_instagram(raw: str) -> list[tuple[float, str, str]]:
    d = json.loads(raw)
    out = [(m["timestamp_ms"] / 1000, _fix(str(m["sender_name"])), _fix(str(m["content"])))
           for m in (d.get("messages") or [] if isinstance(d, dict) else []) if isinstance(m, dict) and m.get("content") and m.get("sender_name") and m.get("timestamp_ms")]
    return sorted(out)


def unpack(kind: str, name: str, raw: bytes) -> list[str]:
    if not raw.startswith(b"PK"):
        return [raw.decode("utf-8", "replace")]
    want = re.compile(r"\.txt$" if kind == "whatsapp" else r"message_\d+\.json$", re.I)
    out, size = [], 0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for i in z.infolist():
            if want.search(i.filename):
                size += i.file_size
                if size > MAX or len(out) > 300:
                    raise ValueError("Arşiv çok büyük; tek sohbeti dışa aktar.")
                out.append(z.read(i).decode("utf-8", "replace"))
    return out


class Exports:
    def __init__(self, app):
        self.app, self._path = app, app.cfg.data / "bridges.json"
        raw = read_json(self._path, {})
        self.on = {k: isinstance(raw, dict) and raw.get(k) is True for k in LABEL}
        self.pending: dict[str, tuple[str, str, list]] = {}
        self.chats: dict[str, dict] = {}                       # yalnızca bellekte

    def need(self, kind: str) -> str:
        if kind not in LABEL:
            raise ValueError("bilinmeyen köprü")
        if not self.on[kind]:
            raise ValueError(f"{LABEL[kind]} köprüsü kapalı.")
        return kind

    def enable(self, kind: str, on: bool) -> None:
        if kind not in LABEL:
            raise ValueError("bilinmeyen köprü")
        self.on[kind] = on
        if not on:
            self.chats = {k: c for k, c in self.chats.items() if c["kind"] != kind}
        write_json(self._path, self.on)
        self.app.bus.publish("bridge.status", {"bridge": kind, "state": "on" if on else "off"}, src="exports")

    def load(self, kind: str, name: str, raw: bytes) -> dict:
        self.need(kind)
        try:
            msgs = sorted(m for t in unpack(kind, name, raw) for m in (parse_whatsapp(t) if kind == "whatsapp" else parse_instagram(t)))
        except (zipfile.BadZipFile, json.JSONDecodeError, KeyError, TypeError):
            msgs = []
        if not msgs:
            raise ValueError(f"Bu dosyada {LABEL[kind]} mesajı bulamadım. Uygulamadaki “sohbeti dışa aktar” dosyasını seç" + (" (Instagram için JSON biçimi)." if kind == "instagram" else "."))
        token, who = uuid.uuid4().hex, list(dict.fromkeys(m[1] for m in msgs))
        self.pending = {token: (kind, name, msgs)}
        me = next((w for w in who if self.app.profile.name and fold(self.app.profile.name) in fold(w)), "")
        return {"token": token, "count": len(msgs), "people": who[:60], "me": me}

    def finish(self, token: str, me: str) -> dict:
        kind, name, msgs = self.pending.pop(token)
        others = list(dict.fromkeys(m[1] for m in msgs if m[1] != me))
        ppl = getattr(self.app, "people", None)
        if ppl:
            for w in others:                                    # aynı dosya yeniden yüklenirse sayılar ikiye katlanmasın
                k = f"{kind}:{fold(w)}"
                old = ppl.cards.pop(k, None)
                for ts, who, text in msgs:
                    if who == w:
                        ppl.add(kind, fold(w), w, text, ts, save=False)
                if old:
                    ppl.cards[k].update(note=old["note"], place=old["place"])
            waiting = None
            for ts, who, _ in msgs:                             # benim mesajımdan ilk cevaba geçen süre
                if who == me:
                    waiting = waiting or ts
                elif waiting:
                    if ts - waiting < 172800:
                        ppl.reply(f"{kind}:{fold(who)}", ts - waiting)
                    waiting = None
            ppl.save()
        self.chats[token] = {"kind": kind, "name": ", ".join(others[:3]) or name, "count": len(msgs), "msgs": [("Ben" if w == me else w, t, ts) for ts, w, t in msgs[-220:]], "text": "\n".join(f"{'Ben' if w == me else w}: {t}" for _, w, t in msgs[-200:])}
        return {"id": token, "name": self.chats[token]["name"], "people": len(others)}


def link(kind: str, text: str, user: str) -> str:
    if kind == "whatsapp":
        num = re.sub(r"\D", "", user)
        return f"https://wa.me/{num}?text={quote(text)}"
    if user and not re.fullmatch(r"[\w.]{1,30}", user):
        raise ValueError("Kullanıcı adı geçersiz.")
    return f"https://ig.me/m/{user}" if user else "https://www.instagram.com/direct/inbox/"


def register(app) -> None:
    x = app.exports = Exports(app)

    async def view(d):
        return {"on": x.on, "chats": [{"id": k, "kind": c["kind"], "name": c["name"], "count": c["count"]} for k, c in x.chats.items()]}

    async def enable(d):
        x.enable(str(d["kind"]), bool(d["on"]))

    async def load(d):
        if not await app.perms.allow("msg.read", "user", "Dışa aktarılmış sohbet okunacak."):
            raise ValueError("Mesaj okuma izni kapalı.")
        raw = base64.b64decode(str(d["data"]), validate=True)
        return x.load(str(d["kind"]), str(d.get("name", ""))[:100], raw)

    async def finish(d):
        return x.finish(str(d["token"]), str(d["me"]))

    async def summ(d):
        c = x.chats[str(d["id"])]
        return await summarize(app, c["text"], LABEL[x.need(c["kind"])])

    async def study_(d):
        c = x.chats[str(d["id"])]
        return await study(app, x.need(c["kind"]), c["msgs"], str(d.get("who", "")))

    async def write(d):
        c = x.chats[str(d["id"])]
        x.need(c["kind"])
        return await draft(app, c["text"], str(d.get("ask", "")))

    async def open_(d):
        kind, text = x.need(str(d["kind"])), str(d["text"]).strip()[:4000]
        url = link(kind, text, str(d.get("user", "")).strip().lstrip("@"))
        how = "Taslak WhatsApp'ta açılır" if kind == "whatsapp" else "Taslak panoya kopyalanır ve Instagram açılır"
        return url if await app.perms.allow("msg.send", "user", f"{how}. Göndermek için orada yine senin basman gerekir.", preview=text, kind="send") else None
    for n, f in (("view", view), ("enable", enable), ("load", load), ("finish", finish), ("summary", summ), ("draft", write), ("study", study_), ("open", open_)):
        app.command(f"exports.{n}", f)
