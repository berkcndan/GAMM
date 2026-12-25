"""Bağlamlı düzeltme: yanlış duyulan hitap ve kelimeler, son konuşmaya bakılarak onarılır. Modelsiz, yerel ve temkinli."""
from __future__ import annotations

import re

from ..core.text import fold

_CALL = re.compile(r"^\W*(?:hey |tamam )?(gam|gem|gâm|gamma|gan|kamm|cam|gom|gım|gamım|gamın|kem|ham|g\.?a\.?m\.?m\.?)(?=[,.!]|\s+(?:bana|beni|bir|bugün|hava|not|saat|sesi|kamera|ne|nasıl|dur|sus|aç|göster|whatsapp|instagram)\b)", re.I)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


def _dist(a: str, b: str, cap: int = 3) -> int:
    if abs(len(a) - len(b)) >= cap:
        return cap
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def vocabulary(recent: list[str]) -> dict[str, str]:
    """Son mesajlardaki ayırt edici kelimeler: 6+ harfli ya da cümle ortasında büyük harfle geçen adlar."""
    out: dict[str, str] = {}
    for t in recent:
        for m in _WORD.finditer(t):
            w = re.split(r"['’]", m[0])[0]
            name = w[:1].isupper() and m.start() > 0 and t[m.start() - 2: m.start()].strip()[-1:] not in (".", "!", "?", "")
            if len(w) >= 6 or (name and len(w) >= 4):
                out.setdefault(fold(w), w)
    return out


def repair(text: str, recent: list[str]) -> str:
    """Hitabı düzeltir; bir kelimenin KÖKÜ bağlamdaki tek bir kelimeye çok yakınsa onu yazar. Ek farkına dokunmaz (geldim/geldin)."""
    text = _CALL.sub(lambda m: m[0][: len(m[0]) - len(m[1])] + "GAMM", text)
    vocab = vocabulary(recent)

    def fix(m: re.Match) -> str:
        w, sep, suf = m[0].partition("'") if "'" in m[0] else m[0].partition("’")
        f = fold(w)
        if len(f) < 5 or f in vocab:
            return m[0]
        near = [v for k, v in vocab.items() if k[0] == f[0] and _dist(f, k) == 1 and k[:-2] != f[:-2] and k[-2:] == f[-2:]]
        return near[0] + sep + suf if len(near) == 1 else m[0]
    return _WORD.sub(fix, text) if vocab else text


_FOLLOW = re.compile(r"^\W*(?:peki|ya|e|neden|niye|nasıl yani|normal mi|emin misin|ne zaman|nerede|kim|kaç|başka|devam|örnek|mesela|daha|sonra|o zaman|bu|şu|onu|bunu|sence)\b", re.I)


def follow_up(text: str) -> bool:
    """'peki neden', 'normal mi', 'ya yarın' gibi tek başına anlamsız kısa devam sorusu."""
    return len(text.split()) <= 5 and bool(_FOLLOW.match(text)) and not re.search(r"[:/]", text)
