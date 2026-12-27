"""Beat öğretmeninin danıştığı kulak: kullanıcının kalıbına bakıp en çok fark yaratacak birkaç değişikliği, nedeniyle söyler. Ses değil, yalnızca adım tablosu gider."""
from __future__ import annotations

import json

from ..core.tools import Tool
from .brain import NoRoute, find_json
from .providers import ProviderError

ROWS = {"kick": "Kick", "snare": "Snare", "clap": "Clap", "hat": "Hi-hat", "ohat": "Açık hat", "perc": "Perküsyon", "bas": "808 bas", "melodi": "Melodi"}
ASK = """Deneyimli bir beat yapımcısı ve öğretmenisin. Öğrencinin %s tarzındaki 16 adımlık kalıbı (0 boş, 1 hafif, 2 orta, 3 güçlü vuruş; bas ve melodide [vuruş, nota sırası]):
%s
Tempo %d, swing %d. Çalıcıda ne varsa o: başka enstrüman ya da eklenti önerme.
Bu kalıbı belirgin biçimde daha kaliteli yapacak en önemli 2-4 değişikliği ver. Var olan iyi şeyleri bozma. Yalnızca JSON döndür:
{"genel":"şu anki hâli için dürüst, tek cümle","oneriler":[{"baslik":"en çok 5 kelime","neden":"kulağa ne kazandırır, 1 cümle","kanal":"hat","adimlar":[[3,1],[15,2]]}]}
kanal: %s. adimlar: [adım 1-16, vuruş 0-3] çiftleri; 0 o vuruşu siler."""


def clean(j) -> dict:
    j = j if isinstance(j, dict) else {}
    text = lambda v, n: " ".join(str(v or "").replace("*", "").split())[:n]
    out = []
    for o in j.get("oneriler") or []:
        if not isinstance(o, dict) or o.get("kanal") not in ROWS:
            continue
        cells = {}
        for a in o.get("adimlar") or []:
            if isinstance(a, list) and len(a) >= 2 and all(isinstance(x, (int, float)) for x in a[:2]) and 1 <= a[0] <= 16 and 0 <= a[1] <= 3:
                cells[int(a[0]) - 1] = int(a[1])
        if cells and text(o.get("neden"), 5):
            out.append({"baslik": text(o.get("baslik"), 60) or ROWS[o["kanal"]], "neden": text(o["neden"], 260), "kanal": o["kanal"], "adimlar": sorted([k, v] for k, v in cells.items())})
    return {"genel": text(j.get("genel"), 260), "oneriler": out[:4]}


def register(app) -> None:
    async def tips(d):
        p = {k: [x if isinstance(x, (int, list)) else 0 for x in (d.get("kalip") or {}).get(k, [])[:16]] for k in ROWS}
        if not any(any(v) for v in p.values()):
            raise ValueError("Önce birkaç vuruş koy, sonra bakayım.")
        info: dict = {}
        try:
            raw = await app.brain.ask(ASK % (str(d.get("tarz") or "")[:20], json.dumps(p, ensure_ascii=False), int(d.get("bpm", 120)), int(d.get("swing", 0)), ", ".join(ROWS)), heavy=True, max_tokens=1300, info=info)
        except NoRoute as e:
            raise ValueError("Bunun için model gerekiyor: " + "; ".join(t["why"] for t in e.trace)) from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None
        r = clean(find_json(raw))
        if not r["oneriler"]:
            raise ValueError("Öneri çıkaramadım, bir daha dene.")
        return {**r, "by": info.get("provider") or ""}
    app.command("beat.tips", tips)

    def opened() -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "beat"}, src="beat")
        return "Beat stüdyosunu açtım efendim. Tarzı seçin, adım adım birlikte yapalım."
    app.tools.add(Tool("beat_ac", "Beat stüdyosunu ve beat derslerini açar", opened, None, says=(
        (r"(?:bana )?beat (?:yapmayı )?öğret(?: modu(?:nu)?)?(?: aç)?[.!?]*|beat (?:stüdyosu(?:nu)?|modu(?:nu)?|öğretme modu(?:nu)?)(?: aç)?[.!?]*|beat yap(?:alım|mak istiyorum)?[.!?]*", lambda m: {}),), hint=r"\bbeat"))
