"""Bağ: bir kişinin senin için nasıl biri olduğu; Anı Odası'ndaki dalın içeriği.

Yakınlık ve uyum puanı burada HESAPLANIR, model sayı vermez; her puanın gerekçesi de yazılır. Sevgi, mesafe, baskı satırları karakter.py'nin
kanıt ve denetim turlarından geçmiştir. “Seni seviyor” ya da “manipülatör” gibi hüküm verilmez. Mesaj metni diske yazılmaz.
"""
from __future__ import annotations

import math
import re
import time

from ..core.text import fold
from .duygu import Msg, features
from .iliski import ASK, GAP, fold_in, read_signs

LEVELS = ((80, "Çok yakın"), (62, "Yakın"), (44, "Arkadaş"), (26, "Tanıdık"), (0, "Uzak"))
LISTS = ("sevgi", "mesafe", "baski", "ortak", "surtusme")
VERDICT = re.compile(r"manipulator|manipulatif biri|(?:seni|beni) (?:cok )?sev(?:iyor|miyor)|asik\b|nefret ediyor|yalanci|toksik|zehirli")
SAID = {"sevgi": "İlgi ve değer işareti", "mesafe": "Mesafe işareti", "baski": "Baskı işareti", "ortak": "Ortak yönünüz", "surtusme": "Anlaşamadığınız konu"}


def talks(msgs: list[Msg]) -> list[list[Msg]]:
    """Uzun sessizlikle ayrılan konuşmalar."""
    out: list[list[Msg]] = []
    for i, m in enumerate(msgs):
        a = msgs[i - 1].ts if i else None
        if not i or (a and m.ts and m.ts - a > GAP):
            out.append([])
        out[-1].append(m)
    return out


def _close(who: str, msgs: list[Msg], now: float) -> tuple[float, dict]:
    """Bir dönemin yakınlığı (0-1) ve sayımları."""
    f, ts = features(who, msgs), talks(msgs)
    his, mine = f["his"], f["mine"]
    n, total = max(1, his["n"]), max(1, his["n"] + mine["n"])
    balance = 2 * min(his["n"], mine["n"]) / total
    # Sevgi sözü bir istekle aynı konuşmadaysa değeri düşüktür: "canımsın" + "500 lira atar mısın".
    warm = sum(features(who, t)["warm_his"] * (.25 if any(m.who == who and not m.kind and ASK.search(fold(m.text)) for m in t) else 1) for t in ts)
    parts = [(balance, 1.5), (max(min(1.0, warm / n / .10), .85 * min(1.0, (his["close"] + his["laugh"]) / n / .25)), 3.0), (min(1.0, f["shared"] / total * 100 / 3), 1.5), (min(1.0, his["care"] / n * 10), 1.8)]
    timed = [m for m in msgs if m.ts]
    rate = days = None
    if len(timed) >= 10:
        rate, days = len(timed) / max(1.0, (timed[-1].ts - timed[0].ts) / (7 * 86400)), max(0.0, (now - timed[-1].ts) / 86400)
        parts += [(min(1.0, math.log1p(rate) / math.log1p(140)), 2.2), (math.exp(-days / 45), .8)]
    his_open, mine_open = sum(t[0].who == who for t in ts), [t for t in ts if t[0].who == "Ben"]
    if len(ts) >= 4:
        parts.append((min(1.0, his_open / len(ts) * 2.2), 1.5))
    left = sum(all(m.who != who for m in t) for t in mine_open)              # benim açtığım, hiç cevap vermediği konuşmalar
    cold = his["short"] / max(1, his["written"])
    v = sum(x * w for x, w in parts) / sum(w for _, w in parts)
    v -= .16 * max(0.0, min(1.0, (cold - .15) / .35)) + (.12 * min(1.0, left / len(mine_open) * 2) if len(mine_open) >= 3 else 0)
    return v, {"f": f, "balance": balance, "warm": warm, "rate": rate, "days": days, "talks": len(ts), "opened": his_open, "left": left, "cold": cold}


