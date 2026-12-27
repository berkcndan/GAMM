"""Arayüz dosyaları. Starlette'in StaticFiles'ı her istek için iş parçacığı açar; Windows'ta bu, döngüyü dondurabiliyor (bkz. isci.py).
Burada küçük dosyalar doğrudan okunup bellekte tutulur, büyükler hazır işçilere verilir.
"""
from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path

from starlette._utils import get_route_path
from starlette.responses import PlainTextResponse, Response

SMALL = 1 << 20


class Files:
    def __init__(self, directory: Path, html: bool = False):
        self.root, self.html = directory.resolve(), html
        self.cache: dict[Path, tuple[str, bytes]] = {}

    def find(self, path: str) -> Path | None:
        """Yalnızca klasörün içindeki gerçek dosya; bağlantıyla dışarı çıkılamaz."""
        if "\0" in path or "\\" in path or ":" in path:
            return None
        try:
            p = (self.root / path.lstrip("/")).resolve()
            if p.is_dir() and self.html:
                p = p / "index.html"
            return p if p.is_relative_to(self.root) and p.is_file() else None
        except (OSError, ValueError):
            return None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            return await PlainTextResponse("izin yok", 405)(scope, receive, send)
        p = self.find(get_route_path(scope))
        if p is None:
            return await PlainTextResponse("bulunamadı", 404)(scope, receive, send)
        st = p.stat()
        tag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
        head = {"etag": tag, "content-type": self.kind(p)}
        if any(k == b"if-none-match" and tag in v.decode("latin-1") for k, v in scope["headers"]):
            return await Response(status_code=304, headers=head)(scope, receive, send)
        if scope["method"] == "HEAD":
            return await Response(headers=head | {"content-length": str(st.st_size)})(scope, receive, send)
        hit = self.cache.get(p)
        if hit and hit[0] == tag:
            body = hit[1]
        elif st.st_size <= SMALL:
            body = p.read_bytes()
            self.cache[p] = (tag, body)
        else:
            body = await asyncio.to_thread(p.read_bytes)
        await Response(body, headers=head)(scope, receive, send)

    @staticmethod
    def kind(p: Path) -> str:
        t = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return f"{t}; charset=utf-8" if t.startswith("text/") else t
