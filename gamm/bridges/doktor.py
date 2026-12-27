"""Sorun Gider: ortam, bağımlılık, veri ve bağlantı denetimi. Hem ekran hem tek komut (`python -m gamm --kontrol`) aynı listeyi kullanır."""
from __future__ import annotations

import importlib.util
import logging
import os
import platform
import asyncio
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from collections import deque

from ..core.tools import Tool, ToolError

log = logging.getLogger("gamm.doktor")

NEED = {"fastapi": "web çekirdeği", "uvicorn": "yerel sunucu", "httpx": "bağlantılar", "websockets": "Discord"}
OPT = {"numpy": "ses", "sherpa_onnx": "yerel ses", "psutil": "sistem ölçümü"}


def checks(app) -> list[dict]:
    """state: ok | uyari | hata.  fix: arayüzün açacağı yer."""
    out, data = [], app.cfg.data
    add = lambda group, name, state, text, fix="": out.append({"group": group, "name": name, "state": state, "text": text, "fix": fix})
    v = sys.version_info
    add("Ortam", "Python", "ok" if v >= (3, 11) else "hata", f"{platform.python_version()} · {platform.system()} {platform.release()}")
    miss = [k for k in NEED if not importlib.util.find_spec(k)]
    add("Ortam", "Gerekli paketler", "hata" if miss else "ok", f"Eksik: {', '.join(miss)}" if miss else "Tamam")
    miss = [f"{k} ({w})" for k, w in OPT.items() if not importlib.util.find_spec(k)]
    add("Ortam", "Ek paketler", "uyari" if miss else "ok", f"Eksik: {', '.join(miss)}" if miss else "Tamam")
    try:
        with tempfile.NamedTemporaryFile(dir=data):
            pass
        free = shutil.disk_usage(data).free / 1e9
        add("Veri", "Veri klasörü", "ok" if free > 1.5 else "uyari", f"Yazılabilir, {free:.0f} GB boş")
    except OSError as e:
        add("Veri", "Veri klasörü", "hata", f"Yazılamıyor: {e.strerror}. Klasör: {data}")
    for f, label in (("archive.db", "Arşiv"), ("telemetri.db", "Telemetri"), ("iz.db", "Öğrenme izi")):
        p = data / f
        if p.exists():
            try:
                c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=3)
                r = c.execute("PRAGMA quick_check").fetchone()[0]
                c.close()
                add("Veri", label, "ok" if r == "ok" else "hata", f"Sağlam, {p.stat().st_size / 1e6:.1f} MB" if r == "ok" else f"Bozuk: {r[:80]}")
            except sqlite3.Error as e:
                add("Veri", label, "hata", f"Okunamadı: {e}")
    ps = app.brain.status()["providers"]
    for p in ps:
        add("Modeller", p["label"], "ok" if not p["problem"] else "uyari", p["problem"] or f"{p['model']}" + (f", ilk söz {p['latency_ms']} ms" if p["latency_ms"] else ""), "" if not p["problem"] else "gizlilik")
    if all(p["problem"] for p in ps):
        add("Modeller", "Cevap verebilecek model", "hata", "Hiçbiri hazır değil: Gizlilik panelinden anahtar gir ya da Ollama'yı başlat", "gizlilik")
    if app.gate.lock:
        add("Modeller", "Dışarıya kapalı", "uyari", "Kilit açık; bulut ve canlı veri çalışmaz", "gizlilik")
    add("Ses", "Ses tanıma", "uyari" if app.stt.problem() else "ok", app.stt.problem() or "Hazır", "gamm" if app.stt.problem() else "")
    add("Ses", "Konuşma sesi", "uyari" if app.tts.problem() else "ok", app.tts.problem() or "Hazır", "gamm" if app.tts.problem() else "")
    live = getattr(app, "live", None)
    if live:
        add("Bağlantılar", "Canlı veri", "ok" if live.allowed() and not live.errors else "uyari", "; ".join(f"{k}: {e}" for k, e in live.errors.items()) or ("Açık" if live.allowed() else "Demo verisi gösteriliyor" if live.demo else "Kapalı; + menüsündeki bilgi kutusundan açılır"))
    for i, l, fn in app.checks:
        add("Bağlantılar", l, "hata" if fn() else "ok", fn() or "Sorun yok", "kopruler" if fn() else "")
    if app.stt.engines[0].problem() is None:
        e = app.stt.engines[0]
        size = sum(f.stat().st_size for f in e.path.glob("*.onnx")) / 1e6
        add("Ses", "Dinleme hızı", "uyari" if e.cost > 3 else "ok", f"Model {size:.0f} MB, {os.cpu_count()} çekirdek, " + (f"bir cümle {e.cost:.1f} sn".replace(".", ",") if e.cost else "henüz ölçülmedi"), "gamm" if e.cost > 3 else "")
    lags = [x for x in app.lags if time.time() - x["t"] < 86400]
    add("Ortam", "Takılmalar", "uyari" if lags else "ok", "; ".join(f"{time.strftime('%H:%M', time.localtime(x['t']))} {x['who']} {x['ms'] / 1000:.1f} sn ({x['during']})" for x in list(lags)[-6:]) or "Son 24 saatte takılma görülmedi")
    if app.quota and (bad := [p["label"] for p in ps if p["id"] != "ollama" and app.quota.blocked(p["id"])]):
        add("Modeller", "Bekletilen rotalar", "uyari", ", ".join(bad))
    return out


