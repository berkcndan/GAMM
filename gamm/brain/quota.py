"""Rota sağlığı: yerel istek sınırı, 429 bekletmesi, devre kesici, gecikme ortalaması."""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path

from ..core.config import Config
from ..core.store import read_json, write_json


BLOCKED = "bu ağdan girişe izin vermiyor (VPN açıksa kapat)"

class Quota:
    def __init__(self, data: Path, cfg: Config, clock=time.time):
        self._path, self.cfg, self.clock = data / "quota.json", cfg, clock
        raw = read_json(self._path, {})
        self._day: dict = raw if isinstance(raw, dict) else {}
        self._recent: dict[str, deque] = {}
        self._until: dict[str, tuple[float, str]] = {}
        self._fails: dict[str, int] = {}
        self.latency: dict[str, float] = {}

    def _today(self) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(self.clock()))

    def used(self, p: str) -> int:
        d = self._day.get(p) or {}
        return d.get("n", 0) if d.get("day") == self._today() else 0

    def limit(self, p: str) -> int:
        """Kullanıcının koyduğu günlük üst sınır (0 = sınırsız); sağlayıcının kotası ayrıca 429 ile öğrenilir."""
        return int(self.cfg.get(f"GAMM_{p.upper()}_DAILY", "0") or 0)

    def blocked(self, p: str) -> str | None:
        until, why = self._until.get(p, (0, ""))
        if self.clock() < until:
            return f"{why}, {int(until - self.clock()) + 1} sn bekliyor"
        lim = self.limit(p)
        return f"günlük sınır doldu ({lim})" if lim and self.used(p) >= lim else None

    def spend(self, p: str) -> None:
        self._day[p] = {"day": self._today(), "n": self.used(p) + 1}
        write_json(self._path, self._day)

    def ok(self, p: str, first_token: float) -> None:
        self._fails[p] = 0
        self._until.pop(p, None)
        self.latency[p] = first_token if p not in self.latency else self.latency[p] * .7 + first_token * .3

    def fail(self, p: str, kind: str, retry_after: float | None = None) -> None:
        n = self._fails[p] = self._fails.get(p, 0) + 1
        if kind == "rate":
            self._until[p] = (self.clock() + min(retry_after or 30, 3600), "kota doldu")
        elif kind == "auth":
            self._until[p] = (self.clock() + 300, "anahtar geçersiz")
        elif kind == "net":
            self._until[p] = (self.clock() + 20, BLOCKED)
        elif n >= 3:
            self._until[p] = (self.clock() + 60, "üst üste hata")

    def soonest(self) -> float | None:
        """Kota yüzünden bekleyen rotalardan ilki kaç saniye sonra açılır? Bekleyen yoksa None."""
        left = [t - self.clock() for t, why in self._until.values() if why == "kota doldu" and t > self.clock()]
        return min(left) if left else None

    def reset(self, p: str) -> None:
        self._until.pop(p, None)
        self._fails[p] = 0
