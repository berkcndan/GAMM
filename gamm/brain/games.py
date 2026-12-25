"""Oyun öğretmeni: adı verilen oyunu ya oynanabilir bir aileye (sıra dizme, taş alma) çevirir ya da kısa bir ders + alıştırma kurar.

Kurallar modelden gelirse "model bilgisi" diye etiketlenir; hamle yasallığını ve kazananı her zaman arayüzdeki motor hesaplar.
"""
from __future__ import annotations

from ..core.text import fold
from ..core.tools import Tool
from .brain import NoRoute, find_json
from .providers import ProviderError

BUILTIN = {"satranc": "satranc", "chess": "satranc", "xox": "xox", "uc tas": "xox", "tic tac toe": "xox", "dortle": "dortle", "connect four": "dortle", "connect 4": "dortle",
           "bes tas": "gomoku", "gomoku": "gomoku", "nim": "nim", "mangala": "mangala"}
PROMPT = """"%s" oyununu Türkçe öğret. Yalnızca JSON döndür.
Oyun "sırayla taş koy, k tanesini diz" ailesindeyse: {"tur":"dizme","ad":"...","rows":3,"cols":3,"k":3,"gravity":false,"amac":"...","kurallar":["..."]}
Oyun "yığından taş al" ailesindeyse: {"tur":"alma","ad":"...","piles":[3,4,5],"max":0,"misere":false,"amac":"...","kurallar":["..."]} (max 0 = sınırsız; misere: son taşı alan kaybeder)
Diğer her oyun için: {"tur":"ders","ad":"...","amac":"...","kurallar":["en çok 8 kısa madde"],"ipuclari":["en çok 4"],"alistirma":[{"durum":"...","secenekler":["...","...","..."],"dogru":0,"neden":"...","hatalar":["neden yanlış"]}]}
3 alıştırma yaz. Oyunu bilmiyorsan {"tur":"yok"} döndür, uydurma."""


def _texts(x, n: int, size: int = 240) -> list[str]:
    return [str(s)[:size] for s in x[:n]] if isinstance(x, list) else []


def clean(j) -> dict:
    if not isinstance(j, dict) or j.get("tur") not in ("dizme", "alma", "ders"):
        raise ValueError("Bu oyunu güvenilir biçimde kuramadım. Kurallarını yazarsan onlara göre deneyebilirim.")
    base = {"tur": j["tur"], "ad": str(j.get("ad") or "Oyun")[:60], "amac": str(j.get("amac") or "")[:300], "kurallar": _texts(j.get("kurallar"), 8), "ipuclari": _texts(j.get("ipuclari"), 4)}
    if j["tur"] == "dizme":
        r, c, k = int(j["rows"]), int(j["cols"]), int(j["k"])
        if not (2 <= r <= 15 and 2 <= c <= 15 and 2 <= k <= max(r, c)):
            raise ValueError("oyun tahtası geçersiz")
        return {**base, "rows": r, "cols": c, "k": k, "gravity": j.get("gravity") is True}
    if j["tur"] == "alma":
        p = [int(x) for x in j["piles"]][:6]
        if not p or not all(1 <= x <= 25 for x in p):
            raise ValueError("yığınlar geçersiz")
        return {**base, "piles": p, "max": max(0, int(j.get("max") or 0)), "misere": j.get("misere") is True}
    quiz = []
    for q in j.get("alistirma") or []:
        o = _texts(q.get("secenekler") if isinstance(q, dict) else None, 4, 140)
        if len(o) >= 2 and isinstance(q.get("dogru"), int) and 0 <= q["dogru"] < len(o):
            quiz.append({"durum": str(q.get("durum", ""))[:400], "secenekler": o, "dogru": q["dogru"], "neden": str(q.get("neden", ""))[:300], "hatalar": _texts(q.get("hatalar"), 4)})
    if not base["kurallar"]:
        raise ValueError("Model kuralları vermedi, tekrar dene.")
    return {**base, "alistirma": quiz[:5]}


def register(app) -> None:
    async def teach(d):
        name = " ".join(str(d["name"]).split())[:300]
        if b := BUILTIN.get(fold(name)):
            return {"builtin": b}
        info: dict = {}
        try:
            j = find_json(await app.brain.ask(PROMPT % name, heavy=True, max_tokens=1600, info=info))
        except NoRoute as e:
            raise ValueError("Yeni oyun için model gerekiyor: " + "; ".join(t["why"] for t in e.trace)) from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        try:
            return {**clean(j), "provider": info.get("provider")}
        except (KeyError, TypeError) as e:
            raise ValueError(f"Modelin verdiği kurallar eksik ({e}), tekrar dene.") from None
    app.command("games.teach", teach)

    def opened(oyun: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "oyun", "arg": {"name": oyun} if oyun else None}, src="games")
        return f"{oyun[:1].upper() + oyun[1:]} açılıyor." if oyun else "Oyunları açtım."
    app.tools.add(Tool("oyun_ac", "Oyun ekranını açar: satranç, mangala, nim ya da adı verilen oyunun öğretici modu", opened, None, {"oyun": ("string", "Oyunun adı")}, (),
                       ((r"(satranç|mangala|nim|xox|gomoku)(?: oynayalım| oyna| öğret)?[.!?]*", lambda m: {"oyun": m[1].lower()}), (r"(.+?) (?:oynamayı|oyununu) öğret[.!?]*", lambda m: {"oyun": m[1]}),
                        (r"oyun(?:ları)? aç[.!?]*|oyun oynayalım[.!?]*", lambda m: {})), hint=r"\boyun|satranc|mangala|ogret"))
