"""profile.json: kullanıcının yaşayan profili ve hafıza çürümesi.

güç(t) = strength · 2^(−gün / half_life)

  güç ≥ 0.35   aktif   -> modele verilir
  0.12 – 0.35  solgun  -> verilmez; tekrar geçerse canlanır
  < 0.12       süzülür -> profile.json'dan çıkar, ARŞİVE yazılır (asla sessizce silinmez)

Tekrar edilen bilgi güçlenir: strength = güç + (1−güç)/2 ve yarı ömrü 1.4 kat uzar (en çok 4 kat).
Sabitlenen (pinned) kart çürümez.
"""
from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Callable

from ..core.bus import Bus
from ..core.store import read_json, write_json
from ..core.text import fold, shared, stems

DAY = 86400.0
KINDS = {"preference": ("Tercih", 180), "style": ("İletişim tarzı", 120), "dislike": ("Sevmediği", 365),
         "project": ("Aktif proje", 45), "fact": ("Bilgi", 120)}
ACTIVE, FADE = 0.35, 0.12
_POLARITY = re.compile(r"\b(sev\w*|nefret|tercih|hoslan\w*|istem\w*|isti\w*|eder\w*|ediyor\w*|etm\w*|hic|artik)\b")


def subject(text: str) -> set[str]:
    """Beğeni fiilleri çıkarılmış konu: 'kahve severim' ve 'kahve sevmem' aynı konudur."""
    return stems(_POLARITY.sub(" ", fold(text)))


def similar(a: set[str], b: set[str]) -> float:
    n = min(shared(a, b), shared(b, a))
    return n / (len(a) + len(b) - n) if a and b else 0.0


class Profile:
    def __init__(self, data: Path, bus: Bus, on_filtered: Callable[[dict, str], None] = lambda c, why: None,
                 clock=time.time):
        self._path, self.bus, self.clock, self._filtered = data / "profile.json", bus, clock, on_filtered
        raw = read_json(self._path, {})
        raw = raw if isinstance(raw, dict) else {}
        self.name: str = str(raw.get("name", ""))
        self.cards: list[dict] = [c for c in raw.get("cards", []) if isinstance(c, dict) and c.get("kind") in KINDS
                                  and {"id", "text", "strength", "half_life", "seen"} <= c.keys()]

    # ---- çürüme ----
    def power(self, c: dict) -> float:
        if c.get("pinned"):
            return 1.0
        return c["strength"] * 2 ** (-max(0.0, self.clock() - c["seen"]) / DAY / c["half_life"])

    def status(self, c: dict) -> str:
        p = self.power(c)
        return "active" if p >= ACTIVE else "faded" if p >= FADE else "gone"

    def sweep(self) -> int:
        """Süzme turu (açılışta ve günde bir)."""
        gone = [c for c in self.cards if self.status(c) == "gone"]
        for c in gone:
            self._filtered(c, "zamanla süzüldü")        # önce arşive yaz, sonra profilden çıkar
        if gone:
            self.cards = [c for c in self.cards if c not in gone]
            self._save()
        return len(gone)

    # ---- yazma ----
    def learn(self, kind: str, text: str, *, source: str = "inferred") -> dict:
        """source: 'told' (kullanıcı açıkça söyledi) | 'inferred' (sohbetten çıkarıldı; zayıf başlar, çabuk söner)."""
        text = " ".join(text.split())[:300]
        if kind not in KINDS or not text:
            raise ValueError("geçersiz kart")
        subj, now = subject(text), self.clock()
        for c in list(self.cards):
            sim = similar(subj, subject(c["text"]))
            if sim < 0.7:
                continue
            if c["kind"] == kind:
                p, base = self.power(c), KINDS[kind][1]
                c.update(strength=round(p + (1 - p) / 2, 4), half_life=min(c["half_life"] * 1.4, base * 4),
                         seen=now, hits=c.get("hits", 1) + 1, text=text)
                if source == "told":
                    c["source"] = "told"
                self._save()
                return c
            if {c["kind"], kind} == {"preference", "dislike"}:       # fikir değişti: eskisi arşive
                self._filtered(c, f"yerini aldı: {text}")
                self.cards.remove(c)
        c = {"id": uuid.uuid4().hex[:10], "kind": kind, "text": text, "source": source, "pinned": False,
             "strength": 1.0 if source == "told" else 0.6, "half_life": KINDS[kind][1] * (1 if source == "told" else 0.5),
             "created": now, "seen": now, "hits": 1}
        self.cards.append(c)
        self._save()
        return c

    def set_name(self, name: str) -> None:
        self.name = " ".join(name.split())[:60]
        self._save()

    def pin(self, cid: str, on: bool) -> None:
        for c in self.cards:
            if c["id"] == cid:
                if not on:
                    c.update(strength=1.0, seen=self.clock())
                c["pinned"] = on
                self._save()

    def remove(self, cid: str) -> bool:
        """Kullanıcı 'unut' dedi: arşive de YAZILMAZ, gerçekten silinir."""
        n = len(self.cards)
        self.cards = [c for c in self.cards if c["id"] != cid]
        if len(self.cards) != n:
            self._save(purge_backup=True)
        return len(self.cards) != n

    def _save(self, purge_backup: bool = False) -> None:
        write_json(self._path, {"version": 1, "name": self.name, "cards": self.cards})
        if purge_backup:                               # silinen bilgi .bak dosyasında kalmasın
            self._path.with_suffix(".json.bak").unlink(missing_ok=True)
        self.bus.publish("memory.changed", {"what": "profile"}, src="profile")

    # ---- okuma ----
    def view(self) -> list[dict]:
        return sorted(({**c, "power": round(self.power(c), 3), "status": self.status(c), "label": KINDS[c["kind"]][0]}
                       for c in self.cards), key=lambda c: -c["power"])

    def context(self, query: str, limit: int = 10) -> str:
        """Tarz ve sevmedikleri her zaman; gerisi güç + konu yakınlığına göre."""
        q = stems(query)
        act = [c for c in self.cards if self.status(c) == "active"]
        act.sort(key=lambda c: -(self.power(c) + (1 if c["kind"] in ("style", "dislike") else 0)
                                 + 2 * bool(shared(q, stems(c["text"])))))
        lines = [f"- [{KINDS[c['kind']][0]}] {c['text']}" for c in act[:limit]]
        if self.name:
            lines.insert(0, f"- Adı: {self.name}")
        return "Kullanıcı hakkında bildiklerin:\n" + "\n".join(lines) if lines else ""
