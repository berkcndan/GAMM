"""Uygulama içi güncelleme. Yeni sürüm GAMM'ın GitHub deposundan iner, özeti doğrulanır, AYRI klasörde sınanır.

Çalışan dosyalara burada dokunulmaz: hazır paket yeniden başlatmada masaustu/onyukle.js tarafından yerleştirilir;
yeni sürüm açılamazsa eskisi geri konur. Denetim için bile kullanıcı izni gerekir; giden kişisel veri yoktur.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import httpx

from .. import __version__
from ..core import consent
from ..core.config import ROOT
from ..core.egress import Request
from ..core.privacy import PrivacyBlocked
from ..core.tools import Tool

BASE = "https://raw.githubusercontent.com/berkcndan/GAMM/main/guncelleme/"
FULL = "https://github.com/berkcndan/GAMM/raw/main/indir/GAMM-Kur.exe"
TABAN = 2                    # Electron + Python paketleri. Yeni sürüm daha yükseğini isterse tam kurulum gerekir
MAX = 60 << 20


def ver(s: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", str(s)):
        raise ValueError("geçersiz sürüm")
    return tuple(map(int, s.split(".")))


def unpack(raw: bytes, out: Path) -> None:
    """Yalnızca kod/ ve app/ altına, güvenli yollarla çıkarır."""
    size = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for i in z.infolist():
            if i.is_dir():
                continue
            parts = i.filename.split("/")
            size += i.file_size
            if parts[0] not in ("kod", "app") or len(parts) < 2 or any(p in ("", ".", "..") or re.search(r'[\\:*?"<>|]', p) for p in parts) or size > 4 * MAX:
                raise ValueError("güncelleme paketinde beklenmeyen dosya")
            dst = out.joinpath(*parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(i))
    if not (out / "kod/gamm/__main__.py").exists() or not (out / "app/main.js").exists():
        raise ValueError("güncelleme paketi eksik")


class Updater:
    def __init__(self, app, home: Path | None = None):
        self.app, self.home = app, home or ROOT.parent
        self.installed = bool(os.environ.get("GAMM_ENV")) and (self.home / "app" / "onyukle.js").exists() and ROOT.name == "kod"
        self.info: dict | None = None
        self.state, self.why, self.busy = "", "", asyncio.Lock()

    def view(self) -> dict:
        i = self.info
        new = bool(i) and ver(i["surum"]) > ver(__version__)
        return {"now": __version__, "installed": self.installed, "allowed": {"query"} <= self.app.gate.granted("guncelleme"), "new": i["surum"] if new else None, "notes": i["notlar"] if new else [],
                "size": i["boyut"] if new else 0, "full": FULL if new and i["taban"] > TABAN else None, "state": self.state, "why": self.why,
                "edited": any(p.get("status") == "uygulandi" for p in self.app.workshop.items)}

    def _set(self, state: str, why: str = "") -> None:
        self.state, self.why = state, why
        self.app.bus.publish("update.changed", self.view(), src="guncelle")

    async def get(self, name: str, limit: int) -> bytes:
        try:
            async with self.app.egress.open(Request("guncelleme", BASE + name, method="GET"), {"query"}, timeout=30) as r:
                if r.status_code != 200:
                    raise ValueError(f"güncelleme sunucusu cevap vermedi (HTTP {r.status_code})")
                out = bytearray()
                async for b in r.aiter_bytes():
                    out += b
                    if len(out) > limit:
                        raise ValueError("güncelleme beklenenden büyük")
                return bytes(out)
        except httpx.HTTPError as e:
            raise ValueError(f"güncelleme sunucusuna ulaşılamadı ({type(e).__name__})") from None

    async def check(self) -> None:
        d = json.loads(await self.get("surum.json", 100_000))
        ver(d["surum"])
        if not re.fullmatch(r"[0-9a-f]{64}", d["sha256"]) or not 0 < int(d["boyut"]) <= MAX:
            raise ValueError("güncelleme bilgisi geçersiz")
        self.info = {"surum": d["surum"], "taban": int(d["taban"]), "sha256": d["sha256"], "boyut": int(d["boyut"]), "notlar": [str(n)[:200] for n in d.get("notlar", [])[:12]]}
        self._set("")

    async def apply(self) -> None:
        async with self.busy:
            v = self.view()
            if not self.installed:
                raise ValueError("Bu kopya uygulama olarak kurulmamış; güncelleme yalnızca kurulu GAMM'da çalışır.")
            if not v["new"] or v["full"]:
                raise ValueError("Uygulanacak güncelleme yok.")
            work = self.home / "yeni"
            try:
                self._set("iniyor")
                raw = await self.get("paket.zip", MAX)
                if len(raw) != self.info["boyut"] or hashlib.sha256(raw).hexdigest() != self.info["sha256"]:
                    raise ValueError("İnen paket doğrulanamadı; birkaç dakika sonra yeniden dene.")
                self._set("deneniyor")
                await asyncio.to_thread(shutil.rmtree, work, True)
                await asyncio.to_thread(unpack, raw, work)
                await self.trial(work / "kod")
                (work / "hazir.json").write_text(json.dumps({"surum": self.info["surum"]}), encoding="utf-8")
            except (ValueError, OSError, zipfile.BadZipFile) as e:
                await asyncio.to_thread(shutil.rmtree, work, True)
                self._set("hata", str(e)[:200])
                raise ValueError(f"Güncellenemedi, eski sürüm duruyor: {e}") from None
            self._set("yeniden")
            await self.app.egress.shell.call("restart")

    async def trial(self, code: Path) -> None:
        """Yeni kod, boş geçici veriyle ayrı süreçte açılıp bütün modüllerini yükleyebiliyor mu?"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GAMM_", "GROQ_", "GEMINI_", "DISCORD_"))} | {"GAMM_DATA": tmp, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
            p = await asyncio.create_subprocess_exec(sys.executable, "-m", "gamm", "--deneme", cwd=code, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                     **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
            try:
                out, _ = await asyncio.wait_for(p.communicate(), 90)
            except asyncio.TimeoutError:
                p.kill()
                await p.wait()
                raise ValueError("yeni sürüm denemede açılmadı") from None
            if p.returncode:
                raise ValueError("yeni sürüm denemede hata verdi: " + out.decode("utf-8", "replace").strip().splitlines()[-1][:120])

    async def loop(self) -> None:
        await asyncio.sleep(5)
        while True:
            if self.view()["allowed"]:
                try:
                    await self.check()
                except (ValueError, KeyError, TypeError, PrivacyBlocked) as e:
                    self.why = str(e)[:200]
            await asyncio.sleep(4 * 3600)


def register(app) -> None:
    u = app.updater = Updater(app)

    async def boot():
        app.spawn(u.loop())
    app.starts.append(boot)
    app.hellos["update"] = u.view

    async def view(d):
        return u.view()

    async def check(d):
        try:
            await consent.ask(app, "guncelleme", {"query"}, "Güncellemeler denetlensin mi?", "GAMM açılınca GitHub'daki deposuna yeni sürüm var mı diye bakar. Kurmak için ayrıca sen düğmeye basarsın.", once=False)
            await u.check()
        except PrivacyBlocked as e:
            raise ValueError(f"Denetlenmedi: {e.reason}") from None
        except (KeyError, TypeError) as e:
            raise ValueError(f"Güncelleme bilgisi okunamadı ({type(e).__name__})") from None
        return u.view()

    async def apply(d):
        await u.apply()
    for n, f in (("view", view), ("check", check), ("apply", apply)):
        app.command(f"update.{n}", f)

    async def by_voice() -> str:
        v = await check({})
        return f"{v['new']} sürümü hazır. Panel > GAMM bölümünden Güncelle'ye bas." if v["new"] else f"Güncelsin, sürüm {v['now']}."
    app.tools.add(Tool("guncelleme", "", by_voice, None, says=((r"(?:güncelleme var mı|kendini güncelle|güncelle)[.!?]*", lambda m: {}),), model=False))
