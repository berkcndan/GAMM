"""İlişki takibi: seçtiğin kişiler sana eskisi kadar yazıyor mu, konuşmayı kim başlatıyor, seni yalnızca bir şey isterken mi arıyor?

Her şey bu bilgisayarda SAYILIR; modele ya da buluta bir şey gitmez. Diske yalnızca günlük sayılar yazılır, mesaj metni yazılmaz.
Söylenen her şey sayıya dayanır ve niyet okumaz: “seni kullanıyor” demez, “açtığı 8 konuşmanın 6'sında bir şey istemiş” der.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime
from statistics import median

from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError

log = logging.getLogger("gamm.iliski")
DAY, GAP = 86400, 6 * 3600                    # bu kadar sessizlikten sonra yazan, konuşmayı başlatmış sayılır
NEW, OLD = 14, 42                             # son iki hafta, ondan önceki en çok altı haftayla karşılaştırılır
EVERY, QUIET, MAX = 20 * 3600, 14 * DAY, 12   # günde bir bakış; aynı kişi için iki haftada en çok bir uyarı; en çok kişi
_ASK = re.compile(r"\b(?!ister |gelir |ne )(?:borc|odunc|iban|havale|eft|\w+[ae]r misin|\w+[iu]r musun|\w+[iu]r misin|\w*bilir misin|\w*bilir musun|lazim|rica et\w*|yardim\w*|bi el at|isin dustu|isim dustu|bana .{0,30}(?:at|gonder|al|getir|yap|bul)(?:sana|iver|ar)?)\b")
_CARE = re.compile(r"\b(?:nasilsin|naber|ne haber|iyi misin|napiyorsun|ne yapiyorsun|ozledim|gecmis olsun|ne oldu sana|gunun nasil)\b")
F = ("his", "mine", "hs", "ms", "ask", "care")


def fold_in(card: dict, msgs: list[tuple[bool, str, float]]) -> int:
    """Yeni mesajları günlük sayılara ekler. msgs: (benim mi, metin, zaman), eskiden yeniye. Aynı mesaj iki kez sayılmaz."""
    last, days, n = card.get("last", 0), card["days"], 0
    fresh = [m for m in msgs if m[2] and m[2] > last]
    if last and msgs and fresh and len(fresh) == len([m for m in msgs if m[2]]) and fresh[0][2] - last > GAP:
        card["since"] = fresh[0][2]                             # arada okunamamış mesaj olabilir: eski sayılarla karşılaştırma yapılmaz
        days.clear()
        card.update(prev=None)
    card.setdefault("since", fresh[0][2] if fresh else time.time())
    for mine, text, ts in fresh:
        d = days.setdefault(datetime.fromtimestamp(ts).strftime("%Y-%m-%d"), {**dict.fromkeys(F, 0), "wait": []})
        d["mine" if mine else "his"] += 1
        prev = card.get("prev")                                  # [benim mi, zaman, konuşma: onun açılışı ve kaçıncı mesajı, istek sayıldı mı]
        if not prev or ts - prev[1] > GAP:
            d["ms" if mine else "hs"] += 1
            opened, k, day = not mine, 0, datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
            asked = cared = False
        else:
            opened, k, day, asked, cared = prev[2:]
            if not mine and prev[0]:
                d["wait"] = [*d["wait"], round((ts - prev[1]) / 60)][-40:]
        if opened and not mine and k < 6:                        # yalnızca açılışın ilk mesajları: asıl niye yazdığı
            t = fold(text)
            if not asked and _ASK.search(t):
                asked, _ = True, days[day].__setitem__("ask", days[day]["ask"] + 1) if day in days else None
            if not cared and _CARE.search(t):
                cared, _ = True, days[day].__setitem__("care", days[day]["care"] + 1) if day in days else None
        card["prev"] = [mine, ts, opened, k + (not mine), day, asked, cared]
        card["last"] = ts
        card["open"] = card.get("open", 0) + 1 if mine else 0    # cevapsız kalan mesajlarım
        if card["open"] == 1:
            card["open_ts"] = ts
        n += 1
    for k in sorted(days)[:-120]:
        del days[k]
    return n


def _sum(card: dict, a: float, b: float) -> dict:
    out = {**dict.fromkeys(F, 0), "wait": []}
    for k, d in card["days"].items():
        if a <= datetime.strptime(k, "%Y-%m-%d").timestamp() + DAY / 2 < b:
            for f in F:
                out[f] += d[f]
            out["wait"] += d["wait"]
    return out


def _span(m: float) -> str:
    return f"{m:.0f} dakika" if m < 90 else f"{m / 60:.0f} saat" if m < 2880 else f"{m / 1440:.0f} gün"


def read_signs(card: dict, now: float) -> dict:
    """-> {"facts": [...], "signs": [{"id", "mood", "text"}], "enough": bool}"""
    n = _sum(card, now - NEW * DAY, now + DAY)
    start = max(card["since"], now - (NEW + OLD) * DAY)
    weeks = (now - NEW * DAY - start) / (7 * DAY)
    o = _sum(card, start - DAY, now - NEW * DAY)
    facts, signs = [], []
    add = lambda i, mood, text: signs.append({"id": i, "mood": mood, "text": text})
    if n["his"] + n["mine"]:
        facts.append(f"Son iki haftada o {n['his']}, sen {n['mine']} mesaj yazmışsın")
    if n["hs"] + n["ms"] >= 3:
        facts.append(f"{n['hs'] + n['ms']} konuşmanın {n['hs']} tanesini o başlatmış")
    if len(n["wait"]) >= 5:
        facts.append(f"Sana genelde {_span(median(n['wait']))} içinde cevap veriyor")
    enough = weeks >= 2 and o["his"] >= 20
    if enough:
        a, b, ma, mb = o["his"] / weeks, n["his"] / 2, o["mine"] / weeks, n["mine"] / 2
        nums = f"haftada {a:.0f} mesajdan {b:.0f} mesaja"
        if b <= a * .55:
            if mb <= ma * .6:
                add("ikiniz", "", f"İkiniz de daha az yazışıyorsunuz: o {nums} inmiş, sen {ma:.0f}'dan {mb:.0f}'a")
            else:
                add("azaldi", "kotu", f"Sana eskisinden az yazıyor: {nums} inmiş, sen aynı tempodasın")
        elif b >= a * 1.8 and n["his"] >= 20:
            add("artti", "iyi", f"Sana eskisinden çok yazıyor: {nums} çıkmış")
        if len(n["wait"]) >= 5 and len(o["wait"]) >= 8 and median(n["wait"]) >= max(60, 3 * median(o["wait"])):
            add("gec", "kotu", f"Cevapları gecikmiş: eskiden {_span(median(o['wait']))}, şimdi {_span(median(n['wait']))}")
        so, sn = o["hs"] + o["ms"], n["hs"] + n["ms"]
        if so >= 6 and sn >= 4 and o["hs"] / so >= .35 and n["hs"] / sn <= .15:
            add("baslatmiyor", "kotu", f"Artık konuşmayı hep sen başlatıyorsun: son {sn} konuşmanın {n['ms']} tanesi senden")
    w = _sum(card, now - (NEW + OLD) * DAY, now + DAY)
    if w["hs"] >= 5 and w["ask"] / w["hs"] >= .6 and w["care"] / w["hs"] <= .25:
        add("istek", "kotu", f"Daha çok bir şey isterken yazıyor: açtığı {w['hs']} konuşmanın {w['ask']} tanesinde istek var, " + (f"yalnızca {w['care']} tanesinde hâlini sormuş" if w["care"] else "hiçbirinde hâlini sormamış"))
    elif w["hs"] >= 5 and w["care"] / w["hs"] >= .5:
        add("ilgili", "iyi", f"Seni merak ediyor: açtığı {w['hs']} konuşmanın {w['care']} tanesinde hâlini sormuş")
    if card.get("open", 0) >= 2 and now - card.get("open_ts", now) > 2 * DAY:
        add("cevapsiz", "kotu", f"Son {card['open']} mesajın {(now - card['open_ts']) / DAY:.0f} gündür cevapsız")
    return {"facts": facts, "signs": signs, "enough": enough}


class Relations:
    def __init__(self, app, clock=time.time):
        self.app, self.clock, self._path = app, clock, app.cfg.data / "iliski.json"
        raw = read_json(self._path, {})
        self.cards: dict[str, dict] = {k: c for k, c in raw.items() if isinstance(c, dict) and {"name", "kind", "days", "since"} <= c.keys()} if isinstance(raw, dict) else {}

    def save(self) -> None:
        write_json(self._path, self.cards)
        self.app.bus.publish("people.changed", {}, src="iliski")

    async def look(self, kind: str, chat: str, track: bool = False) -> tuple[str, dict]:
        """Sohbeti okur, sayıları günceller. Takip edilmeyen kişi için sonuç saklanmaz."""
        old = next((c for c in self.cards.values() if c["kind"] == kind and fold(c["name"]) == fold(chat)), None)
        name, msgs = await self.app.accounts.read(kind, chat, screens=14 if old and old.get("last") else 45, limit=250 if old and old.get("last") else 900)
        ppl = {m["who"] for m in msgs if not m["mine"] and m["who"]}
        if len(ppl) > 1:
            raise ValueError(f"“{name}” bir grup; bu yalnızca ikili sohbetlerde anlamlı.")
        if not any(m["ts"] for m in msgs):
            raise ValueError("Bu sohbette mesaj tarihlerini okuyamadım; tarih olmadan karşılaştırma yapılamaz. Instagram tarih göstermediği için şimdilik yalnızca WhatsApp.")
        key = f"{kind}:{fold(name)}"
        card = self.cards.get(key) or {"name": name, "kind": kind, "days": {}, "told": {}}
        fold_in(card, [(m["mine"], m["text"], m["ts"]) for m in msgs])
        card["seen"] = self.clock()
        if track or key in self.cards:
            if key not in self.cards and len(self.cards) >= MAX:
                raise ValueError(f"En çok {MAX} kişi takip edilebilir; önce birini çıkar.")
            self.cards[key] = card
            self.save()
        return name, read_signs(card, self.clock())

    def nudge(self, card: dict) -> str | None:
        """Yeni bir işaret varsa tek cümlelik uyarı. Aynı kişi için iki haftada bir."""
        now, told = self.clock(), card.setdefault("told", {})
        if told and now - max(told.values()) < QUIET:
            return None
        new = [s for s in read_signs(card, now)["signs"] if s["mood"] and now - told.get(s["id"], 0) > 3 * QUIET]
        if not new:
            return None
        s = sorted(new, key=lambda s: s["mood"] != "kotu")[0]
        told[s["id"]] = now
        return f"{card['name']} hakkında bir şey fark ettim. {s['text']}." + (" Yoğun da olabilir, tek başına kötüye yorma." if s["mood"] == "kotu" else "")

    async def tick(self) -> None:
        a = self.app.accounts
        for c in list(self.cards.values()):
            k = c["kind"]
            if a.state.get(k) != "hazir" or self.clock() - c.get("seen", 0) < EVERY:
                continue
            row = next((x for x in a.chats[k] if x["name"] == c["name"]), None)
            if row and row["unread"]:                            # açarsam karşı tarafta okundu görünür; sen okuyana kadar beklerim
                continue
            try:
                await self.look(k, c["name"])
            except (ValueError, PrivacyBlocked) as e:
                c["seen"] = self.clock() - EVERY + 3600          # bir saat sonra yeniden
                log.info("ilişki takibi: %s", e)
                continue
            if t := self.nudge(c):
                self.app.assistant.say(t, classes={"contact"})
                self.save()
            return                                               # turda bir kişi: peş peşe sohbet açılmaz

    async def loop(self) -> None:
        while True:
            await asyncio.sleep(300)
            try:
                await self.tick()
            except Exception:
                log.exception("ilişki takibi")

    def view(self) -> list[dict]:
        now = self.clock()
        return [{"key": k, "name": c["name"], "kind": c["kind"], "seen": c.get("seen"), **read_signs(c, now)} for k, c in sorted(self.cards.items(), key=lambda x: fold(x[1]["name"]))]


def tell(name: str, r: dict) -> str:
    out = [f"- {s['text']}" for s in r["signs"]] + [f"- {f}" for f in r["facts"]]
    end = "" if r["enough"] else "\n\nEskiyle karşılaştırmak için henüz yeterli geçmiş yok; takip ettikçe netleşir."
    calm = "" if any(s["mood"] == "kotu" for s in r["signs"]) or not r["enough"] else "\n\nBelirgin bir uzaklaşma görünmüyor."
    return f"**{name}**\n" + ("\n".join(out) or "- Son iki haftada yazışma yok") + calm + end + "\n\nBunlar yalnızca sayım; niyetini bilemem."


def register(app) -> None:
    r = app.relations = Relations(app)

    async def boot():
        app.spawn(r.loop())
    app.starts.append(boot)

    async def ask(kisi: str) -> str:
        try:
            return tell(*await r.look("whatsapp", kisi))
        except (ValueError, PrivacyBlocked) as e:
            raise ToolError(str(e)) from None

    async def track(kisi: str) -> str:
        try:
            name, s = await r.look("whatsapp", kisi, track=True)
        except (ValueError, PrivacyBlocked) as e:
            raise ToolError(str(e)) from None
        return f"{name} takipte. Günde bir kez bakar, bir değişiklik görürsem söylerim.\n\n" + tell(name, s)

    async def everyone() -> str:
        if not r.cards:
            return "Takip ettiğim kimse yok. “Ece'yi takip et” yaz ya da Panel > Köprüler'de sohbetin yanındaki Takip et'e bas."
        v = r.view()
        bad = [x for x in v if any(s["mood"] == "kotu" for s in x["signs"])]
        good = [x for x in v if x not in bad and any(s["mood"] == "iyi" for s in x["signs"])]
        rest = [x["name"] for x in v if x not in bad and x not in good]
        row = lambda x, m: f"- **{x['name']}:** " + ". ".join(s["text"] for s in x["signs"] if s["mood"] == m)
        return "\n".join([*(["Dikkatimi çekenler:"] + [row(x, "kotu") for x in bad] if bad else ["Senden uzaklaşan kimse görünmüyor."]),
                          *(["", "İyi gidenler:"] + [row(x, "iyi") for x in good] if good else []), *(["", "Değişiklik yok ya da veri az: " + ", ".join(rest)] if rest else []), "", "Bunlar yalnızca sayım; niyetlerini bilemem."])
    who = {"kisi": ("string", "WhatsApp'taki adı")}
    n = r"(.+?)(?:['’]\w+)?"
    y = frozenset({"contact"})
    app.tools.add(
        Tool("iliskiler", "Takip edilen kişilerden kimlerin uzaklaştığını ya da yalnızca bir şey isterken yazdığını sayılarla söyler", everyone, None, says=((r"(?:kim(?:ler)? (?:benden uzaklaş\w+|bana (?:daha )?az yazıyor|beni kullanıyor)|insanları değerlendir|ilişkilerim nasıl|arkadaşlarımı değerlendir)[.!?]*", lambda m: {}),), hint=r"kullaniyor|uzaklas|iliski|ilgi", yields=y),
        Tool("iliski_bak", "Bir kişinin kullanıcıya ilgisi azalmış mı, yalnızca bir şey isterken mi yazıyor: WhatsApp sohbetini okuyup sayar", ask, "msg.read", who, ("kisi",),
             ((n + r" (?:beni kullanıyor mu|benden uzaklaş(?:ıyor|tı) mı|bana (?:daha )?az mı yazıyor|(?:bana )?ilgisi azal(?:dı|mış) mı|benimle ilgileniyor mu|bana değer veriyor mu)[.!?]*", lambda m: {"kisi": m[1]}), (n + r" ile aramız nasıl[.!?]*", lambda m: {"kisi": m[1]})), hint=r"kullaniyor|uzaklas|ilgi|aramiz|deger ver", yields=y),
        Tool("iliski_takip", "Bir WhatsApp kişisini ilişki takibine alır", track, "msg.read", who, ("kisi",), ((n + r"(?:[yi]?[iıuü])? takip et[.!?]*", lambda m: {"kisi": m[1]}),), hint=r"takip et", yields=y))

    async def view(d):
        return {"items": r.view(), "max": MAX}

    async def do_track(d):
        if not await app.perms.allow("msg.read", "user", "Sohbet günde bir kez açılıp sayılacak."):
            raise ValueError("Mesaj okuma izni kapalı.")
        name, s = await r.look(str(d.get("kind", "whatsapp")), str(d["chat"]), track=True)
        return {"name": name, **s}

    async def drop(d):
        r.cards.pop(str(d["key"]), None)
        r.save()
    for name, f in (("view", view), ("track", do_track), ("drop", drop)):
        app.command(f"relation.{name}", f)
