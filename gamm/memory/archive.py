"""Kalıcı arşiv (SQLite, WAL, synchronous=FULL).

Her mesaj üretildiği anda diske yazılır; "oturum kapanınca kaydet" adımı YOKTUR,
bu yüzden çökme veya pencere kapatma arşivi kaybettiremez.
Not ve kararlar çürümez. Sohbetler özetlenir ve aramada öncelik kaybeder, ama silinmez.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from ..core.text import fold, fts_query

DAY = 86400.0
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, started REAL NOT NULL, last REAL NOT NULL,
  title TEXT NOT NULL DEFAULT '', summary TEXT, summarized REAL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, session INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK(role IN ('user','assistant')), text TEXT NOT NULL, ts REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'ok', classes TEXT NOT NULL DEFAULT 'chat', provider TEXT);
CREATE INDEX IF NOT EXISTS msg_session ON messages(session, id);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('note','decision','faded')),
  text TEXT NOT NULL, ts REAL NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS idx USING fts5(body, src UNINDEXED, ref UNINDEXED, tokenize='unicode61');
"""


class Archive:
    CHAT_HALF_LIFE = 30.0          # gün: sohbetin arama önceliği 30 günde yarıya iner

    def __init__(self, data: Path, clock=time.time):
        data.mkdir(parents=True, exist_ok=True)
        self.clock, self._lock = clock, threading.RLock()
        self.db = sqlite3.connect(data / "archive.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        for p in ("journal_mode=WAL", "synchronous=FULL", "foreign_keys=ON", "secure_delete=ON"):
            self.db.execute(f"PRAGMA {p}")
        self.db.executescript(SCHEMA)

    def _q(self, sql: str, *a) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, a)]

    # ---- sohbet ----
    def resume_or_new(self, gap_hours: float = 6) -> int | None:
        """Uygulama yeniden açılınca kalınan yerden devam. Uzun ara varsa None (ilk mesajda yeni oturum)."""
        r = self._q("SELECT id,last FROM sessions ORDER BY last DESC LIMIT 1")
        return r[0]["id"] if r and self.clock() - r[0]["last"] < gap_hours * 3600 else None

    def new_session(self) -> int:
        with self._lock, self.db:
            t = self.clock()
            return self.db.execute("INSERT INTO sessions(started,last) VALUES(?,?)", (t, t)).lastrowid

    def add_message(self, session: int, role: str, text: str, *, status: str = "ok",
                    classes: set[str] = frozenset({"chat"}), provider: str | None = None) -> int:
        with self._lock, self.db:
            t = self.clock()
            mid = self.db.execute("INSERT INTO messages(session,role,text,ts,status,classes,provider) VALUES(?,?,?,?,?,?,?)",
                                  (session, role, text, t, status, ",".join(sorted(classes)), provider)).lastrowid
            title = " ".join(text.split())[:60] if role == "user" else ""
            self.db.execute("UPDATE sessions SET last=?, summary=NULL, summarized=NULL, "
                            "title=CASE WHEN title='' THEN ? ELSE title END WHERE id=?", (t, title, session))
            self.db.execute("INSERT INTO idx(body,src,ref) VALUES(?,'message',?)", (fold(text), mid))
            return mid

    def messages(self, session: int, limit: int = 500) -> list[dict]:
        return self._q("SELECT * FROM messages WHERE session=? ORDER BY id DESC LIMIT ?", session, limit)[::-1]

    def delete_messages(self, ids) -> None:
        with self._lock, self.db:
            for i in ids:
                self.db.execute("UPDATE sessions SET summary=NULL, summarized=NULL, title=CASE WHEN title=(SELECT substr(text,1,length(title)) FROM messages WHERE id=?) THEN '' ELSE title END "
                                "WHERE id=(SELECT session FROM messages WHERE id=?)", (i, i))
                self.db.execute("DELETE FROM idx WHERE src='message' AND ref=?", (i,))
                self.db.execute("DELETE FROM messages WHERE id=?", (i,))

    def sessions(self, limit: int = 100) -> list[dict]:
        return self._q("SELECT s.*, (SELECT count(*) FROM messages m WHERE m.session=s.id) AS count "
                       "FROM sessions s WHERE count>0 ORDER BY last DESC LIMIT ?", limit)

    def delete_session(self, sid: int) -> None:
        with self._lock, self.db:
            self.db.execute("DELETE FROM idx WHERE src='message' AND ref IN (SELECT id FROM messages WHERE session=?)", (sid,))
            self.db.execute("DELETE FROM sessions WHERE id=?", (sid,))

    # ---- not / karar ----
    def add_note(self, text: str, kind: str = "note") -> int:
        with self._lock, self.db:
            nid = self.db.execute("INSERT INTO notes(kind,text,ts) VALUES(?,?,?)", (kind, text.strip(), self.clock())).lastrowid
            self.db.execute("INSERT INTO idx(body,src,ref) VALUES(?,'note',?)", (fold(text), nid))
            return nid

    def notes(self, limit: int = 200) -> list[dict]:
        return self._q("SELECT * FROM notes ORDER BY id DESC LIMIT ?", limit)

    def delete_note(self, nid: int) -> None:
        with self._lock, self.db:
            self.db.execute("DELETE FROM idx WHERE src='note' AND ref=?", (nid,))
            self.db.execute("DELETE FROM notes WHERE id=?", (nid,))

    # ---- arama ----
    def search(self, query: str, limit: int = 20, *, skip_session: int | None = None) -> list[dict]:
        """Metin eşleşmesi × önem × tazelik. Notlar/kararlar zamanla öncelik kaybetmez."""
        fq = fts_query(query)
        if not fq:
            return []
        now, out = self.clock(), []
        for h in self._q("SELECT src,ref,bm25(idx) AS r FROM idx WHERE idx MATCH ? ORDER BY r LIMIT 200", fq):
            if h["src"] == "note":
                row = self._q("SELECT id,kind,text,ts FROM notes WHERE id=?", h["ref"])
                w = {"decision": 3.0, "note": 2.5, "faded": 0.8}[row[0]["kind"]] if row else 0
            else:
                row = self._q("SELECT id,session,role AS kind,text,ts,status FROM messages WHERE id=?", h["ref"])
                if row and row[0]["session"] == skip_session:
                    continue
                w = 2 ** (-(now - row[0]["ts"]) / DAY / self.CHAT_HALF_LIFE) if row else 0
            if row:
                out.append({**row[0], "src": h["src"], "score": -h["r"] * w})
        return sorted(out, key=lambda x: -x["score"])[:limit]

    def context(self, query: str, session: int | None, limit: int = 4) -> str:
        hits = [h for h in self.search(query, 12, skip_session=session) if h["kind"] != "assistant"][:limit]
        lab = {"note": "Not", "decision": "Karar", "user": "Eski sohbet", "faded": "Eski bilgi"}
        return "Arşivden ilgili kayıtlar:\n" + "\n".join(
            f"- [{lab[h['kind']]}, {time.strftime('%d.%m.%Y', time.localtime(h['ts']))}] {h['text'][:300]}" for h in hits) if hits else ""

    # ---- özetleme ----
    def stale_sessions(self, days: float = 3, limit: int = 5) -> list[int]:
        return [r["id"] for r in self._q("SELECT id FROM sessions WHERE summary IS NULL AND last<? ORDER BY last LIMIT ?",
                                         self.clock() - days * DAY, limit)]

    def set_summary(self, sid: int, text: str) -> None:
        with self._lock, self.db:
            self.db.execute("UPDATE sessions SET summary=?, summarized=? WHERE id=?", (text, self.clock(), sid))

    def close(self) -> None:
        with self._lock:
            self.db.close()
