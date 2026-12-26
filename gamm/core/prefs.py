"""Arayüz tercihleri (küre görünümü, ses açık/kapalı). Doğrulanır, sonra yazılır."""
from __future__ import annotations

import re
from pathlib import Path

from .bus import Bus
from .store import read_json, write_json

CHOICES = {"core": ("kure", "kristal", "dugum", "kafes", "bulut"), "ring": ("yok", "halka", "dalga", "yorunge"),
           "motion": ("sakin", "canli"), "stt": ("yerel", "groq"), "stickers": ("sor", "hayir"), "voice": ("derin", "tok", "sakin", "net", "canli", "eski")}
CORNERS = ("sol-ust", "sag-ust", "sol-alt", "sag-alt")
CARDS = ("hava", "doviz", "haber", "saat", "sistem", "hatirlatma", "not", "metin")
DEFAULT = {"core": "kure", "ring": "halka", "motion": "canli", "color": "#ff9d5c", "voice": "sakin", "speak": True, "subtitle": True, "widget": True, "wake": False, "wake_phrase": "Uyan, işimiz var", "game": True, "background": True, "greet": True, "chatty": True, "login": False, "stt": "yerel", "stickers": "sor", "corners": {}}


class Prefs:
    def __init__(self, data: Path, bus: Bus):
        self._path, self.bus = data / "ui.json", bus
        self.value = {**DEFAULT, **self._valid(read_json(self._path, {}))}

    @staticmethod
    def _valid(d) -> dict:
        d = d if isinstance(d, dict) else {}
        out = {k: d[k] for k, c in CHOICES.items() if d.get(k) in c}
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get("color", ""))):
            out["color"] = d["color"]
        out |= {k: d[k] for k in ("speak", "subtitle", "widget", "wake", "game", "background", "login", "greet", "chatty") if isinstance(d.get(k), bool)}
        if isinstance(d.get("wake_phrase"), str) and 0 < len(d["wake_phrase"]) <= 80:
            out["wake_phrase"] = d["wake_phrase"]
        if isinstance(d.get("corners"), dict):
            out["corners"] = {k: {"tur": v["tur"], "metin": str(v.get("metin", ""))[:600]} for k, v in d["corners"].items() if k in CORNERS and isinstance(v, dict) and v.get("tur") in CARDS}
        return out

    def update(self, d: dict) -> dict:
        self.value = {**self.value, **self._valid(d)}
        write_json(self._path, self.value)
        self.bus.publish("settings.changed", {"what": "orb"}, src="prefs")
        return self.value
