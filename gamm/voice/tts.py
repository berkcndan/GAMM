"""Yerel Türkçe seslendirme. Metin bilgisayardan çıkmaz.

Doğal ses: Supertonic 3 (MIT), 5 erkek 5 kadın hazır ses; kullanıcı seçer. Kurulu değilse Piper "fahrettin" (CC0), o da yoksa "fettah".
"""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..core.config import Config
from .tasarruf import room_for


LONG, FIRST = 25.0, 180.0                                        # sn: bir cümle bundan uzun sürerse işçi takılmıştır; ilk açılışta model diskten gelir, beklenir


NATURAL = ("duration_predictor.onnx", "text_encoder.onnx", "vector_estimator.onnx", "vocoder.onnx", "tts.json", "unicode_indexer.bin", "voice.bin")
VOICES = {"derin": 9, "tok": 6, "sakin": 7, "net": 8, "canli": 5}      # ad -> modeldeki ses numarası (hepsi erkek; kalından inceye)


class LocalTts:
    def __init__(self, cfg: Config, chosen=lambda: "sakin"):
        self.chosen = chosen                                     # tercih: VOICES'tan biri ya da "eski"
        self.cfg, self._model, self._from, self._lock = cfg, None, None, asyncio.Lock()
        self.used = 0.0
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="okuma")      # kendi işçisi: başka işler takılsa da konuşur

    @property
    def path(self) -> Path:
        m = self.cfg.data / "models"
        if self.chosen() != "eski" and self.natural():
            return m / "tts-dogal"
        return m / "tts-erkek" if all((m / "tts-erkek" / f).exists() for f in ("voice.onnx", "tokens.txt", "espeak-ng-data")) else m / "tts"

    def natural(self) -> bool:
        return all((self.cfg.data / "models" / "tts-dogal" / f).exists() for f in NATURAL)

    def problem(self) -> str | None:
        if self.path.name != "tts-dogal" and not (self.path / "voice.onnx").exists():
            return "yerel konuşma sesi kurulu değil"
        return None if importlib.util.find_spec("sherpa_onnx") else "sherpa-onnx kurulu değil"

    def _run(self, text: str, speed: float, voice: str = "") -> dict:
        import numpy as np
        import sherpa_onnx as so
        p, self.used = self.path, time.monotonic()
        if self._model is None or self._from != p:            # ses uygulama açıkken kurulabilir
            self._from = p
            kind = ({"supertonic": so.OfflineTtsSupertonicModelConfig(*(str(p / f) for f in NATURAL))} if p.name == "tts-dogal" else
                    {"vits": so.OfflineTtsVitsModelConfig(model=str(p / "voice.onnx"), tokens=str(p / "tokens.txt"), data_dir=str(p / "espeak-ng-data"))})
            self._model = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(**kind, num_threads=max(1, min(4, (os.cpu_count() or 2) // 2)))))
        if p.name == "tts-dogal":
            voice = voice if voice in VOICES else self.chosen()
            g = so.GenerationConfig()
            g.sid, g.speed, g.num_steps, g.extra = VOICES.get(voice, VOICES["sakin"]), speed, 5, {"lang": "tr"}
            a, name = self._model.generate(text, g), f"dogal-{voice}"
        else:
            a, name = self._model.generate(text, sid=0, speed=speed), self._from.name
        w = np.asarray(a.samples, dtype=np.float32)
        w = w * min(3.0, .92 / max(.05, float(np.abs(w).max()))) if len(w) and p.name == "tts-dogal" else w      # doğal ses kısık üretiyor
        pcm = (np.clip(w, -1, 1) * 32767).astype("<i2").tobytes()
        return {"voice": name, "rate": a.sample_rate, "pcm": base64.b64encode(pcm).decode()}

    async def warm(self) -> None:
        """Ses modelini önden yükler; ilk cümle beklemesin."""
        if self._model is None and self.problem() is None and room_for(self.path):
            await self.say("Merhaba.")

    async def say(self, text: str, speed: float = 1.0, voice: str = "") -> dict:
        if why := self.problem():
            raise ValueError(why)
        async with self._lock:
            try:
                return await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self._pool, self._run, text[:600], max(.6, min(1.6, speed)), *([voice] if voice else [])), FIRST if self._model is None else LONG)
            except asyncio.TimeoutError:
                self._pool, self._model = ThreadPoolExecutor(1, thread_name_prefix="okuma"), None
                raise ValueError("Ses takıldı, yeniden kuruyorum.") from None
