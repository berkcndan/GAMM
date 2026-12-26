"""Telefon uygulamasını derler: ANDROID_HOME=… GAMM_IMZA=imza.jks GAMM_IMZA_SIFRE=… python3 telefon/derle.py cikti.apk [--deneme]"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE, SDK = Path(__file__).parent, Path(os.environ["ANDROID_HOME"])
ROOT, BT, JAR = HERE.parent, sorted((SDK / "build-tools").iterdir())[-1], sorted((SDK / "platforms").iterdir())[-1] / "android.jar"
surum = re.search(r'"(.+)"', (ROOT / "gamm/__init__.py").read_text(encoding="utf-8").split("__version__")[1])[1]
kod = sum(int(x) * k for x, k in zip(surum.split("."), (10000, 100, 1)))
deneme = "127.0.0.1" if "--deneme" in sys.argv else ""
run = lambda *a: subprocess.run([str(x) for x in a], check=True)

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "a/ara").mkdir(parents=True)
    for f in ("index.html", "ara.js", "ara.css", "hat.js", "kask.js", "kask-cizgi.js"):
        shutil.copy(ROOT / "docs/ara" / f, t / "a/ara" / f)
        if deneme:                                               # öykünücü: adresler `adb reverse` ile bu bilgisayara bağlanır
            x = (t / "a/ara" / f).read_text(encoding="utf-8").replace("wss://0.peerjs.com/", f"ws://{deneme}:11994/").replace("connect-src wss://0.peerjs.com", "connect-src ws:")
            (t / "a/ara" / f).write_text(x, encoding="utf-8")
    m = (HERE / "AndroidManifest.xml").read_text(encoding="utf-8")
    (t / "AndroidManifest.xml").write_text(m.replace('usesCleartextTraffic="false"', 'usesCleartextTraffic="true"') if deneme else m, encoding="utf-8")
    run(BT / "aapt2", "compile", "--dir", HERE / "res", "-o", t / "res.zip")
    run(BT / "aapt2", "link", "-I", JAR, "--manifest", t / "AndroidManifest.xml", "--min-sdk-version", 26, "--target-sdk-version", 35, "--version-code", kod, "--version-name", surum, "--java", t / "gen", "-A", t / "a", "-o", t / "b.apk", t / "res.zip")
    (t / "gen/gamm/telefon/BuildConfig.java").write_text(f'package gamm.telefon; final class BuildConfig {{ static final String SURUM = "{surum}", NTFY = "{f'http://{deneme}:11990/' if deneme else 'https://ntfy.sh/'}"; }}')
    run("javac", "-nowarn", "-encoding", "UTF-8", "--release", 11, "-cp", JAR, "-d", t / "cls", *HERE.rglob("*.java"), *(t / "gen").rglob("*.java"))
    (t / "dex").mkdir()
    run(BT / "d8", "--release", "--min-api", 26, "--lib", JAR, "--output", t / "dex", *(t / "cls").rglob("*.class"))
    with zipfile.ZipFile(t / "b.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(t / "dex/classes.dex", "classes.dex")
    run(BT / "zipalign", "-f", 4, t / "b.apk", t / "c.apk")
    run(BT / "apksigner", "sign", "--ks", os.environ["GAMM_IMZA"], "--ks-pass", "env:GAMM_IMZA_SIFRE", "--out", sys.argv[1], t / "c.apk")
print(surum, kod, Path(sys.argv[1]).stat().st_size >> 10, "KB")
