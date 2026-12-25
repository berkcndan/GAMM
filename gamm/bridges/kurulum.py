"""Uygulama içinden yerel model kurulumu. Kullanıcı düğmeye basınca ayrı bir süreçte gamm.kur çalışır; hiçbir kullanıcı verisi gitmez."""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys

from ..core.config import ROOT

PARTS = {"ses": ("Türkçe konuşma ve dinleme", "yaklaşık 640 MB iner, 400 MB yer kaplar", ("stt/tokens.txt", "tts-erkek/tokens.txt|tts/tokens.txt")),
         "ses-erkek": ("Erkek ses", "yaklaşık 20 MB iner; GAMM kalın erkek sesiyle konuşur", ("tts-erkek/tokens.txt",)),
         "ocr": ("Ekrandan yazı okuma", "yaklaşık 60 MB iner", ("ocr/eng.traineddata.gz",)),
         "el": ("Kamerayla el takibi", "yaklaşık 20 MB iner", ("el/hand_landmarker.task",))}


def register(app) -> None:
    job: dict = {"part": None, "proc": None}

    def report(part: str, text: str, percent: int | None = None, state: str = "run") -> None:
        app.bus.publish("setup.progress", {"part": part, "text": text, "percent": percent, "state": state}, src="kurulum")

    async def view(d):
        m = app.cfg.data / "models"
        return {"parts": [{"id": k, "label": l, "about": a, "ready": all(any((m / x).exists() for x in f.split("|")) for f in files)} for k, (l, a, files) in PARTS.items()],
                "busy": job["part"], "tts": app.tts.problem() is None}

    async def run(part: str) -> None:
        env = {**os.environ, "GAMM_DATA": str(app.cfg.data.resolve()), "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        tail = ""
        try:
            p = job["proc"] = await asyncio.create_subprocess_exec(sys.executable, "-m", "gamm.kur", part, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                                   stderr=subprocess.STDOUT, **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
            report(part, "Başlıyor…", 0)
            while chunk := await p.stdout.read(4096):
                tail = (tail + chunk.decode("utf-8", "replace"))[-3000:]
                last = re.split(r"[\r\n]+", tail.rstrip())[-1].strip()
                if m := re.fullmatch(r"(\d+) / (\d+) MB", last):
                    report(part, f"İniyor: {last}", round(100 * int(m[1]) / max(1, int(m[2]))))
                elif last.startswith("Açılıyor"):
                    report(part, "Dosyalar açılıyor…", 100)
            if await p.wait():
                last = [l for l in re.split(r"[\r\n]+", tail) if l.strip()][-1:] or ["bilinmeyen hata"]
                return report(part, f"Kurulamadı: {'internet bağlantını kontrol et' if 'URLError' in last[0] else last[0][:200]}", None, "error")
            report(part, "Kuruldu.", 100, "done")
            app.bus.publish("health.changed", {"items": app.health()}, src="kurulum")
        except asyncio.CancelledError:
            if job["proc"] and job["proc"].returncode is None:
                job["proc"].kill()
            report(part, "Durduruldu.", None, "error")
            raise
        finally:
            job.update(part=None, proc=None)

    async def install(d):
        part = str(d["part"])
        if part not in PARTS:
            raise ValueError("bilinmeyen bölüm")
        if job["part"]:
            raise ValueError("Şu an başka bir kurulum sürüyor.")
        if app.gate.lock:
            raise ValueError("Dışarıya kapalısın. Önce Gizlilik panelinden aç.")
        job["part"] = part
        job["task"] = app.spawn(run(part))

    async def cancel(d):
        if job["part"]:
            job["task"].cancel()
    for n, f in (("view", view), ("install", install), ("cancel", cancel)):
        app.command(f"setup.{n}", f)
