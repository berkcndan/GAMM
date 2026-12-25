"""Beceri kataloğu: her beceri tek bir SKILL.md (ad, açıklama, tetik, araçlar + yönerge). Paketteki hazırlar ve kullanıcının ekledikleri.

Beceri yetki VERMEZ: yalnızca hangi araçların önerileceğini ve nasıl çalışılacağını söyler; her eylem yine izin matrisinden geçer.
Dışarıdan alınan beceri, tam metni gösterilip onaylanmadan kaydedilmez.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from ..core.config import ROOT
from ..core.store import read_json, write_json
from ..core.text import fold
from ..core.tools import Tool, ToolError
from .brain import NoRoute
from .providers import ProviderError

BUILTIN = ROOT / "gamm" / "beceriler"


def parse(text: str) -> dict:
    m = re.match(r"\ufeff?---\s*\n(.*?)\n---\s*\n(.*)", text.replace("\r\n", "\n"), re.S)
    if not m:
        raise ValueError("Beceri dosyası --- ile başlayan ad/açıklama bölümü içermeli.")
    head = {}
    for line in m[1].splitlines():
        if (k := re.match(r"([\w-]+)\s*:\s*(.*)", line)):
            head[k[1].lower()] = k[2].strip().strip("\"'")
    lst = lambda v: [x.strip().strip("\"'") for x in v.strip("[]").split(",") if x.strip()]
    name = re.sub(r"[^a-z0-9-]+", "-", fold(head.get("name", ""))).strip("-")[:60]
    if not name or not head.get("description") or not m[2].strip():
        raise ValueError("Becerinin adı, açıklaması ve yönergesi olmalı.")
    if len(m[2]) > 12000:
        raise ValueError("Yönerge çok uzun (en çok 12.000 karakter).")
    return {"name": name, "description": head["description"][:300], "tetik": lst(head.get("tetik") or head.get("triggers") or "")[:12],
            "araclar": lst(head.get("araclar") or head.get("allowed-tools") or "")[:12], "source": head.get("kaynak", ""), "body": m[2].strip()}


class Skills:
    def __init__(self, app):
        self.app, self.dir, self._state = app, app.cfg.data / "beceriler", app.cfg.data / "beceriler.json"
        raw = read_json(self._state, {})
        self.off: set[str] = set(raw.get("off", [])) if isinstance(raw, dict) else set()

    def all(self) -> list[dict]:
        out: dict[str, dict] = {}
        for base, own in ((BUILTIN, False), (self.dir, True)):
            for p in sorted(base.glob("*.md" if not own else "*/SKILL.md")):
                try:
                    s = parse(p.read_text(encoding="utf-8"))
                except (ValueError, OSError, UnicodeDecodeError):
                    continue
                out[s["name"]] = {**s, "own": own, "on": s["name"] not in self.off, "path": p}
        return list(out.values())

    def get(self, name: str) -> dict:
        n = re.sub(r"[^a-z0-9-]+", "-", fold(name)).strip("-")
        for s in self.all():
            if s["name"] == n:
                return s
        raise ValueError(f"“{name}” adlı beceri yok")

    def match(self, text: str) -> tuple[dict | None, str]:
        """'#ad ...' açıkça çağırır; yoksa tetik sözü geçiyorsa beceri kendiliğinden devreye girer."""
        if m := re.match(r"\s*#([\w-]+)\s*(.*)", text, re.S):
            try:
                return self.get(m[1]), m[2].strip() or text
            except ValueError:
                return None, text
        f = fold(text)
        for s in self.all():
            if s["on"] and any(re.search(rf"\b{re.escape(fold(t))}", f) for t in s["tetik"] if len(t) > 3):
                return s, text
        return None, text

    async def save_with_consent(self, text: str) -> str:
        s = parse(text)
        p = self.dir / s["name"] / "SKILL.md"
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        shown = "".join(difflib.unified_diff(old.splitlines(True), text.splitlines(True), "eski", "yeni")) if old else text
        unknown = [a for a in s["araclar"] if not self.app.tools.has(a)]
        if not await self.app.perms.allow("skill.write", "user", f"“{s['name']}” becerisi {'güncellenecek' if old else 'eklenecek'}. Metni oku: GAMM bu yönergeye uyacak." + (f" GAMM'da olmayan araçlar: {', '.join(unknown)}." if unknown else ""), preview=shown, kind="diff"):
            raise ValueError("Beceri kaydedilmedi.")
        p.parent.mkdir(parents=True, exist_ok=True)
        if old:
            p.with_suffix(".md.bak").write_text(old, encoding="utf-8")
        p.write_text(text, encoding="utf-8", newline="\n")
        return s["name"]

    async def improve(self, name: str) -> None:
        s = self.get(name)
        votes = [r["reason"] for r in self.app.traces.rows() if r["skill"] == name and r["vote"] == 0 and r["reason"]]
        from ..memory.iz import REASONS
        why = ", ".join(REASONS[v] for v in votes) or "cevaplar beğenilmedi"
        try:
            body = (await self.app.brain.ask(f"Bir asistan becerisinin yönergesi:\n<<<\n{s['body']}\n>>>\nKullanıcının şikâyetleri: {why}.\nYönergeyi bu şikâyetleri giderecek biçimde, en az değişiklikle yeniden yaz. Yalnızca yeni yönergeyi döndür.", heavy=True, max_tokens=1500)).strip()
        except (NoRoute, ProviderError) as e:
            raise ValueError(f"Model öneri yazamadı: {e}") from None
        await self.save_with_consent(f"---\nname: {name}\ndescription: {s['description']}\ntetik: {', '.join(s['tetik'])}\naraclar: {', '.join(s['araclar'])}\nkaynak: iyileştirildi\n---\n{body}\n")

    def set(self, name: str, on: bool) -> None:
        (self.off.discard if on else self.off.add)(name)
        write_json(self._state, {"off": sorted(self.off)})


def register(app) -> None:
    k = app.skills = Skills(app)
    app.perms.live.add("skill.write")
    app.assistant.skills = k

    def use(ad: str) -> str:
        try:
            s = k.get(ad)
        except ValueError as e:
            raise ToolError(str(e)) from None
        return f"“{s['name']}” yönergesi:\n{s['body']}"

    def listing() -> str:
        return "Beceriler:\n" + "\n".join(f"- #{s['name']}: {s['description']}" for s in k.all() if s["on"])
    app.tools.add(Tool("beceri_kullan", "Katalogdaki bir becerinin yönergesini getirir", use, None, {"ad": ("string", "Beceri adı")}, ("ad",), hint=r"beceri"),
                  Tool("beceriler", "Beceri kataloğunu listeler", listing, None, says=((r"(?:becerilerin|beceriler|neler yapabilirsin)(?: neler)?[.!?]*", lambda m: {}),), hint=r"beceri"))

    async def view(d):
        return [{x: s[x] for x in ("name", "description", "tetik", "araclar", "source", "own", "on", "body")} for s in k.all()]

    async def save(d):
        return await k.save_with_consent(str(d["text"])[:20000])

    async def set_(d):
        k.set(k.get(str(d["name"]))["name"], bool(d["on"]))

    async def delete(d):
        s = k.get(str(d["name"]))
        if s["own"] and await app.perms.allow("memory.delete", "user", f"“{s['name']}” becerisi silinecek."):
            Path(s["path"]).unlink()
    for n, f in (("view", view), ("save", save), ("set", set_), ("delete", delete)):
        app.command(f"skill.{n}", f)
