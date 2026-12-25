"""Kontrollü self-edit. Canlı koda doğrudan dokunulmaz:

  istek -> model yama önerir -> AYRI KOPYADA uygulanır -> değişikliği görürsün -> onayla testler o kopyada koşar
        -> hepsi geçerse ikinci onayla canlı koda yazılır (yedekli, geri alınabilir) -> yeniden başlatınca etkin olur

Gizlilik, izin ve bu dosyanın kendisi yamayla değiştirilemez; var olan testler de değiştirilemez, yalnızca yenisi eklenir.
"""
from __future__ import annotations

import ast
import asyncio
import difflib
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from ..core.config import ROOT
from ..core.store import read_json, write_json
from ..core.tools import Tool
from .brain import NoRoute, find_json
from .providers import ProviderError

PROTECTED = {f"gamm/{p}" for p in ("core/privacy.py", "core/egress.py", "core/consent.py", "core/permissions.py", "core/approvals.py", "core/server.py",
                                   "core/config.py", "core/tools.py", "core/store.py", "brain/selfedit.py", "bridges/guncelle.py", "eklenti.py", "kur.py", "__main__.py")} | {"tests/conftest.py"}
EXT = {".py", ".js", ".mjs", ".css", ".html", ".md"}
SKIP = {"data", ".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", "venv", ".env", "vendor"}
BLOCK = re.compile(r"DOSYA:[ \t]*(\S+)[ \t]*\n<{5,} ?ESK[Iİ][ \t]*\n(.*?)^={5,}[ \t]*\n(.*?)^>{5,} ?YEN[Iİ]", re.S | re.M)
PICK = "GAMM adlı Python/JS asistanının kaynak dosyaları:\n%s\n\nİstek: %s\n\nBu istek için değişmesi gereken en az sayıda dosyayı seç (en çok 4). Yalnızca JSON: {\"dosyalar\":[\"gamm/...\"]}"
EDIT = """GAMM'ın kaynak kodunda şu isteği yerine getiren en küçük değişikliği yaz: %s

Her değişiklik için birebir bu biçimi kullan (başka açıklama yazma):
DOSYA: gamm/ornek.py
<<<<<<< ESKI
dosyada BİR KEZ geçen, birebir aynı satırlar
=======
yeni satırlar
>>>>>>> YENI
Yeni dosya için ESKI bölümünü boş bırak. Var olan testleri değiştirme; yeni test dosyası tests/test_yama_*.py olabilir. Ağa erişen kod yazma.

%s"""


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def parse(text: str) -> list[tuple[str, str, str]]:
    out = [(p.strip("`"), o, n) for p, o, n in BLOCK.findall(text.replace("\r\n", "\n"))]
    if not out:
        raise ValueError("Yama biçimi anlaşılmadı.")
    return out


def check_path(p: str) -> str:
    parts = Path(p).parts
    if Path(p).is_absolute() or ".." in parts or "\\" in p or not parts or parts[0] not in ("gamm", "tests") or Path(p).suffix not in EXT or set(parts) & SKIP:
        raise ValueError(f"Bu dosyaya yama yazılamaz: {p}")
    p = "/".join(parts)
    if p in PROTECTED:
        raise ValueError(f"{p} korumalı: gizlilik ve izin katmanı yamayla değiştirilemez.")
    return p


