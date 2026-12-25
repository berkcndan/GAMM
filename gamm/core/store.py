"""Küçük JSON dosyaları için bozulmaya dayanıklı okuma/yazma."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def write_json(path: Path, value: Any) -> None:
    """Geçici dosyaya yaz + fsync + yer değiştir. Elektrik kesilse bile dosya yarım kalmaz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8"))   # bozuk dosya sağlam yedeği ezmesin
                os.replace(path, path.with_suffix(path.suffix + ".bak"))
            except (OSError, ValueError):
                pass
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path, default: Any, *, use_backup: bool = True) -> Any:
    """Bozuk/eksik dosyada yedeği dener. İzin dosyaları use_backup=False okur:
    eski bir yedek, geri alınmış bir izni diriltmemeli."""
    for p in (path, path.with_suffix(path.suffix + ".bak"))[: 2 if use_backup else 1]:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return default
