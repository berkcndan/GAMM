"""Konuşmayı yazıya çevirme. Önce yerel (sherpa-onnx), yoksa onayla Groq."""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import os
import re
import time
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import httpx

from ..core.approvals import Approvals
from ..core.config import Config
from ..core.egress import Egress, Request
from ..core.privacy import PrivacyGate, redact
from ..core.text import fold
from .tasarruf import room_for

RATE = 16000
QUICK, HEAVY = 1.0, 5.0                                          # sn: erken döküm yalnızca bu kadar hızlıysa · bundan yavaşsa model bu bilgisayara ağır
_GHOST = re.compile(r"^(?:altyaz[ıi].*|abone ol.*|izlediğiniz için teşekkür.*|\W*)$", re.I)     # Whisper'ın sessizlikte uydurdukları


def clean(text: str) -> str:
    """Boşlukları düzeltir; Whisper'ın cümle sonunda başa sarıp tekrarladığı kuyruğu atar ("Kahve öner. Kahve")."""
    t = " ".join(text.split())
    s = re.split(r"(?<=[.!?…])\s+", t)
    if len(s) > 1 and t[-1] not in ".!?…" and len(s[-1]) < len(s[0]) and fold(s[0]).startswith(fold(s[-1])):
        s = s[:-1]
    t = " ".join(x for i, x in enumerate(s) if i < 2 or not x == s[i - 1] == s[i - 2])
    w = t.split()
    for k in (2, 3):                                             # "Saat kaç Saat kaç": noktasız baştan sona yineleme
        n = len(w) // k
        if n >= 2 and len(w) == n * k and len({fold(" ".join(w[i * n:(i + 1) * n])).strip(" .,!?") for i in range(k)}) == 1:
            t = " ".join(w[:n])
            break
    return "" if _GHOST.match(t) else t


def to_wav(pcm: bytes) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return b.getvalue()


class SttError(Exception):
    pass


