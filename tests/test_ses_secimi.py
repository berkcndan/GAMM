"""GAMM'ın sesi: doğal ses kuruluysa o konuşur, kullanıcı seçer, eskiye dönebilir."""
from gamm import kur
from gamm.voice.tts import NATURAL, VOICES, LocalTts


async def test_voice_choice(make):
    app = await make()
    m = app.cfg.data / "models"
    for d, files in (("tts-erkek", ("voice.onnx", "tokens.txt", "espeak-ng-data")), ("tts-dogal", NATURAL)):
        assert app.tts.path.name != d
        (m / d).mkdir(parents=True)
        for f in files:
            (m / d / f).write_text("x")
        assert app.tts.path.name == d
    assert (await app.commands["setup.view"]({}))["natural"] and app.prefs.value["voice"] in VOICES
    await app.commands["prefs.set"]({"voice": "eski"})
    assert app.tts.path.name == "tts-erkek"
    await app.commands["prefs.set"]({"voice": "yok-boyle"})
    assert app.prefs.value["voice"] == "eski"
    (m / "tts-dogal" / NATURAL[0]).unlink()                      # yarım kurulum sesi susturmaz
    await app.commands["prefs.set"]({"voice": "tok"})
    assert app.tts.path.name == "tts-erkek" and not app.tts.natural()


def test_download_brings_every_needed_file():
    assert set(NATURAL) <= set(kur.PARTS["ses-dogal"][0][3].values()) and LocalTts