def score(who: str, msgs: list[Msg], b: dict, now: float | None = None) -> dict:
    """0-100 tahminler ve gerekçeleri. Son dönem daha ağır basar: eskiden yakın olup soğuyan, yakın görünmesin.

    Ağırlıklar, karakteri bilinen örnek sohbetlerle ayarlandı (tests/test_anlama.py)."""
    now = now or time.time()
    v, a = _close(who, msgs, now)
    last = next((m.ts for m in reversed(msgs) if m.ts), None)
    late = [m for m in msgs if last and m.ts and last - m.ts <= 45 * 86400]
    late = late if len(late) >= 20 else msgs[-40:]
    if len(msgs) - len(late) >= 20:
        w, r = _close(who, late, now)
        v = .35 * v + .65 * w
    else:
        r = a
    f, his, mine = a["f"], a["f"]["his"], a["f"]["mine"]
    total, why = max(1, his["n"] + mine["n"]), []
    if a["rate"] is not None:
        why.append(f"Haftada ortalama {a['rate']:.0f} mesaj" + (f", ama son yazışmanız {a['days']:.0f} gün önce" if a["days"] > 21 else ""))
    why.append(f"Mesajların %{100 * his['n'] / total:.0f} kadarını o yazmış")
    if a["talks"] >= 4:
        why.append(f"{a['talks']} konuşmanın {a['opened']} tanesini o başlatmış")
    if f["warm_his"]:
        why.append(f"{f['warm_his']} kez sevgi sözü, kalp ya da sevgi çıkartması" + (", ama çoğu bir şey isterken" if a["warm"] < f["warm_his"] * .55 else ""))
    if his["close"] >= 3:
        why.append(f"{his['close']} mesajında samimi hitap ya da takılma var")
    if f["shared"]:
        why.append(f"{f['shared']} kez karşılıklı gülmüşsünüz")
    if his["care"]:
        why.append(f"{his['care']} kez hâlini sormuş, seni düşünmüş ya da iyi dilemiş")
    if r["cold"] > .25:
        why.append(f"Son dönemde cevaplarının %{100 * r['cold']:.0f} kadarı tek kelimelik")
    if a["left"]:
        why.append(f"Açtığın {a['left']} konuşmaya hiç cevap vermemiş")
    v = 100 * v + 3 * min(3, len(b["sevgi"])) - 5 * min(3, len(b["mesafe"])) - 3 * min(3, len(b["baski"]))
    size = lambda s: s["chars"] / max(1, s["written"])
    style, fun = min(size(his), size(mine)) / max(1.0, size(his), size(mine)), min(1.0, f["shared"] / total * 100 / 3)
    match = 36 + 18 * a["balance"] + 10 * style + 14 * fun + 7 * min(3, len(b["ortak"])) - 8 * min(3, len(b["surtusme"])) - 9 * min(3, len(b["baski"])) - 5 * min(3, len(b["mesafe"])) - 30 * max(0.0, r["cold"] - .2)
    fit = [f"{len(b['ortak'])} ortak yön" if b["ortak"] else "", f"{len(b['surtusme'])} anlaşmazlık konusu" if b["surtusme"] else "", "yazışma dengeniz iyi" if a["balance"] > .8 else "yazışma tek taraflı" if a["balance"] < .5 else "",
           "birlikte gülüyorsunuz" if fun > .4 else "", "baskı işaretleri var" if b["baski"] else "", "son dönemde kısa cevaplar" if r["cold"] > .35 else ""]
    clamp = lambda x: int(max(3, min(97, round(x))))
    close = clamp(v)
    return {"close": close, "level": next(name for lim, name in LEVELS if close >= lim), "match": clamp(match), "why": why, "fit": [x for x in fit if x], "sure": "az" if his["written"] < 40 else "orta" if his["written"] < 110 else "iyi",
            "read": {"mesaj": total, "çıkartma": sum(his["sticker"].values()) + sum(mine["sticker"].values()), "tepki": sum(his["react"].values()) + sum(mine["react"].values()),
                     "emoji": sum(his["emoji"].values()) + sum(mine["emoji"].values()), "ses kaydı": his["voice"] + mine["voice"]}}


def build(who: str, msgs: list[Msg], kept: list[dict], memories: list[dict], summary: str, old: dict | None) -> dict:
    b: dict = {k: [{"text": f"{x['tur'][:1].upper() + x['tur'][1:]}: {x['text']}" if x["tur"] else x["text"] or x["title"], "n": len(x["at"])} for x in kept if x["kind"] == k][:4] for k in LISTS}
    found = [{"text": x["text"], "ts": msgs[x["at"][0]].ts} for x in memories]
    seen: set[str] = set()                                       # anılar birikir, öbür satırlar her bakışta yenilenir
    b["memories"] = [m for m in sorted([*found, *(old or {}).get("memories", [])], key=lambda m: -(m["ts"] or 0)) if not (fold(m["text"]) in seen or seen.add(fold(m["text"])))][:40]
    card: dict = {"days": {}}
    fold_in(card, [(m.who == "Ben", m.text, m.ts) for m in msgs if m.ts])
    b["trend"] = [{"mood": s["mood"], "text": s["text"]} for s in read_signs(card, time.time())["signs"]] if card.get("last") else []
    return {**b, "summary": summary, **score(who, msgs, b), "ts": time.time()}


def lines(b: dict) -> list[dict]:
    """Kişi kartında ve dedikoduda kullanılan satırlar."""
    return [{"tag": "cikarim", "text": f"Yakınlık yaklaşık {b['close']}/100 ({b['level'].lower()}), uyum {b['match']}/100"}] + ([{"tag": "cikarim", "text": f"Senin için: {b['summary']}"}] if b.get("summary") else []) + \
        [{"tag": "cikarim", "text": f"{SAID[k]}: {x['text']} ({x['n']} mesaj)"} for k in LISTS for x in b[k]] + [{"tag": "veri", "text": t["text"]} for t in b.get("trend", [])]
