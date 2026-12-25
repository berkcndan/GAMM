"""Telemetri: her model çağrısının gecikmesi, jetonu, hızı ve (fiyat girildiyse) maliyeti. Tamamen yerel; metin yazılmaz."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from .store import read_json, write_json


class Telemetry:
    KEEP = 90 * 86400

    def __init__(self, data: Path, clock=time.time):
        self.clock, self._lock, self._prices = clock, threading.Lock(), data / "fiyat.json"
        self.db = sqlite3.connect(data / "telemetri.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, ts REAL, provider TEXT, model TEXT, profile TEXT, tin INTEGER, tout INTEGER, "
                        "first_ms INTEGER, total_ms INTEGER, tools INTEGER, ok INTEGER, error TEXT, cost REAL)")
        with self.db:
            self.db.execute("DELETE FROM calls WHERE ts<?", (clock() - self.KEEP,))
        p = read_json(self._prices, {})
        self.prices: dict[str, list[float]] = {k: v for k, v in p.items() if isinstance(v, list) and len(v) == 2} if isinstance(p, dict) else {}

    def price(self, model: str, tin: float, tout: float) -> None:
        """1 milyon jeton başına dolar. Fiyatlar sık değiştiği için pakette sabit fiyat yoktur; kullanıcı girer."""
        if not (0 <= tin < 1000 and 0 <= tout < 1000):
            raise ValueError("geçersiz fiyat")
        self.prices[model] = [tin, tout]
        write_json(self._prices, self.prices)

    def add(self, *, provider: str, model: str, profile: str = "", tin: int = 0, tout: int = 0, first_ms: int | None = None, total_ms: int = 0, tools: int = 0, error: str | None = None) -> None:
        p = [0.0, 0.0] if provider == "ollama" else self.prices.get(model)
        cost = (tin * p[0] + tout * p[1]) / 1e6 if p else None
        with self._lock, self.db:
            self.db.execute("INSERT INTO calls(ts,provider,model,profile,tin,tout,first_ms,total_ms,tools,ok,error,cost) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (self.clock(), provider, model, profile, tin, tout, first_ms, total_ms, tools, error is None, error, cost))

    def report(self, days: float = 7) -> dict:
        with self._lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM calls WHERE ts>? ORDER BY ts", (self.clock() - days * 86400,))]
        out = []
        for m in dict.fromkeys((r["provider"], r["model"]) for r in rows):
            r = [x for x in rows if (x["provider"], x["model"]) == m]
            first = sorted(x["first_ms"] for x in r if x["first_ms"] is not None)
            gen = [(x["tout"], (x["total_ms"] - x["first_ms"]) / 1000) for x in r if x["tout"] and x["first_ms"] is not None and x["total_ms"] > x["first_ms"]]
            out.append({"provider": m[0], "model": m[1], "calls": len(r), "errors": sum(not x["ok"] for x in r), "tin": sum(x["tin"] for x in r), "tout": sum(x["tout"] for x in r),
                        "p50": first[len(first) // 2] if first else None, "p95": first[min(len(first) - 1, int(len(first) * .95))] if first else None,
                        "speed": round(sum(t for t, _ in gen) / max(.001, sum(s for _, s in gen))) if gen else None,
                        "cost": None if any(x["cost"] is None for x in r if x["ok"]) else round(sum(x["cost"] or 0 for x in r), 4)})
        day: dict[str, int] = {}
        for r in rows:
            k = time.strftime("%Y-%m-%d", time.localtime(r["ts"]))
            day[k] = day.get(k, 0) + r["tin"] + r["tout"]
        return {"days": days, "models": sorted(out, key=lambda x: -x["calls"]), "daily": [{"date": k, "tokens": v} for k, v in day.items()], "prices": self.prices}

    def close(self) -> None:
        with self._lock:
            self.db.close()
