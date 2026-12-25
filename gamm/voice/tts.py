"""Yerel Türkçe seslendirme (sherpa-onnx + Piper "fettah" sesi, CC0). Metin bilgisayardan çıkmaz."""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import os
from pathlib import Path

from ..core.config import Config


class LocalTts:
    def __init__(self, cfg: Config):
        self.cfg, self._model, self._lock = cfg, None, asyncio.Lock()

    @property
    def path(self) -> Path:
        return self.cfg.data / "models" / "tts"

    def problem(self) -> str | None:
        if not (self.path / "voice.onnx").exists():
            return "yerel konuşma sesi kurulu değil"
        return None if importlib.util.find_spec("sherpa_onnx") else "sherpa-onnx kurulu değil"

    def _run(self, text: str, speed: float) -> dict:
        import numpy as np
        import sherpa_onnx as so
        if self._model is None:
            p = self.path
            self._model = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                vits=so.OfflineTtsVitsModelConfig(model=str(p / "voice.onnx"), tokens=str(p / "tokens.txt"), data_dir=str(p / "espeak-ng-data")),
                num_threads=min(4, os.cpu_count() or 2))))
        a = self._model.generate(text, sid=0, speed=speed)
        pcm = (np.clip(np.asarray(a.samples), -1, 1) * 32767).astype("<i2").tobytes()
        return {"voice": "fettah", "rate": a.sample_rate, "pcm": base64.b64encode(pcm).decode()}

    async def say(self, text: str, speed: float = 1.0) -> dict:
        if why := self.problem():
            raise ValueError(why)
        async with self._lock:
            return await asyncio.to_thread(self._run, text[:600], max(.6, min(1.6, speed)))
