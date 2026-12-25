"""Hazır çalışma profilleri. Model ROTASINA dokunmaz; yalnızca araç kümesini, derinliği ve çalışma biçimini belirler."""
from __future__ import annotations

from dataclasses import dataclass

from ..core.store import read_json, write_json
from ..core.tools import Tool


@dataclass(frozen=True)
class Profile_:
    label: str
    about: str
    system: str = ""
    tools: tuple[str, ...] | None = None        # None: mesaja göre seç · (): araçsız · adlar: her zaman sun
    heavy: bool | None = None                   # None: mesaja göre
    tokens: int | None = None
    rounds: int = 5


PROFILES = {
    "genel": Profile_("Genel", "Mesaja göre araç ve derinlik seçer"),
    "sohbet": Profile_("Sade sohbet", "Araçsız, kısa ve hızlı", "Araç kullanma; doğal ve kısa sohbet et.", (), False, 400, 1),
    "arastirma": Profile_("Derin araştırma", "Adım adım araştırır, kaynak gösterir",
                          "Soruyu alt sorulara böl, önce araçlarla veri topla, sonra yaz. Her bilgiyi kaynağıyla ver (arşiv, haber kaynağı, canlı veri). "
                          "Araçtan gelmeyen bilgiyi “genel bilgi, doğrulanmadı” diye işaretle. Çelişkileri ve bilinmeyenleri ayrı söyle.",
                          ("arsivde_ara", "mansetler", "kisi_karti", "bolge_tara", "doviz_kuru", "hava_durumu"), True, 1800, 8),
    "kod": Profile_("Kod yardımcısı", "Kod yazar, onayınla komut çalıştırır",
                    "Kıdemli bir yazılımcı gibi çalış: önce kısa plan, sonra çalışan kod. Komut çalıştırman gerekirse aracı kullan; kullanıcı her komutu onaylar. Denemediğin kodun denenmediğini söyle.",
                    ("komut_calistir", "arsivde_ara"), True, 2000, 6),
}


def register(app) -> None:
    path, a = app.cfg.data / "profil.json", app.assistant
    raw = read_json(path, {})
    a.mode_name = raw.get("name") if isinstance(raw, dict) and raw.get("name") in PROFILES else "genel"
    a.modes = PROFILES
    app.hellos["mode"] = lambda: {"name": a.mode_name, "all": {k: {"label": p.label, "about": p.about} for k, p in PROFILES.items()}}

    async def set_(d):
        if d["name"] not in PROFILES:
            raise ValueError("bilinmeyen profil")
        a.mode_name = d["name"]
        write_json(path, {"name": a.mode_name})
        app.bus.publish("settings.changed", {"what": "mode"}, src="profil")
        return a.mode_name
    app.command("mode.set", set_)

    async def by_voice(ad: str) -> str:
        await set_({"name": ad})
        return f"{PROFILES[ad].label} profiline geçtim."
    words = {"genel": "genel", "sohbet": "sohbet|sade sohbet", "arastirma": "araştırma|derin araştırma", "kod": "kod|kod yardımcısı"}
    app.tools.add(Tool("profil", "", by_voice, None, {"ad": ("string", "")}, ("ad",), tuple((rf"(?:{w}) (?:profiline|moduna) geç[.!?]*", lambda m, k=k: {"ad": k}) for k, w in words.items()), model=False))
