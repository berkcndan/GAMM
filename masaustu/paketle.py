"""Windows kurulum dosyasını üretir (Linux'ta çalışır).   python3 masaustu/paketle.py <önbellek> <GAMM-Kur.exe>

Gerekenler: makensis (nsis) ve npm. Electron ve Python'un sürümü ve SHA-256 özeti sabittir; Python paketleri sürüm kilitlidir.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SURUM = json.loads((HERE / "package.json").read_text())["version"]
EL, PY = "45.8.2", "3.13.17"
FILES = {
    "electron.zip": (f"https://github.com/electron/electron/releases/download/v{EL}/electron-v{EL}-win32-x64.zip", "995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3"),
    "python.zip": (f"https://api.nuget.org/v3-flatcontainer/python/{PY}/python.{PY}.nupkg", "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5"),
}
PIP = """fastapi==0.168.4 opentelemetry-api==1.45.0 uvicorn==0.55.0 httpx==0.29.0 sherpa-onnx==1.13.8 sherpa-onnx-core==1.13.8 numpy==2.5.3
psutil==7.2.2 websockets==17.4 httptools==0.9.0 colorama==0.4.6 msvc-runtime==14.51.36231 pytest==9.1.1
pytest-asyncio==1.5.0 click==8.5.0 h11==0.16.0 anyio==4.15.1 idna==3.20 sniffio==1.3.1
starlette==1.7.0 pydantic==2.13.5 pydantic-core==2.46.5 annotated-types==0.8.0 annotated-doc==0.0.7 typing-extensions==4.16.0
typing-inspection==0.4.5 httpcore==1.0.9 certifi==2026.11.20 iniconfig==2.3.1 packaging==26.3 pluggy==1.6.0
pygments==2.21.0""".split()
SKIP = {"guncelleme", "indir", "__pycache__", ".pytest_cache", "data", ".venv", ".git", "masaustu", "node_modules", ".env"}


def fetch(name: str, cache: Path) -> Path:
    url, sha = FILES[name]
    f = cache / name
    if not f.exists():
        urllib.request.urlretrieve(url, f)
    if hashlib.sha256(f.read_bytes()).hexdigest() != sha:
        raise SystemExit(f"özet tutmuyor: {name}")
    return f


def check_deps(site: Path) -> None:
    """Windows'ta gereken her bağımlılık pakette ve sürümü uygun mu? Eksikse paket üretilmez."""
    from importlib.metadata import distributions
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name as canon
    env = {"sys_platform": "win32", "platform_system": "Windows", "os_name": "nt", "platform_machine": "AMD64", "python_version": "3.13", "python_full_version": PY, "implementation_name": "cpython",
           "platform_python_implementation": "CPython", "extra": ""}
    have = {canon(d.metadata["Name"]): d for d in distributions(path=[str(site)])}
    bad = []
    for d in have.values():
        for r in map(Requirement, d.requires or ()):
            if r.marker and not r.marker.evaluate(env):
                continue
            got = have.get(canon(r.name))
            if not got or not r.specifier.contains(got.version, prereleases=True):
                bad.append(f"{d.metadata['Name']} -> {r} (var olan: {got.version if got else 'yok'})")
    if bad:
        raise SystemExit("Eksik ya da uyumsuz bağımlılık:\n" + "\n".join(bad))


APP_FILES = ("package.json", "onyukle.js", "main.js", "nobet.js", "yayin.js", "yayin-onyukleme.js", "yayin-ust.js", "yayin.html", "cubuk.js", "cubuk.html", "secici-onyukleme.js", "secici.html", "secici.js", "acilis.html", "gamm.ico", "gamm.png")


