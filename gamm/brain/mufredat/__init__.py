"""10. sınıf müfredatı: MEB'in resmî öğretim programı sayfalarından alınan üniteler, konular, öğrenme çıktıları ve anahtar kavramlar (10.json)."""
from __future__ import annotations

import json
from pathlib import Path

from ...core.text import fold, shared, stems

PLAN = json.loads((Path(__file__).parent / "10.json").read_text(encoding="utf-8"))
ALIAS = {"ebob": "en büyük ortak bölen", "ekok": "en küçük ortak kat", "obeb": "en büyük ortak bölen", "okek": "en küçük ortak kat", "parabol": "karesel fonksiyon", "trigonometri": "trigonometrik oranlar", "permütasyon": "sayma stratejileri", "kombinasyon": "sayma stratejileri",
         "olasılık": "koşullu olasılık", "stokiyometri": "stokiyometrik hesaplamalar", "molarite": "derişim birimleri", "solunum": "hücresel solunum", "azot döngüsü": "madde döngüleri", "mezhepler": "itikadi siyasi fıkhi yorumlar", "edat": "zamir edat bağlaç", "zamir": "zamir edat bağlaç", "sıfat": "isim ve sıfatlar"}


def txt(v, n: int) -> str:
    return " ".join(str(v or "").replace("**", "").replace("$", "").split())[:n]


def txts(v, n: int, size: int) -> list[str]:
    return [t for x in (v if isinstance(v, list) else [])[:n] if (t := txt(x, size))]


def find(key: str) -> tuple[dict, dict, str]:
    """'matematik/0/2' -> (ders, ünite, konu)"""
    try:
        d, u, k = str(key).split("/")
        course = next(c for c in PLAN["dersler"] if c["id"] == d)
        unit = course["uniteler"][int(u)]
        return course, unit, unit["konular"][int(k)]
    except (ValueError, IndexError, StopIteration):
        raise ValueError("Böyle bir konu yok.") from None


def topics():
    for c in PLAN["dersler"]:
        for i, u in enumerate(c["uniteler"]):
            for j, k in enumerate(u["konular"]):
                yield f"{c['id']}/{i}/{j}", c, u, k


def guess(text: str) -> str | None:
    """Söylenen konuya en yakın müfredat konusu."""
    f = fold(text)
    text = next((v for k, v in ALIAS.items() if fold(k) in f), text)
    want, best = stems(text), (0.0, None)
    for key, c, u, k in topics():
        have = stems(k)
        hit = shared(want, have)
        score = hit / max(1, len(want)) + hit / max(1, len(have)) * .5 + shared(want, stems(c["ad"])) * .2
        if hit and score > best[0]:
            best = score, key
    return best[1] if best[0] >= .8 else None


def frame(unit: dict) -> str:
    return ("Öğrenme çıktıları: " + "; ".join(unit["cikti"][:11]) if unit["cikti"] else "Ünitenin konuları: " + "; ".join(unit["konular"])) + (f". Anahtar kavramlar: {unit['kavram']}" if unit["kavram"] else "")
