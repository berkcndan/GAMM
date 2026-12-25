"""İz döngüsü: her turun izi (hangi araçlar, sonuç, geri bildirim) -> puan -> öneri -> KULLANICI onayı -> beceri/davranış.

İzde mesaj metni yoktur; yalnızca arşivdeki mesajın numarası vardır. Hiçbir öneri kendiliğinden uygulanmaz.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import defaultdict

from ..core.store import read_json, write_json

BASE = {"ok": .7, "cancelled": .3, "error": 0.0}
REASONS = {"uzun": "Çok uzun", "kisa": "Çok kısa", "resmi": "Fazla resmî", "yanlis": "Yanlış bilgi", "arac": "Yanlış iş yaptı"}
FIX = {"uzun": ({"pace": 15}, "Cevapları kısalt"), "kisa": ({"pace": -15}, "Cevapları ayrıntılandır"), "resmi": ({"tone": 15}, "Daha samimi konuş")}


class Traces:
    def __init__(self, data, clock=time.time):
        self.clock, self._state = clock, data / "ogrenme.json"
        self.db = sqlite3.connect(data / "iz.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, ts REAL, mid INTEGER, profile TEXT, provider TEXT, tools TEXT, failed INTEGER, skill TEXT, status TEXT, ms INTEGER, vote INTEGER, reason TEXT)")
        raw = read_json(self._state, {})
        self.closed: dict[str, float] = raw.get("closed", {}) if isinstance(raw, dict) else {}

    def add(self, t: dict) -> None:
        with self.db:
            self.db.execute("INSERT INTO turns(ts,mid,profile,provider,tools,failed,skill,status,ms) VALUES(?,?,?,?,?,?,?,?,?)",
                            (self.clock(), t.get("mid"), t.get("profile"), t.get("provider"), json.dumps(t.get("tools", [])), t.get("failed", 0), t.get("skill"), t["status"], t.get("ms", 0)))

    def vote(self, mid: int, good: bool, reason: str = "") -> bool:
        with self.db:
            return self.db.execute("UPDATE turns SET vote=?, reason=? WHERE mid=?", (int(good), reason if reason in REASONS else None, mid)).rowcount > 0

    def rows(self, days: float = 60) -> list[dict]:
        out = [dict(r) for r in self.db.execute("SELECT * FROM turns WHERE ts>? ORDER BY ts", (self.clock() - days * 86400,))]
        for r in out:
            r["tools"] = json.loads(r["tools"])
            r["score"] = float(r["vote"]) if r["vote"] is not None else max(0.0, BASE.get(r["status"], 0) - .3 * bool(r["failed"]))
        return out

    def close_suggestion(self, sid: str) -> None:
        self.closed[sid] = self.clock()
        write_json(self._state, {"closed": self.closed})

    def suggestions(self, known: set[str]) -> list[dict]:
        rows, out = self.rows(), []
        seq: dict[tuple, list[float]] = defaultdict(list)
        for r in rows:                                            # aynı turda bir dizi en çok bir kez sayılır
            t = r["tools"]
            for s in {tuple(t[i:i + n]) for n in (2, 3, 4) for i in range(len(t) - n + 1)}:
                if len(set(s)) > 1:
                    seq[s].append(r["score"])
        good = {s: v for s, v in seq.items() if len(v) >= 3 and sum(v) / len(v) >= .6}
        for s, v in sorted(good.items(), key=lambda x: (-len(x[0]), -len(x[1]))):
            if any(len(o) > len(s) and len(good[o]) >= len(v) and any(o[i:i + len(s)] == s for i in range(len(o))) for o in good):
                continue                                          # daha uzun dizi zaten kapsıyor
            name = "-".join(x.replace("_", "-") for x in s)[:50]
            if name not in known:
                out.append({"id": f"beceri:{name}", "kind": "beceri", "name": name, "tools": list(s), "n": len(v), "title": f"Yeni beceri: {' → '.join(s)}", "why": f"Bu araçları {len(v)} kez aynı sırayla kullandın, ortalama puan {sum(v) / len(v):.1f}".replace(".", ",")})
        for k, (delta, title) in FIX.items():
            # son uygulamadan/kapatmadan SONRAKİ şikâyetler sayılır
            n = sum(r["reason"] == k and r["vote"] == 0 and r["ts"] > self.closed.get(f"davranis:{k}", 0) for r in rows)
            if n >= 3:
                out.append({"id": f"davranis:{k}", "kind": "davranis", "delta": delta, "n": n, "title": title, "why": f"{n} cevabı “{REASONS[k]}” diye işaretledin"})
        used = defaultdict(list)
        for r in rows:
            if r["skill"]:
                used[r["skill"]].append(r["score"])
        for k, v in used.items():
            if len(v) >= 4 and sum(v) / len(v) < .5 and k in known:
                out.append({"id": f"iyilestir:{k}", "kind": "iyilestir", "name": k, "n": len(v), "title": f"“{k}” becerisini iyileştir", "why": f"{len(v)} kullanımda ortalama puan düşük"})
        return [s for s in out if s["kind"] == "davranis" or s["id"] not in self.closed]

    def close(self) -> None:
        self.db.close()


def register(app) -> None:
    t = app.traces = Traces(app.cfg.data)
    app.assistant.on_turn = t.add
    app.stops.append(_async(t.close))

    async def view(d):
        rows = t.rows(30)
        return {"turns": len(rows), "voted": sum(r["vote"] is not None for r in rows), "score": round(sum(r["score"] for r in rows) / len(rows), 2) if rows else None, "reasons": REASONS, "suggestions": t.suggestions({s["name"] for s in app.skills.all()})}

    async def vote(d):
        return t.vote(int(d["mid"]), bool(d["good"]), str(d.get("reason", "")))

    async def apply(d):
        s = next((x for x in t.suggestions({k["name"] for k in app.skills.all()}) if x["id"] == d["id"]), None)
        if not s:
            raise ValueError("öneri artık geçerli değil")
        if s["kind"] == "beceri":
            body = "Bu işi şu araçları sırayla kullanarak yap, her adımın sonucunu bir sonrakine taşı:\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(s["tools"], 1)) + "\nBir adım başarısız olursa dur ve nedenini söyle."
            await app.skills.save_with_consent(f"---\nname: {s['name']}\ndescription: Alışkanlıktan öğrenildi: {' → '.join(s['tools'])}\ntetik: {d.get('tetik') or ''}\naraclar: {', '.join(s['tools'])}\nkaynak: izden öğrenildi\n---\n{body}\n")
        elif s["kind"] == "davranis":
            app.persona.update({k: app.persona.value[k] + v for k, v in s["delta"].items()})
        else:
            await app.skills.improve(s["name"])
        t.close_suggestion(s["id"])
        return True

    async def dismiss(d):
        t.close_suggestion(re.sub(r"[^\w:.-]", "", str(d["id"]))[:80])
    for n, f in (("view", view), ("vote", vote), ("apply", apply), ("dismiss", dismiss)):
        app.command(f"trace.{n}", f)


def _async(fn):
    async def run():
        fn()
    return run
