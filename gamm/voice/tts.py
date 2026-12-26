"""Yerel Türkçe seslendirme (sherpa-onnx + Piper "fahrettin" erkek sesi, CC0; eski kurulumda o inene kadar "fettah"). Metin bilgisayardan çıkmaz."""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..core.config import Config


LONG, FIRST = 25.0, 180.0                                        # sn: bir cümle bundan uzun sürerse işçi takılmıştır; ilk açılışta model diskten gelir, beklenir


class LocalTts:
    def __init__(self, cfg: Config):
        self.cfg, self._model, self._from, self._lock = cfg, None, None, asyncio.Lock()
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="okuma")      # kendi işçisi: başka işler takılsa da konuşur

    @property
    def path(self) -> Path:
        m = self.cfg.data / "models"
        return m / "tts-erkek" if all((m / "tts-erkek" / f).exists() for f in ("voice.onnx", "tokens.txt", "espeak-ng-data")) else m / "tts"

    def problem(self) -> str | None:
        if not (self.path / "voice.onnx").exists():
            return "yerel konuşma sesi kurulu değil"
        return None if importlib.util.find_spec("sherpa_onnx") else "sherpa-onnx kurulu değil"

    def _run(self, text: str, speed: float) -> dict:
        import numpy as np
        import sherpa_onnx as so
        p = self.path
        if self._model is None or self._from != p:            # ses uygulama açıkken kurulabilir
            self._from = p
            self._model = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                vits=so.OfflineTtsVitsModelConfig(model=str(p / "voice.onnx"), tokens=str(p / "tokens.txt"), data_dir=str(p / "espeak-ng-data")),
                num_threads=max(1, min(4, (os.cpu_count() or 2) // 2)))))
        a = self._model.generate(text, sid=0, speed=speed)
        pcm = (np.clip(np.asarray(a.samples), -1, 1) * 32767).astype("<i2").tobytes()
        return {"voice": self._from.name, "rate": a.sample_rate, "pcm": base64.b64encode(pcm).decode()}

    async def say(self, text: str, speed: float = 1.0) -> dict:
        if why := self.problem():
            raise ValueError(why)
        async with self._lock:
            try:
                return await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(self._pool, self._run, text[:600], max(.6, min(1.6, speed))), FIRST if self._model is None else LONG)
            except asyncio.TimeoutError:
                self._pool, self._model = ThreadPoolExecutor(1, thread_name_prefix="okuma"), None
                raise ValueError("Ses takıldı, yeniden kuruyorum.") from None
