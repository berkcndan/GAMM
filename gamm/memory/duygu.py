"""Mesajlardaki duyguyu SAYAR: emoji, çıkartma, tepki, gülme, hitap, hâl hatır. Model kullanmaz, hiçbir şey göndermez.

Bir emojinin anlamı bağlama göre değişir (🙂 soğuk da olabilir). Bu yüzden buradan hüküm çıkmaz; sayılar yakınlık puanına ve modelin
okuyacağı metne ipucu olur.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import NamedTuple

from ..core.text import fold

MOODS = ("sevgi", "gulme", "uzgun", "kizgin", "alay", "saskin", "onay", "kutlama", "selam", "utanma", "diger")
SAY = {"sevgi": "sevgi", "gulme": "gülme", "uzgun": "üzgün", "kizgin": "kızgın", "alay": "alay", "saskin": "şaşkın", "onay": "onay", "kutlama": "kutlama", "selam": "selam", "utanma": "utanma", "diger": "diğer"}
_SETS = {"sevgi": "❤🧡💛💚💙💜🤍🤎🖤🩷🩵🩶💕💞💓💗💖💘💝💟❣♥😍🥰😘😗😚😙😻🫶🤗💋🌹💐💑💏💌🫂", "gulme": "😂🤣😆😹😁😄😃😀😅💀☠", "uzgun": "😢😭🥺😞😔😟🙁☹😩😫💔😿😥😓🥲😪",
         "kizgin": "😡🤬😠👿🖕😤💢", "alay": "🙄😒🙃😏🤡🥱😑😐", "saskin": "😮😲😳🤯😱😨🫢🫣😧😦", "onay": "👍👌✅🆗🤝🙏💯🫡☑", "kutlama": "🎉🥳🎂🎊🎁👏🍾🏆", "selam": "👋✋🖐", "utanma": "🙈😊☺🤭"}
EMOJI = {c: m for m, s in _SETS.items() for c in s}
_BASE = "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF]"
_EMO = re.compile(rf"(?:[\U0001F1E6-\U0001F1FF]{{2}}|{_BASE}(?:\uFE0F|[\U0001F3FB-\U0001F3FF]|\u200D{_BASE})*)")
_LAUGH = re.compile(r"\b(?:(?:[aei]?h[aei]){2,}h?\w{0,3}|p[ui]?haha\w*|[asdfghjklwqeiu]*(?:sj|js|jd|dj|kj|jk|hj|fj|jf|skj|ksk|sks|dsf|sdf|dfg|fgh|ghj|lkj){2,}\w*|(?:ajs|jas|sja|aks|jsa)[asdfghjkl]{3,}|asdf\w*|sdfg\w*|lmf?ao+|x+d+|random)\b")
_LOVE = re.compile(r"\b(?:askim\w*|canim(?:sin)?|hayatim|tatlim|bebegim|birtanem|bir tanem|kuzum|guzelim|balim|sevgilim|seviyorum|sevdigim|ozledim|ozluyorum|opuyorum|optum|opucuk|iyi ki var\w*|kiyamam|sarilirim|sariliyorum)\b")
_CLOSE = re.compile(r"\b(?:kanka\w*|kanki\w*|knk|kardesim|kardes|kardo\w*|kanks|abim|ablam|reis|moruk|dostum|lan|la|oglum|olm|olum|aq|amk|amq|mal misin|salak|gerizekali|dangalak|hayvan)\b")
CARE = re.compile(r"\b(?:nasilsin|naber|ne haber|nbr|iyi misin|iyimisin|napiyorsun|naptin|ne yapiyorsun|nasil oldun|nasil gecti|gecmis olsun|ne oldu sana|gunun nasil|merak ett?i\w*|merak ediyor\w*|yemek yedin mi|ne yedin|vardin mi|"
                  r"varinca (?:yaz|haber)|dikkat et|kendine iyi bak|uzulme|yanindayim|basarilar|hallederiz|kolay gelsin|iyi geceler|gunaydin|uyudun mu|usudun mu|usumedin|ince giyinme|mont(?:unu)? (?:al|giy)|ilacini (?:ic|al)\w*|atesin var mi|"
                  r"iyiles\w+|icim rahat|yaparsin|sana inaniyorum|ben inaniyorum|noldu (?:canim|lan|anlat)|ne oldu anlat|anlat bakalim|moralin|gel konusalim)\b")
_SORRY = re.compile(r"\b(?:ozur dilerim|kusura bakma|hakkini helal|affet|pardon)\b")
_SHORT = re.compile(r"(?:tm+|tamam|ok|okey|he+|hi+|hm+|peki|iyi|olur|yok|evet|hayir|aynen|neyse|eyw|eyvallah|bilmem|farketmez|bakariz|gorduk)[.!… ]*")


class Msg(NamedTuple):
    """Anlama sisteminin ortak mesaj biçimi. (kim, metin, zaman) üçlüsü de kabul edilir."""
    who: str
    text: str
    ts: float | None = None
    kind: str = ""                       # "" yazı · cikartma · ses · foto · video · belge · medya
    react: tuple[str, ...] = ()          # bu mesaja bırakılan tepkiler
    mood: str = ""                       # çıkartmanın duygusu


def emojis(text: str) -> list[str]:
    return [m[0] for m in _EMO.finditer(text)]


def mood_of(emoji: str) -> str:
    return next((EMOJI[c] for c in emoji if c in EMOJI), "diger")


def _smash(w: str) -> bool:
    """Klavyeye rastgele basarak gülme ("kfjskfjs"): yalnızca orta sıra harfleri ve neredeyse hiç sesli yok."""
    return len(w) >= 6 and not w.strip("asdfghjkli") and sum(c in "ai" for c in w) <= len(w) / 4


def laughs(text: str, folded: str | None = None) -> bool:
    f = fold(text) if folded is None else folded
    return bool(_LAUGH.search(f)) or any(map(_smash, re.findall(r"\w+", f))) or any(mood_of(e) == "gulme" for e in emojis(text))


def _reactor(m: Msg, who: str) -> str:
    """İkili sohbette tepkiyi mesajın sahibi değil, karşısındaki bırakır."""
    return who if m.who == "Ben" else "Ben"


def features(who: str, msgs: list[Msg]) -> dict:
    """Karşı taraf (his) ve senin (mine) için ayrı sayımlar."""
    blank = lambda: {"n": 0, "written": 0, "chars": 0, "emoji": Counter(), "mood": Counter(), "sticker": Counter(), "react": Counter(), "voice": 0, "photo": 0, "laugh": 0, "love": 0, "close": 0, "care": 0, "sorry": 0, "short": 0, "ask": 0}
    his, mine = blank(), blank()
    shared, last = 0, {}                                         # en son kim, kaçıncı mesajda güldü
    for i, m in enumerate(msgs):
        side = his if m.who == who else mine if m.who == "Ben" else None
        for e in m.react:
            r = his if _reactor(m, who) == who else mine
            r["react"][e] += 1
            r["mood"][mood_of(e)] += 1
        if side is None:
            continue
        side["n"] += 1
        fun = m.mood == "gulme"
        if m.kind:
            if m.kind == "cikartma":
                side["sticker"][m.mood or "diger"] += 1
                if m.mood:
                    side["mood"][m.mood] += 1
            side["voice"] += m.kind == "ses"
            side["photo"] += m.kind in ("foto", "video")
        else:
            f = fold(m.text)
            es = emojis(m.text)
            side["written"] += 1
            side["chars"] += len(m.text)
            side["emoji"].update(e.replace("\ufe0f", "") for e in es)
            side["mood"].update(mood_of(e) for e in es)
            for k, rx in (("love", _LOVE), ("close", _CLOSE), ("care", CARE), ("sorry", _SORRY)):
                side[k] += bool(rx.search(f))
            side["short"] += bool(_SHORT.fullmatch(f.strip()))
            side["ask"] += "?" in m.text
            fun = laughs(m.text, f)
        if fun:
            side["laugh"] += 1
            other = "Ben" if m.who == who else who
            if i - last.get(other, -99) <= 4:                    # biri güldü, öteki de hemen ardından güldü
                shared += 1
                last.clear()
            last[m.who] = i
    warm = lambda s: s["mood"]["sevgi"] + s["love"]
    return {"his": his, "mine": mine, "shared": shared, "warm_his": warm(his), "warm_mine": warm(mine)}


def facts(f: dict) -> list[str]:
    """İnsanın okuyacağı sayımlar."""
    h, out = f["his"], []
    if h["emoji"]:
        out.append("Sana en çok attığı emojiler: " + "  ".join(f"{e} {n}" for e, n in h["emoji"].most_common(6)))
    if n := sum(h["sticker"].values()):
        known = [(SAY[k], v) for k, v in h["sticker"].most_common() if k != "diger"][:4]
        out.append(f"{n} çıkartma atmış" + (": " + ", ".join(f"{k} {v}" for k, v in known) if known else ""))
    if h["react"]:
        out.append("Mesajlarına bıraktığı tepkiler: " + "  ".join(f"{e} {n}" for e, n in h["react"].most_common(5)))
    if h["voice"] >= 3:
        out.append(f"{h['voice']} ses kaydı göndermiş")
    if f["shared"] >= 2:
        out.append(f"{f['shared']} kez karşılıklı gülmüşsünüz")
    if h["care"] >= 2:
        out.append(f"{h['care']} kez hâlini, gününü sormuş ya da iyi dilemiş")
    return out
