"""Türkçe metin yardımcıları (arama ve benzerlik için)."""
from __future__ import annotations

import re

_MAP = str.maketrans("ıİIşŞğĞçÇöÖüÜâÂîÎûÛ", "iiissggccoouuaaiiuu")
_STOP = {"ve", "ile", "bir", "bu", "su", "o", "da", "de", "mi", "mu", "cok", "daha", "icin", "gibi",
         "ama", "ben", "benim", "bana", "beni", "sen", "ne", "nasil", "var", "yok", "olan", "en", "her", "hic"}


def fold(s: str) -> str:
    """'Işık' ve 'isik' aynı görünsün. SQLite'ın unicode61'i noktasız ı'yı katlamaz."""
    return s.translate(_MAP).lower()


def stems(s: str) -> set[str]:
    """Kaba kök: Türkçe ekleri yutmak için uzun kelimelerin başı."""
    return {w[: max(4, len(w) - 3)] for w in re.findall(r"\w+", fold(s)) if len(w) > 1 and w not in _STOP}


def shared(a: set[str], b: set[str]) -> int:
    """a'nın kaç kökü b'de var? 'tasa' ile 'tasar' aynı kelimenin iki kesimi sayılır."""
    return sum(any(x == y or min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x)) for y in b) for x in a)


def fts_query(s: str) -> str | None:
    t = sorted(x for x in stems(s) if len(x) > 2)[:20]
    return " OR ".join(f'"{x}"*' for x in t) or None
