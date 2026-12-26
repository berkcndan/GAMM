"""Anı Odası: herkes bir dal. Soruları ("Ece beni seviyor mu") karttaki işaretlerle, hüküm vermeden cevaplar."""
from __future__ import annotations

import re

from ..core.privacy import PrivacyBlocked
from ..core.text import fold
from ..core.tools import Tool, ToolError
from .bag import LEVELS

SURE = {"az": "Az mesaja baktım, tahminim zayıf.", "orta": "Orta güvende bir tahmin.", "iyi": "Epey mesaja dayanıyor, yine de tahmin."}
FIELDS = ("close", "level", "match", "sure", "summary", "sevgi", "mesafe", "baski", "ortak", "surtusme", "memories", "why", "fit", "trend", "read", "ts")


def blend(cards: list[dict]) -> dict:
    """Birlikte okunana kadar: yakınlık ve uyum mesaj sayısına göre ortalanır, işaretler ve anılar toplanır."""
    w = [max(1, c["character"].get("from", 1)) for c in cards]
    avg = lambda f: round(sum(c["bond"][f] * n for c, n in zip(cards, w)) / sum(w))
    where = {"whatsapp": "WhatsApp", "instagram": "Instagram", "discord": "Discord"}
    join = lambda get, key: list({fold(key(x)): x for c in cards for x in get(c)}.values())
    out = {f: join(lambda c, f=f: c["bond"].get(f) or [], lambda x: x["text"]) for f in ("sevgi", "mesafe", "baski", "ortak", "surtusme", "memories")}
    read: dict = {}
    for c in cards:
        for k, v in (c["bond"].get("read") or {}).items():
            read[k] = read.get(k, 0) + v if isinstance(v, (int, float)) else v
    v = avg("close")
    return {**out, "close": v, "match": avg("match"), "level": next(t for n, t in LEVELS if v >= n), "read": read, "waiting": True,
            "traits": join(lambda c: c["character"]["traits"], lambda x: x["title"])[:8],
            **{f: [f"{where.get(c['source'], c['source'])}: {x}" for c in cards for x in (c["bond"].get(f) or [])] for f in ("why", "fit")},
            "stats": [f"{where.get(c['source'], c['source'])}: {x}" for c in cards for x in c["character"].get("stats", [])]}


