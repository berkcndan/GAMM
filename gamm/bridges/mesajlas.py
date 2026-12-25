"""Konuşur gibi mesaj yazdırma: "Ece'ye naber yaz", "anneme mesaj at yoldayım", "Ahmet'e mesaj at" -> "Ne yazayım?".

Yalnızca cümleyi çözer. Gönderme hesap_komut.py'deki araçtadır ve her seferinde birebir metinle onay ister.
"""
from __future__ import annotations

import re
import time

from ..core.text import fold
from ..core.tools import Tool

_DAT = r"['’]?(?:y|n)?[ea]"
_NOT = re.compile(r"^(?:bana|sana|bize|size|buraya|suraya|oraya|deftere|nota|notlara|kendime|listeye|ekrana|panele|haritaya)$|kose")
WAIT = 90.0


def register(app) -> None:
    ask: dict = {"kisi": "", "app": "whatsapp", "t": 0.0}

    def known(name: str) -> bool:
        a = fold(name).strip()
        return len(a) > 1 and any(fold(n).startswith(a) or f" {a}" in fold(n) for n in [*(c["name"] for k in ("whatsapp", "instagram") for c in app.accounts.chats[k]), *(c["name"] for c in app.people.cards.values())])

    def to(which, name: str, text: str, sure: bool):
        """Kişi tanıdıksa ya da açıkça "mesaj" / "whatsapp" dendiyse mesajdır; değilse cümle başka araca kalır ("anneme bir şiir yaz")."""
        name = re.sub(r"\s+", " ", name).strip(" ,")
        if not name or len(name) > 40 or _NOT.search(fold(name + "e").replace("ee", "e")) or _NOT.search(fold(name)) or not (sure or known(name)):
            return None
        return {"uygulama": (which or "whatsapp").lower(), "kisi": name, **({"metin": text.strip(" ,:")} if text else {})}
    where = r"(?:(whatsapp|instagram)(?:['’]?[td]?[ae]n)?[ ,]+)?"
    verb = r"(?:mesaj (?:at|yaz|gönder|yolla)|(?:whatsapp|instagram)(?:['’]?[td]?[ae]n)? (?:yaz|mesaj at))(?:ar mısın|sana)?"

    def before(m):                                               # "ece'ye mesaj at naber" · "ece'ye yaz geliyorum"
        return to(m[1], m[2], m[4], "mesaj" in m[3].lower() or bool(m[1]))

    def after(m):                                                # "ece'ye naber yaz" · "ece'ye geliyorum de"
        if re.search(r"^(?:bir |bi )?(?:mesaj|şey|sey|şiir|mail|e-posta|not)$|^(?:bir|bi) ", m[3].strip().lower()):
            return None
        return to(m[1], m[2], re.sub(r"\s+(?:diye|mesajını|mesajı)$", "", m[3]), bool(m[1]))

    real = app.tools._all["sohbete_gonder"]

    def start(kisi: str, uygulama: str = "whatsapp") -> str:
        ask.update(kisi=kisi, app=uygulama, t=time.monotonic())
        return f"{kisi} için ne yazayım?"

    def pending(m):
        if not ask["kisi"] or time.monotonic() - ask["t"] > WAIT:
            ask["kisi"] = ""
            return None
        who, ask["kisi"] = ask["kisi"], ""
        if re.fullmatch(r"\W*(?:vazgeç(?:tim)?|boş ?ver|iptal|hiçbir şey|gerek yok)\W*", m[0], re.I):
            return None
        return {"uygulama": ask["app"], "kisi": who, "metin": m[1].strip()}
    says = lambda *p: [(re.compile(rx, re.I | re.S), fn, real) for rx, fn in p]
    app.tools._says[:0] = says((r"(.+)", pending))               # yalnızca "ne yazayım?" sorulduysa
    app.tools._says += says((where + rf"(.{{2,40}}?){_DAT}\s+({verb})\s*[:,]?\s+(.+)", before),
                            (where + rf"(.{{2,40}}?){_DAT}\s+(yaz)\s*[:,]?\s+(.+)", before),
                            (where + rf"(.{{2,40}}?){_DAT}\s+(?:whatsapp(?:['’]?tan)?\s+)?(.+?)\s+(?:yaz|de|gönder|yolla|mesaj at|mesajı at)(?:ar mısın|sana)?[.!?]*", after))
    app.tools.add(Tool("mesaj_sor", "", start, None, {"kisi": ("string", ""), "uygulama": ("string", "")}, ("kisi",),
                       ((where + rf"(.{{2,40}}?){_DAT}\s+(?:bir |bi )?{verb}[.!?]*", lambda m: to(m[1], m[2], "", True)),), model=False))
    app.tools._says.sort(key=lambda x: x[2].name == "sohbete_gonder" and x[0].pattern.endswith("[.!?]*"))      # "mesaj at" tek başınaysa önce soru
