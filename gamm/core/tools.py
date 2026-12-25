"""Yeteneklerin TEK kaydı. Her yetenek bir kez tanımlanır ve üç yoldan kullanılır:

  1. Kullanıcı kalıbı ("sesi kıs")  -> modelsiz, anında      (origin="user")
  2. Model araç çağrısı             -> onay daha sıkı        (origin="assistant")
  3. Arayüz komutu                                            (origin="user")

Üçü de aynı izin matrisinden geçer; araç kendi iznini atlayamaz.
"""
from __future__ import annotations

import inspect
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .permissions import ACTIONS, Permissions
from .text import fold

log = logging.getLogger("gamm.tools")
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}


@dataclass(frozen=True)
class Tool:
    name: str
    about: str
    run: Callable[..., Any]                                    # sync ya da async; metin döndürür
    action: str | None = None                                  # izin matrisindeki satır (None: zararsız okuma)
    params: dict[str, tuple[str, str]] = field(default_factory=dict)      # ad -> (tür, açıklama)
    required: tuple[str, ...] = ()
    says: tuple[tuple[str, Callable[[re.Match], dict]], ...] = ()         # doğrudan Türkçe kalıplar
    hint: str = ""                                             # mesajda geçerse araç modele sunulur
    model: bool = True                                         # False: model bu aracı asla göremez
    yields: frozenset[str] = frozenset({"chat"})               # sonucun taşıdığı veri sınıfları
    schema: dict | None = None                                 # dış araç (MCP): JSON şeması olduğu gibi, run(args) tek sözlük alır
    detail: Callable[[dict], str] | None = None                # onay kartında gösterilecek satır

    def spec(self) -> dict:
        return {"name": self.name, "description": self.about, "parameters": self.schema or {
            "type": "object", "properties": {k: {"type": t, "description": d} for k, (t, d) in self.params.items()},
            "required": list(self.required)}}


class ToolError(Exception):
    """Kullanıcıya aynen gösterilebilecek hata."""


class Tools:
    def __init__(self, perms: Permissions):
        self.perms = perms
        self._all: dict[str, Tool] = {}
        self._says: list[tuple[re.Pattern, Callable, Tool]] = []

    def add(self, *tools: Tool) -> None:
        for t in tools:
            if t.name in self._all:
                raise ValueError(f"araç iki kez tanımlandı: {t.name}")
            if t.action is not None and t.action not in ACTIONS:
                raise ValueError(f"{t.name}: izin matrisinde olmayan eylem {t.action}")
            self._all[t.name] = t
            if t.action:
                self.perms.live.add(t.action)
            self._says += [(re.compile(p, re.I | re.S), fn, t) for p, fn in t.says]

    def has(self, name: str) -> bool:
        return name in self._all

    def named(self, names) -> list[Tool]:
        return [self._all[n] for n in names if n in self._all and self._all[n].model]

    def remove(self, prefix: str) -> None:
        self._all = {k: t for k, t in self._all.items() if not k.startswith(prefix)}

    def match(self, text: str) -> tuple[Tool, dict] | None:
        """Mesaj bilinen bir kalıpsa (araç, argümanlar)."""
        t = text.strip()
        t = " ".join(t.replace("İ", "i").split()) if len(t) < 60 else t      # re.I noktalı İ'yi eşlemez
        for pat, fn, tool in self._says:
            if (m := pat.fullmatch(t)) and (args := fn(m)) is not None:      # kalıp None derse sıradakine geçilir
                return tool, args
        return None

    def pick(self, text: str, limit: int = 8) -> list[Tool]:
        """Modele yalnızca konuyla ilgili araçlar gider: daha az jeton, daha az yanlış çağrı."""
        f = fold(text)
        return [t for t in self._all.values() if t.model and t.hint and re.search(t.hint, f)][:limit]

    def _args(self, tool: Tool, args: Any) -> dict:
        if not isinstance(args, dict):
            raise ToolError("geçersiz argüman")
        out = {}
        for k, (typ, _) in tool.params.items():
            v = args.get(k)
            if v is None or v == "":
                if k in tool.required:
                    raise ToolError(f"eksik bilgi: {k}")
                continue
            try:                                               # küçük modeller sayıyı metin olarak yollar
                if typ == "integer":
                    v = int(float(v))
                elif typ == "number":
                    v = float(v)
                elif typ == "boolean":
                    v = v if isinstance(v, bool) else str(v).lower() in ("true", "1", "evet")
                else:
                    v = str(v)[:4000]
            except (TypeError, ValueError):
                raise ToolError(f"anlaşılmayan değer: {k}") from None
            out[k] = v
        return out

    async def call(self, name: str, args: Any, origin: str) -> tuple[str, frozenset[str]]:
        tool = self._all.get(name)
        if tool is None or (origin != "user" and not tool.model):
            return "Böyle bir araç yok.", frozenset({"chat"})
        try:
            if tool.schema is not None and not isinstance(args, dict):
                raise ToolError("geçersiz argüman")
            a = args if tool.schema is not None else self._args(tool, args)
            if tool.action:
                what = tool.detail(a) if tool.detail else ", ".join(f"{k}: {v}" for k, v in a.items())
                if not await self.perms.allow(tool.action, origin, what):
                    return "İzin verilmedi, yapmadım.", frozenset({"chat"})
            r = tool.run(a) if tool.schema is not None else tool.run(**a)
            if inspect.isawaitable(r):
                r = await r
            return str(r), tool.yields
        except ToolError as e:
            return f"Olmadı: {e}", frozenset({"chat"})
        except Exception as e:
            log.exception("araç %s", name)
            return f"Olmadı: beklenmeyen hata ({type(e).__name__})", frozenset({"chat"})
