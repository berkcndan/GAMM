"""Anahtar bir kez girilir; kayıtlıyken yeniden istenmez. “Bir daha sorma” yalnızca yazılı kapsamı açar."""
from conftest import answer, say
from gamm.brain.assistant import no_route_help
from gamm.brain.brain import OWN
from gamm.core.config import Config


def t(**k):
    return [{"provider": p, "ok": False, "why": w} for p, w in k.items()]


def test_saved_key_is_never_asked_again():
    assert "anahtarı ekleyebilir" in no_route_help(t(groq="API anahtarı yok", gemini="API anahtarı yok", ollama="kapalı"))
    for w in ("kota doldu", "onay verilmedi", "çok yavaş"):
        m = no_route_help(t(groq=w, gemini="API anahtarı yok", ollama="kapalı"))
        assert "ekleyebilir" not in m and "yeniden girmen gerekmiyor" in m
    assert "yenisini gir" in no_route_help(t(groq="anahtar geçersiz"))


def test_key_lives_outside_the_app_folder(tmp_path, monkeypatch):
    keys = tmp_path / "kullanici" / "anahtarlar.env"
    monkeypatch.setenv("GAMM_ENV", str(keys))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    Config.load(tmp_path / "eski").set_key("groq", "gsk_ornek_anahtar_123")
    assert keys.exists() and Config.load(tmp_path / "yeni").key("groq") == "gsk_ornek_anahtar_123"      # güncelleme kod klasörünü siler


async def test_never_ask_again_covers_only_own_text(make):
    app = await make(GROQ_API_KEY="g" * 20, GEMINI_API_KEY="m" * 20)
    asked = answer(app, "all")
    await say(app, "bana kısa bir hikâye anlat")
    await say(app, "bir tane daha anlat")
    assert len(asked) == 1 and "sormadan gidebilir" in asked[0]["detail"]
    for c in ("groq", "gemini"):
        assert OWN <= app.gate.granted(c) and not app.gate.granted(c) & {"screen", "camera", "audio", "contact"}