def register(app) -> None:
    app.lags = deque(maxlen=40)
    seen = {"state": "idle"}

    def note(who: str, ms: float, during: str) -> None:
        app.lags.append({"t": time.time(), "who": who, "ms": round(ms), "during": during[:80]})
        log.warning("takılma: %s %d ms, %s", who, ms, during[:80])

    last = {"t": time.monotonic(), "at": "", "stop": False}
    main = threading.get_ident()

    def watch() -> None:
        """Ayrı iş parçacığı: döngü susarsa o anda çalışan satırı günlüğe yazar (kullanıcı verisi yazılmaz)."""
        while not last["stop"]:
            time.sleep(1)
            if time.monotonic() - last["t"] > 5 and not last["at"] and (f := sys._current_frames().get(main)):
                rows = traceback.extract_stack(f)[-6:]
                last["at"] = " < ".join(f"{os.path.basename(r.filename)}:{r.lineno} {r.name}" for r in reversed(rows))
                log.warning("çekirdek 5 saniyedir cevap vermiyor: %s", last["at"])
                for i, g in list(sys._current_frames().items()):      # bekleten başka bir iş parçacığı olabilir
                    top = [f"{os.path.basename(r.filename)}:{r.lineno} {r.name}" for r in reversed(traceback.extract_stack(g)[-4:])]
                    if i not in (main, threading.get_ident()) and not top[0].endswith((" _worker", " wait")):
                        log.warning("  o sırada çalışan: %s", " < ".join(top))

    async def beat() -> None:                                    # çekirdek ne zaman, ne yaparken cevap veremedi?
        while True:
            last["t"] = time.monotonic()
            t = time.perf_counter()
            await asyncio.sleep(.25)
            if (gap := (time.perf_counter() - t - .25) * 1000) > 1500:
                note("çekirdek", min(gap, 600_000), last["at"] or seen["state"])
            last["at"] = ""

    async def on_state(ev):
        seen["state"] = str(ev.data["state"])

    async def boot():
        app.bus.on("state.changed", handler=on_state, name="doktor")
        app.spawn(beat())
        threading.Thread(target=watch, daemon=True, name="nobetci").start()
        if os.environ.get("GAMM_TAKILDI"):
            note("çekirdek", 30_000, "cevap vermedi, uygulama yeniden başlattı")
    app.starts.append(boot)

    async def halt():
        last["stop"] = True
    app.stops.append(halt)

    async def lag(d):
        note("pencere", max(0.0, min(600_000.0, float(d["ms"]))), str(d.get("during", "")))
    app.command("doctor.lag", lag)

    async def run(d):
        await app.brain.probe(force=True)
        return {"checks": checks(app), "usage": app.telemetry.report(float(d.get("days", 7))), "ts": time.time()}

    async def log_(d):
        p = app.cfg.data.parent / "gamm.log"                       # masaüstü uygulamasının günlüğü
        return p.read_text(encoding="utf-8", errors="replace")[-6000:] if os.environ.get("GAMM_ENV") and p.exists() else ""

    async def price(d):
        app.telemetry.price(str(d["model"])[:80], float(d["tin"]), float(d["tout"]))
    app.command("doctor.run", run)
    app.command("doctor.log", log_)
    app.command("doctor.price", price)

    async def heal() -> str:
        """Sesi baştan kurar; cevabın kendisi denemedir."""
        if not app.prefs.value["speak"]:
            await app.commands["prefs.set"]({"speak": True})
        if why := app.tts.problem():
            raise ToolError(f"sesim çalışmıyor: {why}. Panel > GAMM > Doğal ses'i kur")
        app.bus.publish("ui.command", {"name": "voice.reset"}, src="doktor")
        await asyncio.sleep(.3)
        return "Sesimi yeniledim. Şimdi duyuyor musunuz efendim? Duymuyorsanız Windows ses karıştırıcısında GAMM kısık ya da başka hoparlöre bağlı olabilir."
    app.tools.add(Tool("sesini_yenile", "", heal, None, says=((r"(?:gamm[, ]+)?(?:(?:ben )?(?:seni|sesini) (?:hiç |artık |şu an )?(?:duyamıyorum|duymuyorum|duyamadım)|sesin (?:hiç |artık |niye |neden )?(?:gelmiyor|çıkmıyor|gitti|yok|kesildi)|(?:niye |neden )?(?:konuşmuyorsun|sesli konuşmuyorsun)|sesini (?:aç|yenile|düzelt)|sesli konuş)[.!?]*", lambda m: {}),), model=False))

    def opened() -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "durum"}, src="doktor")
        return "Sorun gidericiyi açtım."
    app.tools.add(Tool("sorun_gider", "Sorun giderme ve kullanım ekranını açar", opened, None, says=((r"(?:sorun gider|sorunları gider|sağlık kontrolü|neyin var)[.!?]*", lambda m: {}),), hint=r"calismiyor|sorun|hata ver"))