def update(out: Path, notes: list[str]) -> None:
    """Uygulama içi güncelleme: guncelleme/paket.zip + surum.json. Yalnızca kod ve kabuk; taban değişmez."""
    from io import BytesIO
    taban = int(re.search(r"^TABAN = (\d+)", (ROOT / "gamm/bridges/guncelle.py").read_text(encoding="utf-8"), re.M)[1])
    b = BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for f in APP_FILES:
            z.write(HERE / f, f"app/{f}")
        for base in ("gamm", "tests", "docs", "pyproject.toml", "README.md"):
            for p in [ROOT / base] if (ROOT / base).is_file() else sorted((ROOT / base).rglob("*")):
                if p.is_file() and not {"__pycache__", ".pytest_cache"} & set(p.parts):
                    z.write(p, f"kod/{p.relative_to(ROOT).as_posix()}")
    raw = b.getvalue()
    out.mkdir(parents=True, exist_ok=True)
    (out / "paket.zip").write_bytes(raw)
    (out / "surum.json").write_text(json.dumps({"surum": SURUM, "taban": taban, "sha256": hashlib.sha256(raw).hexdigest(), "boyut": len(raw), "notlar": notes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(SURUM, len(raw) >> 10, "KB")


def main(cache: Path, out: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    app = cache / "paket"
    shutil.rmtree(app, ignore_errors=True)
    app.mkdir()
    with zipfile.ZipFile(fetch("electron.zip", cache)) as z:
        z.extractall(app)
    (app / "resources" / "default_app.asar").unlink()
    for p in (app / "locales").glob("*.pak"):
        if p.stem not in ("tr", "en-US"):
            p.unlink()
    py = app / "resources" / "python"
    with zipfile.ZipFile(fetch("python.zip", cache)) as z:
        for i in z.infolist():
            if i.filename.startswith("tools/") and not i.is_dir() and not re.search(r"/(?:test|idlelib|tkinter|turtledemo|ensurepip|lib2to3)/|/(?:tcl|include|libs)/|/_?t(?:k|cl)\w*\.(?:pyd|dll)$", i.filename):
                dst = py / i.filename[6:]
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(z.read(i))
    site = py / "Lib" / "site-packages"
    shutil.rmtree(site, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--no-compile", "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.13",
                    "--target", str(site), *PIP], check=True)
    check_deps(site)
    for d in ("bin", "Scripts", "share"):
        shutil.rmtree(site / d, ignore_errors=True)
    for dll in list(site.rglob("msvcp140*.dll")) + list(py.glob("msvcp140*.dll")):      # yeni kurulmuş Windows'ta eksik olabilen dosya
        if re.fullmatch(r"msvcp140(_\d)?\.dll", dll.name) and dll.parent != py:
            shutil.copy2(dll, py / dll.name)
    code = app / "resources" / "kod"
    shutil.copytree(ROOT, code, ignore=lambda d, names: [n for n in names if (n in SKIP and not (n == "data" and Path(d).name == "ui")) or n.endswith((".pyc", ".bat", ".sh", ".egg-info"))])
    shell = app / "resources" / "app"
    shell.mkdir()
    for f in ("package.json", "onyukle.js", "main.js", "nobet.js", "yayin.js", "yayin-onyukleme.js", "yayin-ust.js", "yayin.html", "cubuk.js", "cubuk.html", "secici-onyukleme.js", "secici.html", "secici.js", "acilis.html", "gamm.ico", "gamm.png"):
        shutil.copy2(HERE / f, shell / f)
    # GAMM.exe: simge ve ad
    tool = cache / "resedit"
    if not (tool / "node_modules/resedit").exists():
        tool.mkdir(exist_ok=True)
        subprocess.run(["npm", "install", "--silent", "--no-audit", "--no-fund", "--ignore-scripts", "--prefix", str(tool), "resedit@3.1.1"], check=True)
    (tool / "ad.mjs").write_text("""import fs from 'node:fs'; import * as R from 'resedit'; const [src, dst, ico, v] = process.argv.slice(2);
const exe = R.NtExecutable.from(fs.readFileSync(src)), res = R.NtExecutableResource.from(exe), icon = R.Data.IconFile.from(fs.readFileSync(ico)), g = R.Resource.IconGroupEntry.fromEntries(res.entries);
for (const x of g) R.Resource.IconGroupEntry.replaceIconsForResource(res.entries, x.id, x.lang, icon.icons.map((i) => i.data));
const vi = R.Resource.VersionInfo.fromEntries(res.entries)[0], lang = vi.getAllLanguagesForStringValues()[0], n = [...v.split('.').map(Number), 0]; vi.setFileVersion(...n); vi.setProductVersion(...n);
vi.setStringValues(lang, { ProductName: 'GAMM', FileDescription: 'GAMM', CompanyName: 'GAMM', InternalName: 'GAMM', OriginalFilename: 'GAMM.exe', LegalCopyright: 'Electron (MIT) ile paketlendi', FileVersion: v, ProductVersion: v }); vi.outputToResourceEntries(res.entries);
res.outputResource(exe); fs.writeFileSync(dst, Buffer.from(exe.generate()));""")
    subprocess.run(["node", str(tool / "ad.mjs"), str(app / "electron.exe"), str(app / "GAMM.exe"), str(HERE / "gamm.ico"), SURUM], check=True)
    (app / "electron.exe").unlink()
    print("paket", sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) >> 20, "MB")
    if out.name != "-":
        subprocess.run(["makensis", "-V2", "-INPUTCHARSET", "UTF8", f"-DKAYNAK={app}", f"-DCIKTI={out.resolve()}", f"-DSURUM={SURUM}", "kur.nsi"], check=True, cwd=HERE)
        print(out, out.stat().st_size >> 20, "MB")


def small(cache: Path, out: Path) -> None:
    """main() ile hazırlanan paketten küçük kurulum: Electron ve Python paketleri kullanıcıda, özetleri doğrulanarak iner."""
    src, dst = cache / "paket" / "resources", cache / "kucuk"
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst / "resources", ignore=lambda d, n: [x for x in n if x == "site-packages"])
    wheels = cache / "wheels"
    shutil.rmtree(wheels, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.13", "-d", str(wheels), *PIP], check=True)
    lst = []
    for w in sorted(wheels.glob("*.whl")):
        name, ver = w.name.split("-")[:2]
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name.replace('_', '-')}/{ver}/json") as r:
            u = next(u for u in json.load(r)["urls"] if u["filename"] == w.name)
        if hashlib.sha256(w.read_bytes()).hexdigest() != u["digests"]["sha256"]:
            raise SystemExit(f"özet tutmuyor: {w.name}")
        lst.append((u["url"], u["digests"]["sha256"]))
    kur = dst / "resources" / "kur"
    kur.mkdir()
    shutil.copy2(HERE / "tamamla.py", kur)
    (kur / "liste.json").write_text(json.dumps({"electron": FILES["electron.zip"], "wheels": lst}))
    subprocess.run(["makensis", "-V2", "-INPUTCHARSET", "UTF8", "-DKUCUK=1", f"-DKAYNAK={dst}", f"-DCIKTI={out.resolve()}", f"-DSURUM={SURUM}", "kur.nsi"], check=True, cwd=HERE)


if __name__ == "__main__":
    if sys.argv[1] == "--guncelleme":                 # python3 masaustu/paketle.py --guncelleme guncelleme "not 1" "not 2"
        sys.exit(update(Path(sys.argv[2]), sys.argv[3:]))
    if sys.argv[1] == "--kucuk":
        sys.exit(small(Path(sys.argv[2]).resolve(), Path(sys.argv[3])))
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
