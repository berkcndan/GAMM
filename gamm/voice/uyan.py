"""Uyandırma sözü. Uyurken duyulan ses YALNIZCA bu bilgisayarda çözülür, söz geçmiyorsa iz bırakmadan atılır.

Sıra: insan sesi mi? (silero) -> yerel döküm -> söz geçiyor mu? -> kalan kısım komuttur. "Uyan baba eve geldi, hava nasıl" tek seferde çalışır.
"""
from __future__ import annotations

import importlib.util
import random
import re
import threading
import time
from pathlib import Path

from ..core.text import fold
from .baglam import _dist

MODEL = Path(__file__).with_name("silero_vad.onnx")
HELLO = ("Hoş geldiniz efendim.", "Buradayım efendim, sizi dinliyorum.", "Sistemler hazır efendim.", "Tekrar hoş geldiniz efendim.")
SLEEP = re.compile(r"\W*(?:(?:hadi |artık )?(?:uyu|uykuya geç|uyuyabilirsin|dinlenebilirsin|kapanabilirsin)|görüşürüz|şimdilik bu kadar)\W*", re.I)
BYE = re.compile(r"\W*(?:(?:tamam|peki|hadi|neyse|teşekkürler|teşekkür ederim|sağ ol|eyvallah)\W+)*(?:görüşürüz|görüşmek üzere|kapat|kapatıyorum|kapatabilirsin|telefonu kapat|hoşça kal|bay bay|iyi geceler|bu kadar)(?:\W+(?:gamm|dostum|efendim|sağ ol|teşekkürler))*\W*", re.I)
STAY, STAY_GAME = 60.0, 12.0


def words(s: str) -> list[str]:
    return re.findall(r"\w+", fold(s))


def valid(phrase: str) -> str:
    p = " ".join(str(phrase).split())[:80]
    w = words(p)
    if sum(map(len, w)) < 4:
        raise ValueError("Uyandırma sözü en az 4 harf olsun; daha kısası her sesten tetiklenir.")
    return p


_SES = str.maketrans("ptkjfzq", "bdgcvsg")                    # dökümün en çok karıştırdığı ses çiftleri bir sayılır


def _ses(ws) -> str:
    return "".join(ws).translate(_SES)


def find(text: str, phrase: str) -> str | None:
    """Söz cümlenin başında geçiyorsa sonrasındaki metni, geçmiyorsa None döndürür.

    Kelime değil ses karşılaştırılır: "karalık tançık" = "karanlıktan çık". En çok beşte bir harf farkı kabul edilir.
    """
    toks = list(re.finditer(r"\w+", text))
    heard, want = [fold(t[0]) for t in toks], _ses(words(phrase))
    if len(want) < 9:                                            # kısa söz ("Uyan"): tek başına ya da ardından duraklayarak söylenmeli
        n = len(words(phrase))
        if len(heard) in (n, 2 * n) and all(_dist(_ses(heard[i:i + n]), want, 99) <= 1 and len(_ses(heard[i:i + n])) >= len(want) for i in range(0, len(heard), n)):
            return ""
        if len(heard) > n and _ses(heard[:n]) == want and re.match(r"\s*[,.!?;:]", text[toks[n - 1].end():]):
            return text[toks[n - 1].end():].strip(" ,.!?:;-")
        return None
    best = None
    for start in range(min(3, len(heard))):                      # ortada anılması uyandırmaz
        for end in range(start + 1, len(heard) + 1):
            got = _ses(heard[start:end])
            if len(got) > len(want) * 1.3:
                break
            d = _dist(got, want, 99)                               # üst sınırsız: kesilmiş mesafe her sese uyandırırdı
            if d <= len(want) // 5 and (best is None or d < best[0]):
                best = (d, end)
    return None if best is None else text[toks[best[1] - 1].end():].strip(" ,.!?:;-")


class Wake:
    def __init__(self, prefs, bus, clock=time.monotonic):
        self.prefs, self.bus, self.clock = prefs, bus, clock
        self.on_bye, self._mutex = None, threading.Lock()
        self.hold = False                                    # görüşme sürerken söz beklenmez
        self.until, self.game, self._vad, self._was = 0.0, False, None, None

    @property
    def on(self) -> bool:
        return self.prefs.value["wake"]

    @property
    def awake(self) -> bool:
        return not self.on or self.hold or self.clock() < self.until

    def touch(self) -> None:
        self.until = self.clock() + (STAY_GAME if self.game else STAY)
        self.report()

    def sleep(self) -> None:
        self.until = 0.0
        self.report()

    def report(self) -> None:
        now = (self.on, self.awake, self.game, self.prefs.value["wake_phrase"])
        if now != self._was:
            self._was = now
            self.bus.publish("wake.changed", self.view(), src="uyan")

    def view(self) -> dict:
        return {"on": self.on, "awake": self.awake, "game": self.game, "phrase": self.prefs.value["wake_phrase"]}

    def human(self, pcm: bytes, least: float | None = None) -> bool:
        """Gürültü, klavye, müzik ve oyun sesi döküme hiç girmesin. Model yoksa karar döküme kalır."""
        if not importlib.util.find_spec("sherpa_onnx") or not MODEL.exists():
            return True
        with self._mutex:
            return self._speech(pcm) >= 16000 * (least or (.2 if len("".join(words(self.prefs.value["wake_phrase"]))) < 9 else .45))

    def _speech(self, pcm: bytes) -> int:
        """İnsan sesi olan örnek sayısı."""
        import numpy as np
        import sherpa_onnx as so
        if self._vad is None:
            c = so.VadModelConfig()
            c.silero_vad.model, c.silero_vad.threshold, c.silero_vad.min_speech_duration, c.sample_rate = str(MODEL), .5, .12, 16000
            self._vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=32)
        v, a, total = self._vad, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, 0
        v.reset()
        for i in range(0, len(a) - 511, 512):
            v.accept_waveform(a[i:i + 512])
        v.flush()
        while not v.empty():
            total += len(v.front.samples)
            v.pop()
        return total

    def hear(self, text: str) -> tuple[str, str]:
        """-> ("yok", "") uykuda ve söz değil · ("uyandi", kalan) · ("uyu", "") · ("devam", metin)"""
        rest = find(text, self.prefs.value["wake_phrase"]) if self.on and not self.hold else None
        if rest is not None:
            self.touch()
            return "uyandi", rest
        if not self.awake:
            return "yok", ""
        if (self.on or self.hold) and (SLEEP.fullmatch(text) or self.hold and BYE.fullmatch(text)):
            self.hold = False
            self.sleep()
            return "uyu", ""
        self.touch() if self.on or self.hold else None
        return "devam", text

    def hello(self) -> str:
        return random.choice(HELLO)
