"""WhatsApp ve Instagram'a KENDİ hesabınla bağlanma.

GAMM'ın ayrı oturumlu penceresi gerçek siteyi açar; QR'ı ya da şifreni oraya sen girersin, GAMM şifreyi hiç görmez.
Oturum yalnızca bu bilgisayarda kalır. Yalnızca senin istediğin sohbet açılır ve okunur; gönderim her seferinde birebir
metinle onaylanır.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from ..core import consent
from ..core.privacy import PrivacyBlocked
from ..core.store import read_json, write_json
from ..core.text import fold

log = logging.getLogger("gamm.hesap")
SITES = {"whatsapp": ("WhatsApp", "https://web.whatsapp.com/"), "instagram": ("Instagram", "https://www.instagram.com/direct/inbox/")}
STATE = {"off": "", "aciliyor": "pencere açılıyor", "yukleniyor": "sayfa yükleniyor", "giris": "açılan pencerede giriş yap", "dogrula": "açılan pencerede kimliğini doğrula",
         "baska": "başka sekmede açık; penceredeki “Burada kullan” düğmesine bas", "engel": "site hesabı kısıtlamış görünüyor, pencereye bak"}
JS = (Path(__file__).with_name("sayfa.js")).read_text(encoding="utf-8")


def when(t: str, d: str, us: bool) -> float | None:
    """'14:27', '22.10.2026' ya da '2:27 PM', '10/22/2026' -> zaman damgası."""
    a, b = re.match(r"\s*(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?\s*([AaPpÖöSs])?", t or ""), re.match(r"\s*(\d{1,4})[./-](\d{1,2})[./-](\d{2,4})", d or "")
    if not a or not b:
        return None
    x, y, z = int(b[1]), int(b[2]), int(b[3])
    yy, mm, dd = (x, y, z) if x > 31 else (z, x, y) if us else (z, y, x)
    h = int(a[1])
    if a[3] and a[3] in "AaPp":
        h = h % 12 + (12 if a[3] in "Pp" else 0)
    try:
        return datetime(yy + (2000 if yy < 100 else 0), mm, dd, h, int(a[2])).timestamp()
    except ValueError:
        return None


def tidy(msgs: list[dict]) -> list[dict]:
    """Zamanı çözer; kimin yazdığı belirsiz kalan mesajı, bir kez 'ben' olduğu görülen addan tamamlar."""
    us = any(re.match(r"\s*\d{1,2}/(?:1[3-9]|2\d|3[01])/", m["date"]) or (re.search(r"[AaPp]\.?[Mm]", m["time"]) and "/" in m["date"]) for m in msgs)
    me = {m["who"] for m in msgs if m["mine"] and m["who"]}
    out = [{"kind": "", "react": [], **m, "ts": when(m["time"], m["date"], us), "mine": m["mine"] or m["who"] in me, "text": str(m["text"])[:4000]} for m in msgs]
    for seq in (out, out[::-1]):                                 # çıkartma ve ses kaydında saat yazmaz: yanındaki mesajınki sayılır
        last = None
        for m in seq:
            last = m["ts"] = m["ts"] or last
    return out


def pick(names: list[str], want: str) -> str:
    w = fold(want).strip()
    for test in (lambda n: n == w, lambda n: n.startswith(w), lambda n: w in n):
        hit = [n for n in dict.fromkeys(names) if w and test(fold(n))]
        if len(hit) == 1:
            return hit[0]
        if hit:
            raise ValueError("Birden çok sohbet eşleşti, tam adını yaz: " + ", ".join(hit[:6]))
    raise ValueError(f"“{want}” adlı sohbeti listede bulamadım.")


class Accounts:
    def __init__(self, app):
        self.app, self._path, self.dir = app, app.cfg.data / "hesaplar.json", app.cfg.data / "hesaplar"
        raw = read_json(self._path, {})
        self.on = {k: isinstance(raw, dict) and raw.get(k) is True for k in SITES}
        self.state = dict.fromkeys(SITES, "off")
        self.why = dict.fromkeys(SITES, "")
        self.chats: dict[str, list[dict]] = {k: [] for k in SITES}
        self.win, self.task = {}, {}
        self.lock = {k: asyncio.Lock() for k in SITES}
        self.opening = {k: asyncio.Lock() for k in SITES}
        self.pace = 1.0                                          # testler beklemeleri kısaltır
        self.prepare = None                                      # testler sahte siteyi buradan bağlar

    # ---- durum ----
    def _set(self, k: str, state: str, why: str = "") -> None:
        if (state, why) != (self.state[k], self.why[k]):
            self.state[k], self.why[k] = state, why
            self.app.bus.publish("bridge.status", {"bridge": k, "state": {"hazir": "on", "off": "off", "hata": "error"}.get(state, "connecting"), "why": why or STATE.get(state, "")}, src="hesap")

    def view(self) -> dict:
        return {k: {"label": SITES[k][0], "on": self.on[k], "state": self.state[k], "why": self.why[k] or STATE.get(self.state[k], ""),
                    "saved": (self.dir / k).exists(), "chats": self.chats[k][:40]} for k in SITES}

    def problem(self, k: str) -> str | None:
        return self.why[k] or STATE.get(self.state[k]) if self.on[k] and self.state[k] not in ("off", "hazir") else None

    def code(self, k: str, fn: str, *args) -> str:
        return f"({JS}).{fn}({', '.join(json.dumps(a) for a in (k, *args))})"

    async def js(self, k: str, fn: str, *args):
        return await self.win[k].js(self.code(k, fn, *args))

    async def click(self, k: str, fn: str, *args) -> bool:
        return await self.win[k].click(self.code(k, fn, *args))

    # ---- aç / kapat ----
    async def enable(self, k: str, on: bool) -> None:
        self.on[k] = on
        write_json(self._path, self.on)
        await (self.open(k) if on else self.close(k))

    async def open(self, k: str) -> None:
        async with self.opening[k]:
            if k in self.win:
                await self.win[k].show()
                return
            label, url = SITES[k]
            try:
                await consent.ask(self.app, k, {"account"}, f"{label} hesabına bağlanılsın mı?",
                                  f"Ayrı bir pencerede gerçek {label} açılır; girişi orada sen yaparsın. {label} otomasyonu yasaklar: "
                                  "hesabın kısıtlanabilir ya da kapatılabilir. Riski azaltmak için yalnızca istediğin sohbet açılır, toplu işlem yapılmaz.", once=False)
                self._set(k, "aciliyor")
                get = self.app.cfg.get
                self.win[k] = await self.app.egress.window(k, url, {"account"}, self.dir / k, lambda: self._gone(k), path=get("GAMM_TARAYICI"),
                                                           hidden=get("GAMM_TARAYICI_GIZLI") == "1", prepare=self.prepare)
            except PrivacyBlocked as e:
                self._set(k, "hata", f"izin yok: {e.reason}")
                return
            except ValueError as e:
                self._set(k, "hata", str(e))
                return
            except Exception as e:
                log.warning("%s açılamadı: %r", k, e)
                self._set(k, "hata", "sayfa açılamadı, internetini kontrol et" if "net::" in str(e) or "Timeout" in type(e).__name__ else f"pencere açılamadı ({type(e).__name__})")
                return
            if not {"account"} <= self.app.gate.granted(k):          # açılırken izin geri alındı
                await self.close(k, "izin geri alındı, pencere kapatıldı")
                return
            self.task[k] = self.app.spawn(self._watch(k))

    def _gone(self, k: str) -> None:
        self.win.pop(k, None)
        if t := self.task.pop(k, None):
            t.cancel()
        self.chats[k] = []
        if self.state[k] != "hata":
            self._set(k, "off")

    async def close(self, k: str, why: str = "") -> None:
        w = self.win.get(k)
        self._gone(k)
        self._set(k, "hata" if why else "off", why)          # neden, pencerenin kapanması beklenmeden görünür
        if w:
            try:
                await asyncio.wait_for(w.close(), 10)
            except Exception as e:
                log.info("%s kapanırken: %r", k, e)

    async def close_all(self) -> None:
        for k in SITES:
            await self.close(k)

    async def forget(self, k: str) -> None:
        self.on[k] = False
        write_json(self._path, self.on)
        await self.close(k)
        if self.app.egress.shell:
            await self.app.egress.shell.call("forget", k=k)
        for _ in range(10):                                      # Windows'ta dosyalar bir an kilitli kalabilir
            shutil.rmtree(self.dir / k, ignore_errors=True)
            if not (self.dir / k).exists():
                return
            await asyncio.sleep(.5 * self.pace)
        raise ValueError("Oturum dosyaları silinemedi; GAMM'ı kapatıp data/hesaplar klasörünü sil.")

    async def _watch(self, k: str) -> None:
        """Yalnızca sol listeye bakar (sohbet açmaz, okundu yapmaz). Yeni okunmamış gelince haber verir."""
        seen: dict[str, int] | None = None
        while k in self.win:
            try:
                async with self.lock[k]:
                    s = await self.js(k, "state")
                    chats = await self.js(k, "chats") if s == "hazir" else []
                self.chats[k] = chats
                self._set(k, s)
                if s == "hazir":
                    now = {c["name"]: c["unread"] for c in chats}
                    for n, u in now.items() if seen is not None else ():
                        if u > seen.get(n, 0):
                            self.app.bus.publish("bridge.message", {"bridge": k, "who": n, "where": SITES[k][0]}, src="hesap")
                    seen = {**(seen or {}), **now}
            except Exception as e:                               # sayfa o an yenileniyor olabilir
                log.debug("%s izleme: %r", k, e)
            await asyncio.sleep((12 if self.state[k] == "hazir" else 1.5) * self.pace)

    async def ready(self, k: str) -> None:
        if k not in SITES:
            raise ValueError("whatsapp ya da instagram olmalı")
        if not self.on[k]:
            raise ValueError(f"{SITES[k][0]} bağlı değil. Panel > Köprüler'den bağlan.")
        if k not in self.win:
            await self.open(k)
        for _ in range(80):
            if self.state[k] in ("hazir", "giris", "dogrula", "baska", "engel", "hata", "off"):
                break
            await asyncio.sleep(.5 * self.pace)
        if self.state[k] != "hazir":
            raise ValueError(f"{SITES[k][0]}: {self.why[k] or STATE.get(self.state[k]) or 'hazır değil'}")

    # ---- okuma ----
    async def every(self, k: str, limit: int = 200) -> list[dict]:
        """Bütün sohbet listesi: site yalnızca görünen satırları çizer, bu yüzden insan hızında aşağı kaydırılır."""
        await self.ready(k)
        got: dict[str, dict] = {}
        async with self.lock[k]:
            await self.js(k, "list", "top")
            still = 0
            for _ in range(60):
                await asyncio.sleep(.7 * self.pace)
                n = len(got)
                for c in await self.js(k, "chats"):
                    got.setdefault(c["name"], c)
                moved = await self.js(k, "list", "next")
                still = 0 if len(got) > n else still + 1
                if len(got) >= limit or still >= (3 if moved else 2):      # en altta yeni satırların yüklenmesi beklenir
                    break
            await self.js(k, "list", "top")
        return list(got.values())[:limit]

    async def _scroll_to(self, k: str, want: str) -> str | None:
        """Aranan sohbet görünene kadar listeyi kaydırır (Instagram'da arama yok)."""
        await self.js(k, "list", "top")
        for _ in range(60):
            await asyncio.sleep(.5 * self.pace)
            try:
                return pick([c["name"] for c in await self.js(k, "chats")], want)
            except ValueError as e:
                if "Birden çok" in str(e):
                    raise
            if not await self.js(k, "list", "next"):
                await asyncio.sleep(1.2 * self.pace)
                if not await self.js(k, "list", "next"):
                    return None
        return None

    async def _open_chat(self, k: str, want: str) -> str:
        names = [c["name"] for c in await self.js(k, "chats")]
        try:
            name = pick(names, want)
        except ValueError:
            if "Birden çok" in _err(names, want):
                raise
            if not await self.click(k, "search"):                # arama kutusu yoksa liste kaydırılır
                if not (name := await self._scroll_to(k, want)):
                    raise
            else:                                                # listede yoksa sitenin kendi aramasıyla bul
                await self.win[k].type(want)
                await asyncio.sleep(1.5 * self.pace)
                try:
                    name = pick([c["name"] for c in await self.js(k, "chats")], want)
                except ValueError:
                    await self.win[k].key("Escape")
                    raise
        for turn in range(3):                                    # liste kayarken satır yeniden çizilebilir: tık boşa giderse bir daha
            try:
                hit = await self.click(k, "row", name)
            except Exception as e:
                log.debug("%s satır tıklanamadı: %r", k, e)
                hit = False
            if not hit and turn == 2:
                raise ValueError("Sohbet listede kayboldu, tekrar dene.")
            for _ in range(16 if turn < 2 else 40):
                if await self.js(k, "title") == name:
                    return name
                await asyncio.sleep(.25 * self.pace)
        raise ValueError(f"“{name}” sohbetinin açıldığını doğrulayamadım; hiçbir şey yapmadım.")

    async def read(self, k: str, want: str, screens: int = 6, limit: int = 80, look: dict | None = None) -> tuple[str, list[dict]]:
        """look verilirse ekrana gelen çıkartmaların resimleri içine toplanır: {mesaj kimliği: çıkartma}."""
        await self.ready(k)
        async with self.lock[k]:
            name = await self._open_chat(k, want)
            await self.js(k, "down")
            got: list[dict] = []
            for i in range(screens):
                await asyncio.sleep(.9 * self.pace)
                fresh = await self.js(k, "messages")
                ids = {m["id"] for m in got}
                got = [m for m in fresh if m["id"] not in ids] + got
                if look is not None and (new := [m["id"] for m in fresh if m.get("kind") == "cikartma" and m["id"] not in look][:14]) and len(look) < 150:
                    look.update({s["id"]: s for s in await self.js(k, "stickers", new)})
                if len(got) >= limit or not await self.js(k, "up"):
                    break
            await self.js(k, "down")
        if not got:
            raise ValueError("Sohbet açıldı ama mesajları okuyamadım. Site görünümünü değiştirmiş olabilir.")
        msgs = tidy(got)[-limit:]
        self._count(k, msgs)
        return name, msgs

    def _count(self, k: str, msgs: list[dict]) -> None:
        """Kişi kartı: aynı mesaj ikinci okumada yeniden sayılmaz. Instagram güvenilir zaman vermediği için sayılmaz."""
        ppl = getattr(self.app, "people", None)
        new = [m for m in msgs if not m["mine"] and m["who"] and m["ts"]]
        if not ppl or not new:
            return
        last = {w: ppl.cards.get(f"{k}:{fold(w)}", {}).get("last", 0) for w in {m["who"] for m in new}}
        for m in new:
            if m["ts"] > last[m["who"]]:
                ppl.add(k, fold(m["who"]), m["who"], "" if m["kind"] or m["text"] == "[medya]" else m["text"], m["ts"], save=False)
        ppl.save()

    @staticmethod
    def text(msgs: list[dict]) -> str:
        return "\n".join(f"{'Ben' if m['mine'] else m['who'] or 'Karşı taraf'}: {m['text']}" for m in msgs)

    # ---- gönderme: YALNIZCA onaydan sonra çağrılır ----
    async def deliver(self, k: str, want: str, text: str) -> str:
        await self.ready(k)
        t = self.app.gate.ticket(k, {"chat"}, text.encode())
        async with self.lock[k]:
            name = await self._open_chat(k, want)
            if await self.js(k, "composed"):
                raise ValueError("Mesaj kutusunda yarım kalmış bir yazı var; ona dokunmadım, gönderilmedi.")
            if not await self.click(k, "compose"):
                raise ValueError("Mesaj kutusunu bulamadım; gönderilmedi.")
            w = self.win[k]
            for i, line in enumerate(text.split("\n")):
                if i:
                    await w.key("Shift+Enter")
                await w.type(line)
            await asyncio.sleep(.4 * self.pace)
            same = lambda a, b: re.sub(r"\s+", "", a or "") == re.sub(r"\s+", "", b)
            # Son kontrol: doğru sohbet, birebir onaylanan metin, izin hâlâ geçerli.
            if await self.js(k, "title") != name or not same(await self.js(k, "composed"), text):
                raise ValueError("Yazılan metin onayladığınla aynı görünmüyor; göndermedim. Pencereden kontrol et.")
            self.app.gate.check(k, {"chat"}, SITES[k][1], text.encode(), t)
            await w.key("Enter")
            for _ in range(24):
                await asyncio.sleep(.5 * self.pace)
                if not await self.js(k, "composed") and any(m["mine"] and same(m["text"], text) for m in (await self.js(k, "messages"))[-4:]):
                    return name
        raise ValueError("Gönder'e bastım ama gittiğini doğrulayamadım; tekrar göndermeden önce pencereden bak.")


def _err(names: list[str], want: str) -> str:
    try:
        return pick(names, want)
    except ValueError as e:
        return str(e)