class Workshop:
    def __init__(self, app, root: Path = ROOT):
        self.app, self.root, self.dir = app, root, app.cfg.data / "atolye"
        raw = read_json(self.dir / "yamalar.json", [])
        self.items: list[dict] = [i for i in raw if isinstance(i, dict) and "id" in i] if isinstance(raw, list) else []
        self.busy = asyncio.Lock()

    def get(self, pid: str) -> dict:
        for i in self.items:
            if i["id"] == pid:
                return i
        raise ValueError("yama bulunamadı")

    def mark(self, item: dict, status: str, **kw) -> None:
        item.update(status=status, **kw)
        write_json(self.dir / "yamalar.json", self.items[-20:])
        self.app.bus.publish("self.changed", {"id": item["id"], "status": status}, src="atolye")

    def files(self) -> dict[str, str]:
        out = {}
        for base in ("gamm", "tests"):
            for p in sorted((self.root / base).rglob("*")):
                rel = p.relative_to(self.root).as_posix()
                if p.is_file() and p.suffix in EXT and not set(p.relative_to(self.root).parts) & SKIP and rel not in PROTECTED:
                    out[rel] = " ".join(p.read_text(encoding="utf-8", errors="replace")[:140].split())
        return out

    async def _ask(self, prompt: str, tokens: int) -> str:
        try:
            return await self.app.brain.ask(prompt, system="Dikkatli bir yazılımcısın. İstenen biçimin dışına çıkma.", heavy=True, max_tokens=tokens)
        except NoRoute as e:
            raise ValueError("Yama yazacak model yok: " + "; ".join(t["why"] for t in e.trace)) from None
        except ProviderError as e:
            raise ValueError(f"Model cevabı yarıda kaldı: {e}") from None

    async def draft(self, wish: str) -> str:
        known = self.files()
        j = find_json(await self._ask(PICK % ("\n".join(f"{p}: {d[:90]}" for p, d in known.items() if not p.startswith("tests/")), wish), 300))
        picked = [p for p in (j.get("dosyalar") if isinstance(j, dict) else []) or [] if p in known][:4]
        if not picked:
            raise ValueError("Bu istek için hangi dosyanın değişeceği anlaşılamadı. Daha somut yaz.")
        src = "\n\n".join(f"--- {p} ---\n{(self.root / p).read_text(encoding='utf-8')}" for p in picked)
        return await self._ask(EDIT % (wish, src), 6000)

    def prepare(self, wish: str, patch: str) -> dict:
        """Yamayı ayrı kopyada uygular. Canlı dosyalar yalnızca OKUNUR."""
        edits = [(check_path(p), o, n) for p, o, n in parse(patch)]
        pid = time.strftime("%y%m%d-") + uuid.uuid4().hex[:6]
        work = self.dir / pid / "kopya"
        work.mkdir(parents=True)
        ignore = lambda d, names: [n for n in names if n in SKIP - {"vendor", "data"} or n.endswith(".pyc")]
        for item in ("gamm", "tests", "docs"):
            if (self.root / item).exists():
                shutil.copytree(self.root / item, work / item, ignore=ignore)
        for f in ("pyproject.toml", "README.md"):
            if (self.root / f).exists():
                shutil.copy2(self.root / f, work / f)
        base: dict[str, str | None] = {}
        try:
            for p, old, new in edits:
                f, live = work / p, self.root / p
                base.setdefault(p, sha(live.read_bytes()) if live.exists() else None)
                if p.startswith("tests/") and live.exists():
                    raise ValueError(f"{p}: var olan testler değiştirilemez, yeni dosya ekle.")
                if not old.strip():
                    if f.exists():
                        raise ValueError(f"{p} zaten var; değişecek satırlar gösterilmemiş.")
                    f.parent.mkdir(parents=True, exist_ok=True)
                    text = new
                else:
                    cur = f.read_text(encoding="utf-8") if f.exists() else ""
                    if cur.count(old) != 1 and cur.count(old.rstrip("\n")) == 1:      # satırın yalnızca bir parçası gösterilmiş
                        old, new = old.rstrip("\n"), new.rstrip("\n")
                    if cur.count(old) != 1:
                        raise ValueError(f"{p}: değişecek bölüm dosyada {cur.count(old)} kez geçiyor, bir kez geçmeli.")
                    text = cur.replace(old, new)
                f.write_text(text, encoding="utf-8", newline="\n")
                if p.endswith(".py"):
                    try:
                        ast.parse(text)
                    except SyntaxError as e:
                        raise ValueError(f"{p}: sözdizimi hatası, satır {e.lineno}") from None
        except (ValueError, UnicodeDecodeError):
            shutil.rmtree(self.dir / pid)
            raise
        diff = "".join("".join(difflib.unified_diff(
            (self.root / p).read_text(encoding="utf-8").splitlines(True) if base[p] else [], (work / p).read_text(encoding="utf-8").splitlines(True), f"canlı/{p}", f"yama/{p}")) for p in base)
        item = {"id": pid, "wish": wish[:300], "files": list(base), "base": base, "made": {p: sha((work / p).read_bytes()) for p in base}, "diff": diff[:60000], "ts": time.time(), "log": ""}
        self.items.append(item)
        self.mark(item, "hazir")
        return item

    def _same(self, item: dict, folder: Path, want: dict) -> bool:
        return all((sha((folder / p).read_bytes()) if (folder / p).exists() else None) == h for p, h in want.items())

    async def test(self, item: dict) -> None:
        work = self.dir / item["id"] / "kopya"
        keep = {"PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR", "LANG", "PYTHONPATH", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "PATHEXT"}
        env = {**{k: v for k, v in os.environ.items() if k.upper() in keep}, "GAMM_DATA": str(work / "test-veri"), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        jobs = [("Python testleri", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"])]
        if node := shutil.which("node"):
            js = [p for p in item["files"] if p.endswith((".js", ".mjs"))]
            jobs += [(f"Sözdizimi: {p}", [node, "--check", p]) for p in js]
            if (work / "tests/js").exists():
                jobs.append(("Arayüz testleri", [node, "--test", *[f"tests/js/{f.name}" for f in sorted((work / "tests/js").glob("*.mjs"))]]))
        log, ok = [], True

        def go(cmd):
            try:
                r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240, stdin=subprocess.DEVNULL)
                return r.returncode, (r.stdout + r.stderr).strip()[-3000:]
            except subprocess.TimeoutExpired:
                return 1, "240 saniyede bitmedi"
        self.mark(item, "test")
        for name, cmd in jobs:
            code, out = await asyncio.to_thread(go, cmd)
            ok &= code == 0
            if "No module named pytest" in out:
                out = "pytest kurulu değil:  pip install pytest pytest-asyncio"
            log.append(f"{'✓' if code == 0 else '✗'} {name}\n{out if code else out.splitlines()[-1] if out else ''}")
        if not node and any(p.endswith((".js", ".mjs", ".css", ".html")) for p in item["files"]):
            log.append("! Node.js yok: arayüz değişikliği test EDİLMEDİ, değişikliği kendin gözden geçir.")
        same = self._same(item, work, item["made"])                       # testler yamayı değiştirmiş olamaz
        self.mark(item, "gecti" if ok and same else "kaldi", log="\n\n".join(log) + ("" if same else "\n\n✗ Yama testler sırasında değişti."))

    def apply(self, item: dict) -> None:
        work, back = self.dir / item["id"] / "kopya", self.dir / item["id"] / "yedek"
        if item["status"] != "gecti" or not self._same(item, work, item["made"]):
            raise ValueError("Yalnızca testlerden geçmiş ve değişmemiş yama uygulanır.")
        if not self._same(item, self.root, item["base"]):
            raise ValueError("Canlı dosyalar yama hazırlandıktan sonra değişmiş. Yamayı yeniden hazırla.")
        for p in item["files"]:
            if item["base"][p]:
                (back / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.root / p, back / p)
        for p in item["files"]:
            dst = self.root / p
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(dst.suffix + ".yeni")
            shutil.copyfile(work / p, tmp)
            os.replace(tmp, dst)
        self.mark(item, "uygulandi")

    def undo(self, item: dict) -> None:
        if item["status"] != "uygulandi" or not self._same(item, self.root, item["made"]):
            raise ValueError("Dosyalar uygulamadan sonra değişmiş; elle geri alman gerekir. Yedek: " + str(self.dir / item["id"] / "yedek"))
        for p in item["files"]:
            if item["base"][p]:
                shutil.copyfile(self.dir / item["id"] / "yedek" / p, self.root / p)
            else:
                (self.root / p).unlink()
        self.mark(item, "gerialindi")


def register(app) -> None:
    w = app.workshop = Workshop(app)
    app.perms.live.update({"self.patch", "self.apply"})

    async def view(d):
        return [{k: i.get(k) for k in ("id", "wish", "files", "diff", "status", "log", "ts")} for i in w.items[-20:][::-1]]

    async def propose(d):
        wish = " ".join(str(d.get("wish", "")).split())[:1000]
        if w.busy.locked():
            raise ValueError("Şu an başka bir yama üzerinde çalışılıyor.")
        async with w.busy:
            patch = str(d.get("patch") or "")
            if not patch:
                if not wish:
                    raise ValueError("Ne değişsin?")
                if not await app.perms.allow("self.patch", "user", f"GAMM kendi kaynak kodundan ilgili dosyaları modele gösterip yama yazacak: {wish}"):
                    return None
                patch = await w.draft(wish)
            return {"id": (await asyncio.to_thread(w.prepare, wish or "Elle yapıştırılan yama", patch))["id"]}

    async def test(d):
        i = w.get(str(d["id"]))
        async with w.busy:
            if i["status"] == "uygulandi":
                raise ValueError("Bu yama zaten uygulandı.")
            if await app.perms.allow("self.patch", "user", "Testler, yamanın kodunu ayrı bir kopyada ÇALIŞTIRIR. Önce değişikliği oku.", preview=i["diff"], kind="diff"):
                await w.test(i)

    async def apply(d):
        i = w.get(str(d["id"]))
        async with w.busy:
            if await app.perms.allow("self.apply", "user", f"Canlı koda yazılacak: {', '.join(i['files'])}. Yedek alınır, geri alabilirsin.", preview=i["diff"], kind="diff"):
                w.apply(i)

    async def undo(d):
        i = w.get(str(d["id"]))
        async with w.busy:
            if await app.perms.allow("self.apply", "user", f"Eski hâline dönecek: {', '.join(i['files'])}"):
                w.undo(i)
    for n, f in (("view", view), ("propose", propose), ("test", test), ("apply", apply), ("undo", undo)):
        app.command(f"self.{n}", f)

    def opened(istek: str = "") -> str:
        app.bus.publish("ui.command", {"name": "stage.open", "stage": "atolye", "arg": {"wish": istek} if istek else None}, src="atolye")
        return "Yama atölyesini açtım. Hiçbir şey sen onaylamadan değişmez."
    app.tools.add(Tool("yama_atolyesi", "GAMM'ın kendi koduna değişiklik isteği için atölyeyi açar (uygulamaz)", opened, None, {"istek": ("string", "Ne değişsin")}, (),
                       ((r"(?:kendine|kendini|koduna|gamm['’]?[ae]) (?:şunu )?(?:ekle|değiştir|geliştir)\s*[:,]\s*(.+)", lambda m: {"istek": m[1]}), (r"yama atölyesini aç[.!?]*", lambda m: {})),
                       hint=r"kendine ekle|kendini gelistir|kodunu|yama"))
