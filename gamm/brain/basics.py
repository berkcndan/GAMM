"""Temel araçlar: not, hafıza, kamera, panel, kilit, saat. Hepsi modelsiz ve internetsiz çalışır."""
from __future__ import annotations

import re
import time

from ..core.text import shared, stems
from ..core.tools import Tool, ToolError
from ..memory import learn
from ..memory.profile import subject

PANELS = {"arşiv": "arsiv", "hafıza": "hafiza", "not": "hafiza", "kişi": "kisiler", "köprü": "kopruler", "kişilik": "gamm",
          "küre": "gamm", "gizlilik": "gizlilik", "izin": "gizlilik", "ayar": "gizlilik"}

BARE = re.compile(r"(?:gamm[, ]+)?(?:tamam |hadi )?(?:(?:bunu|şunu|onu|bunları|son (?:dediğimi|söylediğimi|konuştuğumuzu)|(?:az önce |demin )?(?:dediğimi|söylediğimi|dediklerimi|söylediklerimi|konuştuğumuzu|konuştuklarımızı)) )?unut(?:ur musun|sana|abilirsin)?(?: gitsin| bunu| onu| şunu)?[.!?]*", re.I)


def register(app) -> None:
    bus, archive, profile, perms = app.bus, app.archive, app.profile, app.perms

    def note(metin: str, tur: str = "not") -> str:
        kind = "decision" if tur.startswith("karar") else "note"
        archive.add_note(metin, kind)
        bus.publish("memory.changed", {"what": "notes"}, src="memory")
        return "Karar olarak kaydettim." if kind == "decision" else "Not aldım."

    def remember(bilgi: str) -> str:
        found = [k for k, _ in learn.extract(bilgi) if k != "name"]
        profile.learn(found[0] if found else "fact", bilgi, source="told")
        return "Aklımda."

    async def erase(cards: list, notes: list, talk: list, learnt: list = ()) -> str:
        lines = [c["text"] for c in cards] + [f"{x['q']}: {x['text']}" for x in learnt] + [n["text"] for n in notes] + [f"{'Sen' if m['role'] == 'user' else 'GAMM'}: {m['text']}" for m in talk]
        more = f"\n… ve {len(lines) - 12} kayıt daha" if len(lines) > 12 else ""
        if not await perms.allow("memory.delete", "user", "Kalıcı olarak silinecek:\n" + "\n".join(f"• {t[:120]}" for t in lines[:12]) + more):
            return "Silmedim; silmem için ekrandaki onaya basman gerekiyor."
        for c in cards:
            profile.remove(c["id"])
        for n in notes:
            archive.delete_note(n["id"])
        archive.delete_messages([m["id"] for m in talk])
        if learnt:
            app.learned.forget(lambda t: t in {f"{x['q']} {x['text']}" for x in learnt})
        bus.publish("memory.changed", {"what": "notes"}, src="memory")
        if talk:
            bus.publish("ui.command", {"name": "chat.reload", "session": app.assistant.session}, src="memory")
        return f"Unuttum. {len(lines)} kayıt silindi."

    async def forget(ne: str) -> str:
        subj = subject(ne)
        if not subj:
            raise ToolError("neyi unutacağımı anlamadım")
        match = lambda t: shared(subj, stems(t)) == len(subj)
        cards = [c for c in profile.cards if match(c["text"])]
        notes = [n for n in archive.notes(1000) if match(n["text"])]
        now = archive.messages(app.assistant.session, 1) if app.assistant.session else []      # "… unut" cümlesinin kendisi
        talk = [{**h, "role": h["kind"]} for h in archive.search(ne, 60) if h["src"] == "message" and match(h["text"]) and h["id"] not in {m["id"] for m in now}]
        learnt = [x for x in app.learned.items if match(f"{x['q']} {x['text']}")] if getattr(app, "learned", None) else []
        if not cards and not notes and not talk and not learnt:
            return "Bununla ilgili bir kayıt bulamadım; aklımda böyle bir şey yok."
        return await erase(cards, notes, talk, learnt)

    async def forget_last() -> str:
        """Düz "unut": bir önceki sözün, cevabı ve ondan öğrenilenler."""
        past = archive.messages(app.assistant.session, 40)[:-1] if app.assistant.session else []
        k = next((i for i in range(len(past) - 1, -1, -1) if past[i]["role"] == "user" and not BARE.fullmatch(past[i]["text"])), None)
        if k is None:
            return "Unutacak bir şey yok; bu sohbette önceden bir şey konuşmadık."
        talk = past[k:]
        return await erase([c for c in profile.cards if c["seen"] >= talk[0]["ts"]], [n for n in archive.notes(20) if n["ts"] >= talk[0]["ts"]], talk)

    def search(sorgu: str) -> str:
        names = {"note": "not", "decision": "karar", "user": "kullanıcı", "assistant": "GAMM", "faded": "eski bilgi"}
        hits = archive.search(sorgu, 8)
        return "\n".join(f"[{names[h['kind']]}, {time.strftime('%d.%m.%Y', time.localtime(h['ts']))}] {h['text'][:300]}"
                         for h in hits) or "Arşivde eşleşen kayıt yok."

    def camera(ac: bool) -> str:
        bus.publish("ui.command", {"name": "camera.open" if ac else "camera.close"}, src="core")
        return "Kamerayı açıyorum." if ac else "Kamerayı kapattım."

    def panel(ad: str) -> str:
        tab = next((v for k, v in PANELS.items() if ad.lower().startswith(k)), None)
        if not tab:
            raise ToolError("öyle bir panel yok")
        bus.publish("ui.command", {"name": "panel.open", "panel": tab}, src="core")
        return "Açtım."

    def lock(ac: bool) -> str:
        app.gate.set_lock(ac)
        return ("Gizlilik kilidi açık. Hiçbir şey dışarı çıkmaz, yalnızca Ollama kullanırım." if ac else
                "Gizlilik kilidi kapalı. Onay verdiğin bulut rotaları yeniden kullanılabilir.")

    def resume() -> str:
        msgs = [m for m in archive.messages(app.assistant.session, 40)[:-1]] if app.assistant.session else []
        old = msgs or next((archive.messages(s["id"], 40) for s in archive.sessions(5) if s["id"] != app.assistant.session), [])
        if not old:
            return "Devam edecek eski bir sohbet bulamadım."
        last = next((m["text"] for m in reversed(old) if m["role"] == "user" and "devam et" not in m["text"]), old[-1]["text"])
        return f"En son şunu konuşuyorduk: “{last[:200]}”. Buradan devam edebiliriz."

    arg = lambda name: lambda m: {name: m[1].strip()}
    app.tools.add(
        Tool("not_al", "Kullanıcının notunu ya da kararını kalıcı arşive yazar", note, "note.write",
             {"metin": ("string", "Kaydedilecek metin"), "tur": ("string", "not ya da karar")}, ("metin",),
             ((r"(?:not al|not et|not)\s*[:,]\s*(.+)", arg("metin")), (r"(?:şunu|bunu) not (?:al|et)\s*[:,]?\s+(.+)", arg("metin")),
              (r"(?:karar|kararım|karar aldım|karar verdim)\s*[:,]\s*(.+)", lambda m: {"metin": m[1].strip(), "tur": "karar"})),
             hint=r"\bnot\b|kaydet|\bkarar"),
        Tool("hatirla", "Kullanıcı hakkında kalıcı bir bilgi saklar", remember, "profile.write",
             {"bilgi": ("string", "Tek cümlelik bilgi")}, ("bilgi",),
             ((r"(?:hatırla|aklında tut|unutma|şunu unutma|bunu hatırla|şunu hatırla)\s*[:,]\s*(.+)", arg("bilgi")),),
             hint=r"aklinda|hatirla|unutma"),
        Tool("unut", "", forget, None, {"ne": ("string", "")}, ("ne",),
             ((r"(?:unut|şunu unut|bunu unut)\s*[:,]\s*(.+)", arg("ne")),
              (r"(?!.*(?:telefon|eşleş|asla|sakın|\bne |kim ))(.{3,100}?) unut(?:ur musun|sana|abilirsin|malısın)?[.!?]*", lambda m: None if BARE.fullmatch(m[0]) else {"ne": m[1]})), model=False),
        Tool("sonu_unut", "", forget_last, None, says=((BARE.pattern, lambda m: {}),), model=False),
        Tool("arsivde_ara", "Eski sohbet, not ve kararlarda arar", search, None, {"sorgu": ("string", "Aranacak kelimeler")}, ("sorgu",),
             hint=r"arsiv|gecen|daha once|konusmustuk|karar|\bnot|hatirliyor|ne demistim", yields=frozenset({"archive"})),
        Tool("kamera", "Kamerayı açar ya da kapatır", camera, "camera.open", {"ac": ("boolean", "true aç, false kapat")}, ("ac",),
             ((r"(?:kamerayı|kamera)\s+(?:aç|açar mısın|başlat)[.!?]*", lambda m: {"ac": True}),), hint=r"kamera",
             detail=lambda a: "Kamera açılacak. Görüntü bu bilgisayardan çıkmaz." if a["ac"] else "Kamera kapanacak."),
        Tool("kamera_kapat", "", lambda: camera(False), None,
             says=((r"(?:kamerayı|kamera)\s+(?:kapat|kapatır mısın|durdur)[.!?]*", lambda m: {}),), model=False),
        Tool("panel", "", panel, None, {"ad": ("string", "")}, ("ad",),
             ((r"(arşivi|hafızayı|notları|notlarımı|kişileri|köprüleri|kişiliği|küreyi|gizliliği|izinleri|ayarları)\s+(?:aç|göster)[.!?]*",
               arg("ad")),), model=False),
        Tool("devam", "", resume, None, says=((r"(?:kaldığımız yerden |son sohbetten )devam et(?:elim)?[.!?]*", lambda m: {}),), model=False),
        # Model gizlilik kilidine asla dokunamaz.
        Tool("kilit", "", lock, None, {"ac": ("boolean", "")}, ("ac",),
             ((r"(?:gizli mod(?:a geç|u aç)?|gizlilik kilidini aç|bulutu kapat|yerelde kal)[.!?]*", lambda m: {"ac": True}),
              (r"(?:gizli mod(?:dan çık|u kapat)|gizlilik kilidini kapat|bulutu aç)[.!?]*", lambda m: {"ac": False})), model=False),
        Tool("dur", "", lambda: "Tamam.", None, says=((r"(?:sus|dur|yeter|kes|tamam yeter|dur artık)[.!?]*", lambda m: {}),), model=False),
        Tool("saat", "", lambda: time.strftime("Saat %H:%M."), None, says=((r"saat kaç[.!?]*", lambda m: {}),), model=False),
    )
