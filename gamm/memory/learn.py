"""Sohbetten profil çıkarma. Tamamen yerel ve kural tabanlı: model, ağ, bulut yok."""
from __future__ import annotations

import re

# (tür, desen). Yalnızca birinci tekil şahıs: "annem kahve sevmez" profile girmez.
_RULES = [
    ("dislike", r"\b(?:sevmem|sevmiyorum|nefret ederim|nefret ediyorum|hoşlanmam|hoşlanmıyorum|istemiyorum bir daha)\b"),
    ("preference", r"\b(?:severim|seviyorum|bayılırım|tercih ederim|tercih ediyorum|hoşlanırım)\b"),
    ("project", r"\b(?:üzerinde çalışıyorum|üstünde çalışıyorum|projem(?:in|de|i)?|geliştiriyorum)\b"),
    ("style", r"\b(?:bundan sonra|bundan böyle|her zaman|bana hep)\b.*\b(?:cevap ver|yaz|konuş|hitap et|söyle|de|deme|yazma)\b"),
]
_NAME = re.compile(r"(?:^|[.!?,]\s+|\b[Bb]enim )(?i:adım)\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+)")
_THIRD = re.compile(r"\bseni (?:çok )?sev", re.I)


def extract(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if m := _NAME.search(text):
        out.append(("name", m[1]))
    for sent in re.split(r"(?<=[.!?\n])\s+|\n", text):
        s = sent.strip()
        if not 6 <= len(s) <= 200 or s.endswith("?") or _THIRD.search(s):
            continue
        for kind, pat in _RULES:
            if re.search(pat, s, re.I):
                out.append((kind, s.rstrip(".! ")))
                break
    return out