class LocalWhisper:
    """sherpa-onnx + Whisper. Model yalnızca `python -m gamm.kur ses` ile iner; çalışırken ağa çıkmaz."""
    def __init__(self, cfg: Config):
        self.cfg, self._model, self._from = cfg, None, None
        # Tek işçi: iptal edilen döküm işlemciyi bırakmaz; üst üste binerse bütün bilgisayar kilitlenir.
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="dokum")
        self.running, self.cost, self.told, self.used = 0, 0.0, False, 0.0

    @property
    def speculative(self) -> bool:
        """Duraksamada erken döküm: yalnızca boştaysa ve bu bilgisayarda hızlıysa."""
        return not self.running and 0 < self.cost < QUICK

    @property
    def path(self) -> Path:
        return self.cfg.data / "models" / "stt"

    def problem(self) -> str | None:
        if not (self.path / "encoder.onnx").exists():
            return "yerel ses modeli kurulu değil"
        return None if importlib.util.find_spec("sherpa_onnx") else "sherpa-onnx kurulu değil"

    def _load(self):
        p, st = self.path, (self.path / "encoder.onnx").stat()
        if self._model is None or self._from != (st.st_size, st.st_mtime):      # büyük model uygulama açıkken kurulabilir
            import sherpa_onnx
            self._from = (st.st_size, st.st_mtime)
            self._model = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=str(p / "encoder.onnx"), decoder=str(p / "decoder.onnx"), tokens=str(p / "tokens.txt"),
                language="tr", task="transcribe", num_threads=max(1, min(4, (os.cpu_count() or 2) // 2)),      # çekirdeklerin yarısı bilgisayara kalsın
                tail_paddings=-1 if (p / "encoder.onnx").stat().st_size > 5e8 else 80)     # kısa dolgu: small/base'de daha hızlı
        return self._model

    def _run(self, pcm: bytes) -> str:
        import numpy as np
        self.used = time.monotonic()
        m = self._load()
        st = m.create_stream()
        st.accept_waveform(RATE, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
        m.decode_stream(st)
        return st.result.text

    async def warm(self) -> None:
        """Mikrofon açılınca model belleğe alınır; ilk cümle beklemesin."""
        if self.problem() is None and (self._model is not None or room_for(self.path)):
            self.used = time.monotonic()
            await self._do(self._load)

    async def transcribe(self, pcm: bytes) -> str:
        t0 = time.monotonic()
        text = clean(await self._do(self._run, pcm))
        took = time.monotonic() - t0
        self.cost = took if not self.cost else self.cost * .5 + took * .5
        return text

    async def _do(self, fn, *a):
        def work():
            try:
                return fn(*a)
            finally:
                self.running = max(0, self.running - 1)
        self.running += 1
        f = self._pool.submit(work)
        try:
            return await asyncio.wrap_future(f)
        except asyncio.CancelledError:
            if f.cancel() or f.cancelled():                      # sırası gelmeden iptal: hiç çalışmadı
                self.running -= 1
            raise

    def renew(self) -> None:
        """Takılan dökümün işçisini bırakır; sonraki söz yeni işçiyle çözülür."""
        if self.running:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool, self.running, self._model = ThreadPoolExecutor(1, thread_name_prefix="dokum"), 0, None

    def heavy(self) -> str | None:
        """Model bu bilgisayara ağırsa bir kez uyarır."""
        if self.cost < HEAVY or self.told:
            return None
        self.told = True
        return f"Dinleme modeli bu bilgisayara ağır geliyor (bir cümle {self.cost:.0f} saniye sürüyor). Panel > GAMM > Seni anlama'dan Groq'u seçersen rahatlar."


class GroqWhisper:
    speculative = False         # her deneme ağa ses yollar; yalnızca konuşma kesin bitince

    def __init__(self, cfg: Config, gate: PrivacyGate, egress: Egress, approvals: Approvals, context=lambda allowed: ""):
        self.cfg, self.gate, self.egress, self.approvals = cfg, gate, egress, approvals
        self.context = context

    def problem(self) -> str | None:
        if not self.cfg.key("groq"):
            return "Groq anahtarı yok"
        if self.gate.lock:
            return "gizlilik kilidi açık"
        return "Groq bu oturumda reddedildi" if "groq" in self.gate.refused else None

    async def transcribe(self, pcm: bytes) -> str:
        b = uuid.uuid4().hex
        fields = {"model": self.cfg.get("GROQ_STT_MODEL", "whisper-large-v3"), "language": "tr", "temperature": "0"}
        # Son 4 mesaj ipucu olarak YALNIZCA sohbet verisi için Groq'a zaten kalıcı/oturumluk izin varsa eklenir.
        classes = {"audio"}
        if "chat" in self.gate.granted("groq") and (hint := self.context(self.gate.granted("groq"))):
            fields["prompt"] = redact(hint)[-600:]
            classes.add("chat")
        body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        body += (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 "Content-Type: audio/wav\r\n\r\n").encode() + to_wav(pcm) + f"\r\n--{b}--\r\n".encode()
        ticket = None
        if "audio" not in self.gate.granted("groq"):
            ans = await self.approvals.ask(
                "Sesin Groq'a gitsin mi?",
                f"{len(pcm) / 2 / RATE:.1f} saniyelik kaydın yazıya çevrilmek için Groq'a yüklenecek. "
                "Yerel ses modelini kurarsan buna gerek kalmaz.",
                [("once", "Yalnızca bu kayıt"), ("session", "Bu oturum"), ("always", "Her zaman"), ("deny", "Hayır")], kind="privacy")
            if ans.choice == "deny":
                raise SttError("Ses gönderilmedi.")
            if ans.choice == "once":
                ticket = self.gate.ticket("groq", classes, body)
            else:
                self.gate.grant("groq", {"audio"}, ans.choice)
        req = Request("groq", "https://api.groq.com/openai/v1/audio/transcriptions", body,
                      {"Authorization": f"Bearer {self.cfg.key('groq')}", "Content-Type": f"multipart/form-data; boundary={b}"})
        try:
            async with self.egress.open(req, classes, timeout=10, ticket=ticket) as r:
                raw = await r.aread()
                if r.status_code != 200:
                    raise SttError(f"Groq ses hatası: HTTP {r.status_code}")
                return clean(json.loads(raw).get("text", ""))
        except (httpx.HTTPError, ValueError) as e:
            raise SttError(f"Groq'a ulaşılamadı ({type(e).__name__})") from None


class Stt:
    def __init__(self, cfg: Config, *engines, first: Callable[[], str] = lambda: "yerel"):
        self.cfg, self.engines, self.first = cfg, engines, first

    def pick(self):
        for e in (reversed(self.engines) if self.first() == "groq" else self.engines):
            if e.problem() is None:
                return e
        return None

    def problem(self) -> str | None:
        return None if self.pick() else "; ".join(e.problem() for e in self.engines)
