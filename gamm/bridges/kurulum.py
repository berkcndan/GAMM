"""Uygulama içinden yerel model kurulumu. Kullanıcı düğmeye basınca ayrı bir süreçte gamm.kur çalışır; hiçbir kullanıcı verisi gitmez."""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys

from ..core.config import ROOT
from ..core.store import write_json

PARTS = {"ses": ("Türkçe konuşma ve dinleme", "yaklaşık 640 MB iner, 400 MB yer kaplar", ("stt/tokens.txt", "tts-erkek/tokens.txt|tts/tokens.txt")),
         "ses-buyuk": ("Daha iyi anlama (büyük model)", "yaklaşık 540 MB iner; kelime hatasını yarıya indirir, biraz daha yavaş", ()),
         "ses-dogal": ("Doğal ses", "yaklaşık 125 MB iner; daha insansı konuşur, 5 erkek sesten birini seçersin", ("tts-dogal/voice.bin",)),
         "ses-erkek": ("Eski erkek ses", "yaklaşık 20 MB iner; GAMM kalın erkek sesiyle konuşur", ("tts-erkek/tokens.txt",)),
         "ocr": ("Ekrandan yazı okuma", "yaklaşık 60 MB iner", ("ocr/eng.traineddata.gz",)),
         "el": ("Kamerayla el takibi", "yaklaşık 20 MB iner", ("el/hand_landmarker.task",)),
         "nesne": ("Telefon kamerasında nesne tanıma", "yaklaşık 20 MB iner", ("nesne/nesne.tflite",))}


def register(app) -> None:
    job: dict = {"part": None, "proc": None}

    def report(part: str, text: str, percent: int | None = None, state: str = "run") -> None:
        app.bus.publish("setup.progress", {"part": part, "text": text, "percent": percent, "state": state}, src="kurulum")

    async def view(d):
        m = app.cfg.data / "models"
        big = m / "stt" / "encoder.onnx"
        ok = {"ses-buyuk": big.exists() and big.stat().st_size > 5e8}
        return {"parts": [{"id": k, "label": l, "about": a, "ready": ok[k] if k in ok else all(any((m / x).exists() for x in f.split("|")) for f in files)} for k, (l, a, files) in PARTS.items()],
                "busy": job["part"], "tts": app.tts.problem() is None, "natural": app.tts.natural()}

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

    async def male() -> None:
        """Doğal ses yoksa açılışta BİR kez sorar; onaysız hiçbir yere bağlanmaz."""
        await asyncio.sleep(6)
        asked = app.cfg.data / "dogal-ses.json"
        if not os.environ.get("GAMM_ENV") or app.gate.lock or asked.exists() or app.tts.natural():
            return
        ans = await app.approvals.ask("Daha doğal bir ses indireyim mi?", "Yeni ses GitHub'dan bir kez iner (125 MB), sonra internetsiz çalışır. Hiçbir verin gitmez. Beş erkek sesten birini Panel > GAMM > Ses bölümünden seçersin.", [("yes", "İndir"), ("deny", "Şimdi değil")])
        write_json(asked, {"cevap": ans.choice})
        if ans.choice == "yes" and not job["part"]:
            await install({"part": "ses-dogal"})

    async def boot():
        app.spawn(male())
    app.starts.append(boot)

    async def cancel(d):
        if job["part"]:
            job["task"].cancel()
    for n, f in (("view", view), ("install", install), ("cancel", cancel)):
        app.command(f"setup.{n}", f)
