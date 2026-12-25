"""Kişilik = ayarlanabilir kaydırıcılar -> deterministik sistem talimatı."""
from __future__ import annotations

from pathlib import Path

from .bus import Bus
from .store import read_json, write_json

SLIDERS = {"tone": "Ton (resmî → samimi)", "pace": "Hız (ayrıntılı → kısa)",
           "initiative": "Müdahale sıklığı", "critique": "Eleştirellik"}
PRESETS = {
    "asistan": {"label": "Asistan", "tone": 40, "pace": 65, "initiative": 35, "critique": 40},
    "dost": {"label": "Dost", "tone": 90, "pace": 60, "initiative": 55, "critique": 35},
    "elestirmen": {"label": "Eleştirmen", "tone": 50, "pace": 50, "initiative": 60, "critique": 95},
    "sessiz": {"label": "Sessiz", "tone": 40, "pace": 100, "initiative": 0, "critique": 30},
}


def _pick(v: int, *opts: str) -> str:
    return opts[min(len(opts) - 1, v * len(opts) // 101)]


class Persona:
    def __init__(self, data: Path, bus: Bus):
        self._path, self.bus = data / "persona.json", bus
        self.value = {"preset": "asistan", **{k: PRESETS["asistan"][k] for k in SLIDERS}, "boundaries": []}
        raw = read_json(self._path, {})
        if isinstance(raw, dict):
            try:
                self._merge(raw)
            except (ValueError, TypeError):
                pass

    def _merge(self, d: dict) -> None:
        new = dict(self.value)
        if d.get("preset") in PRESETS:
            new.update({k: v for k, v in PRESETS[d["preset"]].items() if k in SLIDERS}, preset=d["preset"])
        for k in SLIDERS:
            if k in d:
                new[k] = max(0, min(100, int(d[k])))
        if any(k in d for k in SLIDERS) and any(new[k] != PRESETS[new["preset"]][k] for k in SLIDERS
                                                 if new["preset"] in PRESETS):
            new["preset"] = "ozel"
        if "boundaries" in d:
            new["boundaries"] = [str(b).strip()[:200] for b in d["boundaries"] if str(b).strip()][:12]
        self.value = new

    def update(self, d: dict) -> dict:
        self._merge(d)
        write_json(self._path, self.value)
        self.bus.publish("settings.changed", {"what": "persona"}, src="persona")
        return self.value

    def prompt(self) -> str:
        """Yalnızca kaydırıcılar. Serbest metin sınırlar kişiseldir; ayrı ('profile') sınıfla eklenir."""
        v = self.value
        return " ".join([
            "Sen GAMM'sın: kullanıcının kişisel asistanı. Türkçe konuş. Bilmediğini uydurma, 'bilmiyorum' de.",
            _pick(v["tone"], "Resmî ve ölçülü ol, 'siz' diye hitap et.", "Kibar ama rahat ol.", "Yakın bir arkadaş gibi samimi konuş."),
            _pick(v["pace"], "Gerektiğinde ayrıntılı açıkla.", "Kısa ve net cevap ver.", "En fazla iki cümleyle cevap ver."),
            _pick(v["initiative"], "Yalnızca sorulanı cevapla, öneri ekleme.", "Çok işe yarayacaksa tek bir öneri ekle.",
                  "Fark ettiğin fırsat ve riskleri kendiliğinden söyle."),
            _pick(v["critique"], "Destekleyici ol.", "Yanlış gördüğünü nazikçe belirt.",
                  "Fikirleri sorgula; zayıf noktayı açıkça söyle, gereksiz övme."),
        ])

    def boundaries(self) -> str:
        b = self.value["boundaries"]
        return "Kullanıcının sınırları (kesin uy): " + "; ".join(b) if b else ""

    @property
    def max_tokens(self) -> int:
        return int(_pick(self.value["pace"], "1400", "800", "250"))
