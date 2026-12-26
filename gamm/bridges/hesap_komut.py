"""Hesap köprüsünün komutları ve araçları: okunmamışlar, özet, "nasıl biri", taslak, onaylı gönderim."""
from __future__ import annotations

from ..core.privacy import PrivacyBlocked
from ..core.text import fold
from ..core.tools import Tool, ToolError
from ..memory.duygu import Msg
from ..memory.karakter import lines, study
from .common import draft, summarize
from .hesap import SITES, Accounts


def register(app) -> None:
    a = app.accounts = Accounts(app)
    app.stops.append(a.close_all)
    for k, (label, _) in SITES.items():
        app.checks.append((k, label, lambda k=k: a.problem(k)))

    async def on_privacy(ev):
        for k in SITES:                                          # kilit ya da geri alınan izin: pencere hemen kapanır
            if k in a.win and not {"account"} <= app.gate.granted(k):
                await a.close(k, "izin geri alındı, pencere kapatıldı")

    async def boot():
        app.bus.on("privacy.changed", handler=on_privacy, name="hesap")
    app.starts.append(boot)

    def friendly(fn):
        async def run(*args, **kw):
            try:
                return await fn(*args, **kw)
            except (ValueError, PrivacyBlocked) as e:
                raise ToolError(str(e)) from None
        return run

    @friendly
    async def unread(uygulama: str) -> str:
        k = fold(uygulama)
        await a.ready(k)
        new = [c for c in a.chats[k] if c["unread"]]
        return f"{SITES[k][0]}: " + (", ".join(c["name"] + (f" ({c['unread']})" if k == "whatsapp" else "") for c in new[:20]) + " yazmış." if new else "okunmamış mesaj yok.")

    @friendly
    async def summary(uygulama: str, kisi: str) -> str:
        k = fold(uygulama)
        name, msgs = await a.read(k, kisi)
        return await summarize(app, a.text(msgs), f"{SITES[k][0]}, {name}")

    async def gather(k: str, chat: str) -> tuple[str, list[Msg]]:
        """Sohbeti derinlemesine okur; çıkartma, emoji ve tepkileriyle birlikte. +18 çıkartmalar hiç yokmuş gibi atlanır."""
        look: dict = {}
        name, msgs = await a.read(k, chat, screens=48, limit=560, look=look)
        seen = await app.stickers.learn(list(look.values())) if look else {}
        out = []
        for m in msgs:
            s = seen.get(m["id"], {}) if m["kind"] == "cikartma" else {}
            if s.get("skip"):
                continue
            text = f"[çıkartma: {s['text']}]" if s.get("text") else m["text"]
            out.append(Msg("Ben" if m["mine"] else m["who"] or name, text, m["ts"], "medya" if m["text"] == "[medya]" else m["kind"], tuple(m["react"]), s.get("mood", "")))
        return name, out

    async def inspect(k: str, chat: str, who: str = "", patience: float = 45) -> dict:
        key = next((key for key, c in app.people.cards.items() if c["source"] == k and fold(c["name"]) == fold(chat)), None)
        if not who and key and len(app.people.group(key)) > 1:   # birleştirilmiş kişi hep bütün hesaplarıyla değerlendirilir
            return await joint(app.people.root(key), patience)
        _, out = await gather(k, chat)
        return await study(app, k, out, who, patience)

    async def joint(root: str, patience: float = 45) -> dict:
        """Aynı kişinin bütün hesaplarındaki mesajları tek yazışma gibi değerlendirir."""
        ppl = app.people
        main, msgs, used = ppl.cards[root], [], []
        for key in ppl.group(root):
            c = ppl.cards[key]
            if c["source"] not in SITES or not a.on[c["source"]]:
                continue
            try:
                name, got = await gather(c["source"], c["name"])
            except ValueError as e:
                if key == root:
                    raise
                a.app.bus.publish("pool.changed", {**app.pool.view(), "note": f"{c['name']}: {e}"}, src="hesap")
                continue
            got = [m._replace(who=main["name"]) if m.who != "Ben" else m for m in got]
            msgs = msgs + got if any(m.ts for m in got) else got + msgs      # zamanı bilinmeyenler (Instagram) öne: son dönem hesabı zamanlı olandan
            used.append(key)
        if len(used) < 2:
            raise ValueError("İki hesabı birlikte okuyamadım; WhatsApp ve Instagram'ın ikisi de bağlı olmalı.")
        main.setdefault("solo", {k: main.get(k) for k in ("character", "bond")})      # ayırırsan eski hâline dönebilsin
        r = await study(app, main["source"], msgs, main["name"], patience)
        main["joint"] = sorted(used)
        ppl.save()
        return r

    async def look(ad: str) -> dict:
        """Kişiyi bağlı hesaplarda arar: önce listesinde adı görünen, sonra diğerleri."""
        up = [k for k in SITES if a.on[k] and a.state[k] == "hazir"] or ["whatsapp"]
        up.sort(key=lambda k: not any(fold(ad).strip() in fold(c["name"]) for c in a.chats[k]))
        why = None
        for k in up:
            try:
                return await inspect(k, ad)
            except ValueError as e:
                why = why or e
        raise why

    a.inspect, a.joint, a.look = inspect, joint, look

    @friendly
    async def person(uygulama: str, kisi: str) -> str:
        r = await inspect(fold(uygulama), kisi)
        if r.get("choose"):
            raise ToolError("bu bir grup; Köprüler panelinden kişiyi seç")
        tag = {"veri": "sayım", "cikarim": "tahmin"}
        return f"**{r['name']}**\n" + "\n".join(f"- {x['text']} ({tag[x['tag']]})" for x in lines(r))

    @friendly
    async def send(uygulama: str, kisi: str, metin: str) -> str:
        return f"{await a.deliver(fold(uygulama), kisi, metin)} kişisine gönderildi."

    who = {"uygulama": ("string", "whatsapp ya da instagram"), "kisi": ("string", "Sohbetin adı")}
    app_ = r"(whatsapp|instagram)(?:['’]?\w*)?"
    low = lambda s: s.lower()
    app.tools.add(
        Tool("okunmamis_mesajlar", "WhatsApp ya da Instagram'da kimlerin yazdığını söyler (sohbet açmaz)", unread, "msg.read", {"uygulama": who["uygulama"]}, ("uygulama",),
             ((app_ + r" (?:mesajlarım|mesajlar|mesaj var mı|kim yazmış|kimler yazmış|yeni ne var)[.!?]*", lambda m: {"uygulama": low(m[1])}),), hint=r"whatsapp|instagram|mesaj", yields=frozenset({"contact"})),
        Tool("sohbet_ozeti", "Kullanıcının WhatsApp/Instagram sohbetini açar ve özetler (okundu olur)", summary, "msg.read", who, ("uygulama", "kisi"),
             ((app_ + r"\s+(.+?)(?:['’]\w+)?(?: sohbetini| ile konuşmamı)? özetle[.!?]*", lambda m: {"uygulama": low(m[1]), "kisi": m[2]}),), hint=r"whatsapp|instagram", yields=frozenset({"chat", "contact"})),
        Tool("nasil_biri", "Bir kişinin WhatsApp/Instagram sohbetini okuyup iletişim tarzını çıkarır", person, "msg.read", who, ("uygulama", "kisi"),
             ((app_ + r"\s+(.+?)(?:['’]\w+)? nasıl (?:biri|birisi)[.!?]*", lambda m: {"uygulama": low(m[1]), "kisi": m[2]}),), hint=r"nasil biri|karakter|kisilig", yields=frozenset({"chat", "contact"})),
        Tool("sohbete_gonder", "WhatsApp/Instagram'da mesaj gönderir; kullanıcı her seferinde onaylar", send, "msg.send", {**who, "metin": ("string", "Gönderilecek metin")}, ("uygulama", "kisi", "metin"),
             ((app_ + r"\s+(.+?)(?:['’]\w+)? yaz\s*[:,]\s*(.+)", lambda m: {"uygulama": low(m[1]), "kisi": m[2], "metin": m[3].strip()}),
              (r"(?!.*köşe|bana |buraya |şuraya |deftere |nota |notlara |kendime |listeye |not )(.{2,40}?)['’]?[yn]?[ea]\s+(?:whatsapp['’]?(?:tan|dan)?\s+)?(?:şunu\s+|mesaj\s+)?(?:yaz|at|gönder)\s*[:,]\s*(.+)", lambda m: {"uygulama": "whatsapp", "kisi": m[1], "metin": m[2].strip()})), hint=r"whatsapp|instagram|mesaj (?:at|yaz|gonder)|\w['’]?[yn]?[ea] .*\b(?:soyle|haber ver|yaz|de|gonder|ilet)\b",
             detail=lambda x: f"{x['uygulama'].capitalize()} · {x['kisi']} sohbetine gidecek:\n{x['metin']}"))

    def kind(d) -> str:
        if d.get("kind") not in SITES:
            raise ValueError("bilinmeyen hesap")
        return d["kind"]

    async def view(d):
        return a.view()

    async def enable(d):
        k, on = kind(d), bool(d["on"])
        if on:                                                   # onay penceresi beklerken arayüz kilitlenmesin
            app.spawn(a.enable(k, True))
        else:
            await a.enable(k, False)

    async def show(d):
        await a.open(kind(d))

    async def forget(d):
        k = kind(d)
        if await app.perms.allow("memory.delete", "user", f"{SITES[k][0]} oturumu bu bilgisayardan silinecek. Telefonundaki “Bağlı cihazlar” listesinden de kaldırman iyi olur."):
            await a.forget(k)

    async def reading(d):
        if not await app.perms.allow("msg.read", "user", "Sohbet açılıp okunacak."):
            raise ValueError("Mesaj okuma izni kapalı.")
        return await a.read(kind(d), str(d["chat"]))

    async def summ(d):
        name, msgs = await reading(d)
        return await summarize(app, a.text(msgs), f"{SITES[d['kind']][0]}, {name}")

    async def study_(d):
        if not await app.perms.allow("msg.read", "user", "Sohbet açılıp okunacak."):
            raise ValueError("Mesaj okuma izni kapalı.")
        return await inspect(kind(d), str(d["chat"]), str(d.get("who", "")))

    async def write(d):
        return await draft(app, a.text((await reading(d))[1][-25:]), str(d.get("ask", "")))

    async def do_send(d):
        k, chat, text = kind(d), str(d["chat"]), str(d["text"]).strip()[:4000]
        if not text:
            raise ValueError("Mesaj boş.")
        if not await app.perms.allow("msg.send", "user", f"{SITES[k][0]} · {chat}", preview=text, kind="send"):
            return False
        await a.deliver(k, chat, text)
        return True
    for n, f in (("view", view), ("enable", enable), ("show", show), ("forget", forget), ("summary", summ), ("study", study_), ("draft", write), ("send", do_send)):
        app.command(f"account.{n}", f)
