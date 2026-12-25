"""Açık davranış kalıpları: modele bırakılmadan sayılır. Gülme ya da şaka içeren mesaj sayılmaz.

Tek söz işaret değildir: en az üç mesajda ve iki ayrı konuşmada görülmesi gerekir. Denetim turu yine de itiraz edebilir.
"""
from __future__ import annotations

import re

from ..core.text import fold
from .duygu import CARE, Msg, emojis, laughs, mood_of
from .iliski import ASK, GAP

_GUILT = re.compile(r"ben (?:senin|sizin) yerinde olsam|(?:kimseden|senden) (?:bir |bi )?(?:sey|daha) .{0,14}istemem|(?:o kadar|bu kadar) deger(?:im|imiz) (?:var|yok)|senin icin (?:neler|her sey|bunca)|arkadas(?:in|im)?a boyle yap|senin yuzunden|"
                    r"seni (?:arkadas|dost|farkli) san|beni (?:sevsen|onemsesen|dusunsen)|bunu mu yuzume|hep ben mi|zaten alistim|herkes .{0,20}(?:bir|bi) sen|insan (?:bir|bi) (?:arar|sorar)|ben olsam (?:yapardim|gelirdim|verirdim)|yaziklar olsun|demek ki .{0,20}deger")
_PUSH = re.compile(r"^(?:alo+|cevap ver\w*|neden (?:cevap )?(?:yazmiyorsun|bakmiyorsun)|orada misin|baksana)\W*$|dakikadir bekliyorum|hemen (?:lazim|simdi|yap|at)|simdi (?:atsan|yapsan|versen)")
_DODGE = re.compile(r"^(?:ya |yok |valla )*(?:bakariz(?: ya)?|bilmem|yogun(?:um|dum)?|bu (?:hafta|ara|sene|ay) (?:olmaz|zor)|islerim var|planim var|gormemisim|sonra (?:konusuruz|bakariz)|soz veremem.*|belki|musait degilim)\W*$|cok yogunum bu ara")
RULES = (("baski", "suçlu hissettirme", "İstediği olmayınca seni suçlu hissettiren sözler söylüyor", _GUILT), ("baski", "acele ettirme", "Cevap gecikince ya da bir şey isteyince üst üste sıkıştırıyor", _PUSH),
         ("mesafe", "", "Teklif ve sorularını kısa sözlerle geçiştiriyor", _DODGE), ("sevgi", "", "Hâlini, sağlığını ve gününü kendiliğinden soruyor", CARE))


def spot(who: str, msgs: list[Msg]) -> list[dict]:
    """-> karakter.py'nin satır biçiminde, gerçek mesaj dizinleriyle işaretler."""
    talk, n = [], 0
    for i, m in enumerate(msgs):
        a = msgs[i - 1].ts if i else None
        n += bool(a and m.ts and m.ts - a > GAP)
        talk.append(n)
    his = [(i, fold(m.text).strip()) for i, m in enumerate(msgs) if m.who == who and not m.kind and not laughs(m.text) and not any(mood_of(e) == "gulme" for e in emojis(m.text))]
    asks = {talk[i] for i, t in his if ASK.search(t)}
    out = []
    for kind, tur, text, rx in RULES:
        at = [i for i, t in his if rx.search(t) and not (kind == "sevgi" and talk[i] in asks)]      # istekten önceki "nasılsın" ilgi sayılmaz
        if len(at) >= 3 and len({talk[i] for i in at}) >= 2:
            out.append({"kind": kind, "title": "", "text": text, "tur": tur, "at": at, "counted": True})
    return out
