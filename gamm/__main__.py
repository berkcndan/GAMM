"""python -m gamm [--uygulama] [--tarayici-acma]. Kullanıcı bunu değil, GAMM uygulamasını (masaustu/) açar."""
from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
import threading
import webbrowser

import uvicorn

from .core import dinle, isci
from .core.app import App
from .core.config import Config
from .core.kabuk import Shell
from .core.server import create
from .eklenti import attach


def run_under_shell(app: App, server: uvicorn.Server) -> None:
    """Uygulama kapanınca (hat kesilince) çekirdek de kapanır."""
    shell = app.egress.shell = Shell()

    def event(e: dict) -> None:
        if e["event"] == "closed" and (accounts := getattr(app, "accounts", None)) and e.get("k") in accounts.win:
            accounts.win[e["k"]].on_close()
        if e["event"] == "yayin" and app.stream_event:
            app.stream_event(e)
        if e["event"] == "shot":                                   # Ctrl+Alt+S: kare kabukta bekliyor, ders ekranı onu ister
            app.bus.publish("ui.command", {"name": "stage.open", "stage": "ders", "arg": {"ss": True, "last": True}}, src="kabuk")
    shell.on_event = event

    async def boot() -> None:
        shell.start(lambda: setattr(server, "should_exit", True))
    app.starts.insert(0, boot)
    server.run()


def check(cfg: Config) -> None:
    from .bridges.doktor import checks

    async def run() -> int:
        app = App(cfg)
        attach(app)
        await app.brain.probe(force=True)
        rows = checks(app)
        for r in rows:
            print(f"[{ {'ok': ' ok ', 'uyari': 'uyar', 'hata': 'HATA'}[r['state']] }] {r['group']} / {r['name']}: {r['text']}")
        await app.stop()
        return sum(r["state"] == "hata" for r in rows)
    sys.exit(1 if asyncio.run(run()) else 0)


def trial(cfg: Config) -> None:
    async def run() -> list[str]:
        app = App(cfg)
        attach(app)
        create(app)
        bad = [f"{l}: {fn()}" for _, l, fn in app.checks if "yüklenemedi" in str(fn())]
        await app.stop()
        return bad
    if bad := asyncio.run(run()):
        sys.exit("; ".join(bad))


def main() -> None:
    ap = argparse.ArgumentParser(prog="gamm")
    ap.add_argument("--tarayici-acma", action="store_true")
    ap.add_argument("--uygulama", action="store_true", help="masaüstü kabuğu başlatır; tarayıcı açılmaz")
    ap.add_argument("--kontrol", action="store_true", help="ortamı, bağımlılıkları ve veriyi denetler, sonra çıkar")
    ap.add_argument("--deneme", action="store_true", help="güncelleme öncesi sınama: her modül yükleniyor mu?")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = Config.load()
    url = f"http://127.0.0.1:{cfg.port}"
    if a.deneme:
        return trial(cfg)
    if a.kontrol:
        return check(cfg)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", cfg.port)) == 0:
            print(f"GAMM zaten çalışıyor ya da {cfg.port} dolu: {url}")
            if not a.tarayici_acma:
                webbrowser.open(url)
            sys.exit(1)
    dinle.install()
    isci.preload()
    workers = isci.pool(isci.COUNT, "is")
    app = App(cfg)
    attach(app)
    app.workers = workers
    server = uvicorn.Server(uvicorn.Config(create(app), host="127.0.0.1", port=cfg.port, log_level="warning",
                                           ws_max_size=48 << 20))
    if a.uygulama:
        return run_under_shell(app, server)
    print(f"GAMM hazır: {url}")
    if not a.tarayici_acma:
        threading.Timer(1.0, webbrowser.open, (url,)).start()
    server.run()


if __name__ == "__main__":
    main()
