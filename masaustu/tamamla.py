"""Küçük kurulumun son adımı: büyük parçaları resmî kaynaklardan indirir, SHA-256 özetini doğrular ve yerleştirir."""
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent                 # ...\resources\kur
APP, PY = HERE.parents[1], HERE.parent / "python"
SITE, TMP = PY / "Lib" / "site-packages", HERE / "inen"


def fetch(url: str, sha: str) -> Path:
    f = TMP / url.rsplit("/", 1)[1]
    for n in range(4):
        try:
            h, done, shown = hashlib.sha256(), 0, 0
            with urllib.request.urlopen(url, timeout=40) as r, f.open("wb") as o:
                total = int(r.headers.get("content-length") or 0)
                while b := r.read(1 << 18):
                    o.write(b)
                    h.update(b)
                    done += len(b)
                    if total > 2e7 and done - shown > 1e7:
                        shown = done
                        print(f"   {done >> 20} / {total >> 20} MB", flush=True)
            if h.hexdigest() == sha:
                return f
            print("   Dosya bozuk indi, yeniden deneniyor", flush=True)
        except OSError as e:
            print(f"   Baglanti sorunu ({type(e).__name__}), yeniden deneniyor", flush=True)
        time.sleep(2 * n + 1)
    raise SystemExit("Indirilemedi. Internet baglantini kontrol edip kurulumu yeniden calistir.")


def put(z: zipfile.ZipFile, i: zipfile.ZipInfo, base: Path, rel: str) -> None:
    dst = (base / rel).resolve()
    if not dst.is_relative_to(base.resolve()):
        raise SystemExit("Beklenmeyen dosya yolu")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with z.open(i) as a, dst.open("wb") as b:
        shutil.copyfileobj(a, b)


def main() -> None:
    lst = json.loads((HERE / "liste.json").read_text(encoding="utf-8"))
    TMP.mkdir(exist_ok=True)
    print("Uygulama penceresi indiriliyor (150 MB)", flush=True)
    with zipfile.ZipFile(fetch(*lst["electron"])) as z:
        for i in z.infolist():
            n = i.filename
            if i.is_dir() or n.endswith("default_app.asar") or (n.startswith("locales/") and n not in ("locales/tr.pak", "locales/en-US.pak")):
                continue
            put(z, i, APP, "GAMM.exe" if n == "electron.exe" else n)
    for k, (url, sha) in enumerate(lst["wheels"], 1):
        print(f"Parca {k} / {len(lst['wheels'])}", flush=True)
        with zipfile.ZipFile(fetch(url, sha)) as z:
            for i in z.infolist():
                if i.is_dir():
                    continue
                m = re.match(r"[^/]+\.data/(\w+)/(.+)", i.filename)
                if not m:
                    put(z, i, SITE, i.filename)
                elif m[1] in ("purelib", "platlib"):
                    put(z, i, SITE, m[2])
                elif m[1] == "data" and re.fullmatch(r"msvcp140(_\d)?\.dll", m[2]):
                    put(z, i, PY, m[2])
                elif m[1] == "data" and not re.match(r"(?:bin|Scripts|share)/", m[2]):
                    put(z, i, SITE, m[2])
    shutil.rmtree(TMP, ignore_errors=True)
    print("Tamam", flush=True)


if __name__ == "__main__":
    sys.exit(main())