def register(app) -> None:
    def branches() -> list[dict]:
        ppl, out = app.people, []
        for k, c in ppl.cards.items():
            if ppl.root(k) != k:
                continue
            all_ = [ppl.cards[x] for x in ppl.group(k)]
            full = [x for x in all_ if x.get("character") and x.get("bond")]
            if not full:
                continue
            b, ch = (c["bond"], c["character"]) if c in full else (full[0]["bond"], full[0]["character"])
            row = {"key": k, "name": c["name"], "source": c["source"], **{x: b.get(x, [] if x in ("why", "fit", "trend") else {} if x == "read" else "") for x in FIELDS},
                   "traits": ch["traits"], "tip": ch.get("tip", ""), "checked": ch.get("checked", True), "stats": ch.get("stats", []), "note": c["note"], "waiting": False,
                   "mine": [m for x in all_ for m in x.get("memories", [])], "accounts": [{"key": y, "name": x["name"], "source": x["source"]} for y, x in zip(ppl.group(k), all_)]}
            if len(full) > 1 and not c.get("joint"):             # henüz birlikte okunmadı: iki değerlendirme yan yana toplanır
                row |= blend(full)
            out.append(row)
        return sorted(out, key=lambda x: -x["close"])

    def known(ad: str) -> bool:
        a = fold(ad).strip()
        return len(a) > 2 and any(re.search(rf"\b{re.escape(a)}", fold(n)) for n in [*(c["name"] for c in app.people.cards.values()), *(c["name"] for k in app.accounts.chats for c in app.accounts.chats[k])])

    async def get(ad: str) -> dict:
        find = lambda: [b for b in branches() if any(re.search(rf"\b{re.escape(fold(ad).strip())}", fold(x["name"])) for x in b["accounts"])]
        if not (hit := find()):
            try:
                await app.accounts.look(ad)
            except (ValueError, PrivacyBlocked) as e:
                raise ToolError(str(e)) from None
            hit = find()
        if not hit:
            raise ToolError(f"“{ad}” için dal oluşturamadım")
        if len(hit) > 1 and fold(hit[0]["name"]) != fold(ad).strip():
            raise ToolError("birden çok kişi eşleşti, tam adını yaz: " + ", ".join(b["name"] for b in hit[:5]))
        return next((b for b in hit if fold(b["name"]) == fold(ad).strip()), hit[0])

    row = lambda xs: "\n".join(f"- {x['text']} ({x['n']} mesajda)" for x in xs)

    async def ask(kisi: str, soru: str) -> str:
        b = await get(kisi)
        n, end = b["name"], f"\n\n{SURE[b['sure']]}"
        if soru == "sevgi":
            head = f"{n} seni içinden seviyor mu, bunu mesajdan kimse bilemez. Gördüğüm işaretler:\n"
            return head + (row(b["sevgi"]) or "- Belirgin bir ilgi işareti bulamadım") + ("\n\nMesafe koyduğu yerler:\n" + row(b["mesafe"]) if b["mesafe"] else "") + end
        if soru == "baski":
            return (f"{n} ile yazışmanda baskı sayılabilecek davranışlar gördüm:\n{row(b['baski'])}\n\nBunlar kasıtlı olmayabilir; bir kez açıkça konuşmak iyi olur." if b["baski"] else
                    f"Baktığım mesajlarda {n} tarafından belirgin bir manipülasyon işareti görmedim. Bu, hiç olmadığı anlamına gelmez.") + end
        if soru == "uyum":
            return f"{n} ile uyumunuz yaklaşık {b['match']}/100" + (f": {', '.join(b['fit'])}." if b["fit"] else ".") + (f"\nOrtak yönleriniz:\n{row(b['ortak'])}" if b["ortak"] else "") + (f"\nAnlaşamadıklarınız:\n{row(b['surtusme'])}" if b["surtusme"] else "") + end
        return f"{n}: {b['level'].lower()}, yaklaşık {b['close']}/100." + (f" {b['summary']}" if b["summary"] else "") + ("\nNeye göre:\n" + "\n".join(f"- {w}" for w in b["why"]) if b["why"] else "") + ("\nZamanla:\n" + "\n".join(f"- {t['text']}" for t in b["trend"]) if b["trend"] else "") + end

    def top() -> str:
        bs = branches()
        return "Sana en yakın görünenler:\n" + "\n".join(f"{i}. {b['name']}: {b['level'].lower()} ({b['close']}/100)" for i, b in enumerate(bs[:7], 1)) if bs else "Anı Odası boş. “Kişi havuzu oluştur” de, WhatsApp ve Instagram'daki insanlarla dallansın."

    def opened(kisi: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "anilar", "arg": {"name": kisi} if kisi else None}, src="ani")
        return "Anı Odası'nı açtım."

    async def remember(kisi: str, ani: str) -> str:
        b = await get(kisi)
        add(b["key"], ani)
        return f"{b['name']} dalına astım."

    def add(key: str, text: str) -> None:
        c = app.people.cards[key]
        text = " ".join(text.split())[:200]
        if text:
            c["memories"] = [text, *(m for m in c.get("memories", []) if m != text)][:60]
            app.people.save()
    y, who = frozenset({"contact"}), {"kisi": ("string", "Kişinin adı")}
    say = lambda pat, q: (rf"(.+?)(?:['’]\w+)? (?:sence )?{pat}[.!?]*", lambda m: {"kisi": m[1], "soru": q} if known(m[1]) else None)
    app.tools.add(
        Tool("ani_odasi", "", opened, None, {"kisi": ("string", "")}, (), ((r"(?:anı|hatıra) (?:odası(?:nı)?|dal(?:ı|ları)(?:nı)?|ağacı(?:nı)?)(?: (?:aç|göster))?[.!?]*", lambda m: {}),
             (r"(.+?)(?:['’]?n?[ıiuü]n) dalını (?:aç|göster)[.!?]*", lambda m: {"kisi": m[1]})), model=False),
        Tool("bag_sor", "Bir kişinin kullanıcıya yakınlığı, uyumu, ilgi ya da baskı işaretleri", ask, None, {**who, "soru": ("string", "sevgi, baski, uyum ya da yakinlik")}, ("kisi", "soru"),
             (say(r"beni (?:seviyor|gerçekten seviyor|önemsiyor) mu", "sevgi"), say(r"(?:beni )?(?:manipüle ediyor|manipüle etmeye çalışıyor|kandırıyor|yönlendiriyor) mu", "baski"),
              say(r"(?:ile|la|le) (?:uyumlu muyuz|uyumumuz (?:nasıl|kaç|ne)|anlaşabilir miyiz)", "uyum"), say(r"(?:bana|benimle) ne kadar yakın", "yakinlik"), say(r"benim için nasıl (?:biri|birisi)", "yakinlik")),
             hint=r"seviyor|manipul|uyum|yakinlik|(?:bana|benimle|kim).{0,20}yakin|onems", yields=y),
        Tool("en_yakinlar", "Kullanıcıya en yakın görünen kişileri sıralar", top, None, says=((r"(?:bana )?en yakın(?:ım|larım| olan(?:lar)?)? kim(?:ler)?[.!?]*", lambda m: {}),), hint=r"en yakin(?:im|lar| kim| arkadas| dost| olan)|kim.{0,20}en yakin", yields=y),
        Tool("ani_ekle", "Bir kişinin dalına kullanıcının anlattığı anıyı asar", remember, "note.write", {**who, "ani": ("string", "Kısa anı")}, ("kisi", "ani"),
             ((r"(.+?)(?:['’]?n?[ıiuü]n) dalına (?:şunu )?(?:ekle|as|yaz)\s*[:,]\s*(.+)", lambda m: {"kisi": m[1], "ani": m[2]}),), hint=r"\bani\b|dalina"))
    order = {"bag_sor": 0, "ani_odasi": 0}                       # "Ece benim için nasıl biri", genel "nasıl biri" kalıbından önce denenir
    app.tools._says.sort(key=lambda x: order.get(x[2].name, 1))

    async def view(d):
        two = app.people.alike()
        return {"branches": branches(), "pool": app.pool.view(), "sources": [k for k in app.accounts.on if app.accounts.on[k]],
                "alike": [{"key": k, "name": app.people.cards[k]["name"], "source": app.people.cards[k]["source"]} for k in two] if two else None}

    async def merge(d):
        root = app.people.merge(str(d["a"]), str(d["b"]))
        return {"key": root, "name": app.people.cards[root]["name"], "reading": app.pool.join(root)}

    async def split(d):
        app.people.split(str(d["key"]))

    async def differ(d):
        c = app.people.cards[str(d["a"])]
        c["differ"] = [*c.get("differ", []), str(d["b"])][-50:]
        app.people.save()

    async def note(d):
        add(str(d["key"]), str(d["text"]))

    async def drop(d):
        c = app.people.cards[str(d["key"])]
        if "own" in d:
            for k in app.people.group(str(d["key"])):
                x = app.people.cards[k]
                x["memories"] = [m for m in x.get("memories", []) if m != d["own"]]
        else:
            for k in app.people.group(str(d["key"])):
                if b := app.people.cards[k].get("bond"):
                    b["memories"] = [m for m in b["memories"] if m["text"] != d["text"]]
        app.people.save()

    async def renew(d):
        c = app.people.cards[str(d["key"])]
        if c["source"] not in app.accounts.on:
            raise ValueError("Bu kişiyi geldiği köprüden yeniden inceleyebilirsin.")
        await app.accounts.inspect(c["source"], c["name"])
    for n, f in (("view", view), ("add", note), ("drop", drop), ("renew", renew), ("merge", merge), ("split", split), ("differ", differ)):
        app.command(f"memory_room.{n}", f)
