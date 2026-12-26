import asyncio

from gamm.voice.session import VoiceSession, is_echo
from gamm.voice.stt import Stt, clean
from conftest import answer


class FakeEngine:
    speculative = True

    def __init__(self, text="merhaba gamm nasılsın", delay=.1):
        self.text, self.delay, self.calls = text, delay, []

    def problem(self):
        return None

    async def transcribe(self, pcm):
        self.calls.append(len(pcm))
        await asyncio.sleep(self.delay)
        return self.text


def session(app, eng, spoken=""):
    heard, stops = [], []

    async def on_text(t):
        heard.append(t)

    async def on_stop():
        stops.append(1)
    return VoiceSession(app.bus, Stt(app.cfg, eng), on_text, on_stop, lambda: spoken), heard, stops


async def test_speculation_hides_transcription_time(make):
    app = await make()
    eng = FakeEngine()
    v, heard, _ = session(app, eng)
    sub = app.bus.open("voice.final")
    v.start("1"); v.feed(b"\0\0" * 8000); v.pause()
    await asyncio.sleep(.15)                      # istemcide 200 -> 480 ms arası geçen sessizlik
    v.end()
    ev = await sub.get()
    assert ev.data["ms"] < 20 and len(eng.calls) == 1
    await asyncio.sleep(0)
    assert heard == [eng.text]


async def test_resume_discards_early_result(make):
    app = await make()
    eng = FakeEngine(delay=.01)
    v, heard, _ = session(app, eng)
    v.start("1"); v.feed(b"\0" * 100); v.pause(); v.resume(); v.feed(b"\0" * 100); v.end()
    await asyncio.sleep(.05)
    assert eng.calls[-1] == 200 and len(heard) == 1


async def test_stop_word_and_echo_do_not_reach_the_model(make):
    app = await make()
    v, heard, stops = session(app, FakeEngine("Dur!", 0))
    v.start("1", True); v.feed(b"\0\0"); v.end()
    await asyncio.sleep(.02)
    assert stops and not heard
    v, heard, _ = session(app, FakeEngine("yarın hava güneşli olacak", 0), "Yarın İstanbul'da hava güneşli olacak, tadını çıkar.")
    v.start("2", True); v.feed(b"\0\0"); v.end()
    await asyncio.sleep(.02)
    assert not heard
    assert not is_echo("hayır pazartesiyi sordum", "Yarın hava güneşli olacak")


async def test_audio_needs_its_own_consent(make, net):
    app = await make()
    app.gate.grant("groq", {"chat"}, "always")
    groq = app.stt.engines[1]
    answer(app, "deny", "once")
    try:
        await groq.transcribe(b"\0\0" * 100)
        assert False
    except Exception as e:
        assert "gönderilmedi" in str(e)
    assert not net.cloud
    assert await groq.transcribe(b"\0\0" * 100) == "merhaba dünya" and len(net.cloud) == 1


def test_whisper_ghosts_are_dropped():
    assert clean(" Altyazı M.K. ") == "" and clean("...") == "" and clean("  sesi  kıs ") == "sesi kıs"
    assert clean("Yarın sabah toplantım var. Yarın sabah") == "Yarın sabah toplantım var."
    assert clean("Evet. Kahve al") == "Evet. Kahve al" and clean("Dur. Dur.") == "Dur. Dur."


async def test_only_one_transcription_runs_at_a_time(make, tmp_path):
    """İptal edilen döküm arkada sürerken yenisi başlarsa işlemci dolar, bilgisayar donar."""
    import time

    from gamm.voice.stt import LocalWhisper
    e, live, most, ran = LocalWhisper((await make()).cfg), [0], [0], []

    def run(pcm):
        live[0] += 1
        most[0] = max(most[0], live[0])
        time.sleep(.08)
        live[0] -= 1
        ran.append(pcm)
        return "tamam"
    e._run = run
    assert not e.speculative                                     # hızı bilinmeden erken döküm yok
    await e.transcribe(b"0")
    assert e.speculative
    jobs = [asyncio.create_task(e.transcribe(bytes([i]))) for i in range(1, 6)]
    await asyncio.sleep(.02)
    assert not e.speculative
    for j in jobs[:4]:
        j.cancel()
    assert await jobs[4] == "tamam" and most[0] == 1 and len(ran) == 3 and e.running == 0      # sırada bekleyen iptaller hiç çalışmadı
    e.cost = 9
    assert "ağır" in e.heavy() and e.heavy() is None and not e.speculative
