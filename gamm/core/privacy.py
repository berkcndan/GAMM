"""Gizlilik kapısı (Hard Lock).

Tek kural: izin yoksa çıkış yok. Kapı FAIL-CLOSED'dur; dosya bozulursa, sınıf bilinmiyorsa,
hedef tanınmıyorsa cevap "hayır"dır. Kapıyı yalnızca core.egress çağırır ve ağa çıkan
tek modül core.egress'tir (tests/test_architecture.py bunu kaynak kodda denetler).
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .bus import Bus
from .store import read_json, write_json

# Veri sınıfları: "neyi" gönderiyoruz
CLASSES = {
    "chat": "Yazdığın mesaj ve bu sohbet",
    "profile": "Profil kartların ve adın",
    "archive": "Eski sohbet, not ve kararlar",
    "audio": "Mikrofon kaydın",
    "screen": "Ekran görüntün",
    "camera": "Kamera karen",
    "gorsel": "Sohbete eklediğin görsel",
    "contact": "Başkalarının mesaj ve bilgileri",
    "sticker": "Sohbetlerdeki çıkartma resimleri",
    "query": "Genel sorgu (kişisel veri yok, IP adresin görünür)",
    "place": "Seçtiğin şehrin yaklaşık konumu",
    "account": "Kendi hesabınla açılan oturum",
    "misafir": "Erişim verdiğin arkadaşının ders soruları",
    "bot": "Discord botunun anahtarı ve bağlantısı",
}
# Hedefler: "kime" gönderiyoruz. hosts boşsa yalnızca bu bilgisayar.
DESTS: dict[str, frozenset[str]] = {
    "ollama": frozenset(),
    "groq": frozenset({"api.groq.com"}),
    "gemini": frozenset({"generativelanguage.googleapis.com"}),
    "discord": frozenset({"discord.com", "gateway.discord.gg"}),
    "whatsapp": frozenset({"web.whatsapp.com"}),
    "instagram": frozenset({"www.instagram.com"}),
    "telefon": frozenset({"sip.linphone.org"}),              # kullanıcı başka SIP sunucusu yazarsa gate.hosts'a eklenir
    "webtel": frozenset({"berkcndan.github.io", "0.peerjs.com"}),      # telefonda açılan konuşma sayfası; ses uçtan uca şifreli
    "arkadas": frozenset({"0.peerjs.com"}),                  # arkadaşın telefonundan ders kısmı; içerik uçtan uca şifreli
    "ntfy": frozenset({"ntfy.sh"}),
    "guncelleme": frozenset({"raw.githubusercontent.com"}),
    "alisveris": frozenset({"checkout.hepsiburada.com", "www.akakce.com", "www.amazon.com.tr", "www.direnc.net", "www.hepsiburada.com", "www.idefix.com", "www.incehesap.com", "www.itopya.com", "www.koctas.com.tr", "www.mediamarkt.com.tr", "www.n11.com", "www.pttavm.com", "www.robolinkmarket.com", "www.robotistan.com", "www.teknosa.com", "www.trendyol.com", "www.vatanbilgisayar.com"}),
    "openmeteo": frozenset({"api.open-meteo.com"}),
    "tcmb": frozenset({"www.tcmb.gov.tr"}),
    "haber": frozenset({"www.aa.com.tr", "www.trthaber.com", "www.ntv.com.tr", "www.hurriyet.com.tr", "www.sozcu.com.tr", "www.cnnturk.com"}),
    "usgs": frozenset({"earthquake.usgs.gov"}),
    "eonet": frozenset({"eonet.gsfc.nasa.gov"}),
}
CLOUD = tuple(d for d, h in DESTS.items() if h)


class PrivacyBlocked(Exception):
    def __init__(self, dest: str, classes: set[str], reason: str):
        super().__init__(reason)
        self.dest, self.classes, self.reason = dest, classes, reason


def is_loopback(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@dataclass
class Ticket:
    """'Yalnızca bu mesaj' onayı: tek kullanımlık ve gövdenin birebir özetine bağlı."""
    dest: str
    classes: frozenset[str]
    digest: str
    expires: float
    used: bool = False


# Onay verilse bile buluta gitmemesi gerekenler
_SECRETS = [
    (re.compile(r"\b(?:sk|gsk|pk|ghp|gho|xox[abp]|AIza|hf)[_\-]?[A-Za-z0-9_\-]{16,}"), "[anahtar gizlendi]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S), "[özel anahtar gizlendi]"),
    (re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.I), "[IBAN gizlendi]"),
    (re.compile(r"((?:şifre|sifre|parola|password|pin)(?:m|n|si|sı|miz|im|ım|niz)?\s*(?:[:=]|\bis\b)\s*)\S+", re.I), r"\1[gizlendi]"),
]
_CARD = re.compile(r"\b\d(?:[ \-]?\d){12,18}\b")


def _luhn(s: str) -> bool:
    d = [int(c) for c in s if c.isdigit()][::-1]
    return sum(d[0::2]) + sum(sum(divmod(2 * x, 10)) for x in d[1::2]) and \
        (sum(d[0::2]) + sum(sum(divmod(2 * x, 10)) for x in d[1::2])) % 10 == 0


def _tckn(s: str) -> bool:
    d = [int(c) for c in s]
    return d[0] != 0 and (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 == d[9] and sum(d[:10]) % 10 == d[10]


def redact(text: str) -> str:
    for pat, rep in _SECRETS:
        text = pat.sub(rep, text)
    text = _CARD.sub(lambda m: "[kart no gizlendi]" if _luhn(m[0]) else m[0], text)
    return re.sub(r"\b\d{11}\b", lambda m: "[TC no gizlendi]" if _tckn(m[0]) else m[0], text)


class PrivacyGate:
    def __init__(self, data: Path, bus: Bus, clock=time.time):
        self._path, self._log = data / "consents.json", data / "egress.jsonl"
        self.bus, self.clock = bus, clock
        raw = read_json(self._path, {}, use_backup=False)
        raw = raw if isinstance(raw, dict) else {}
        self.lock: bool = raw.get("lock", False) is True
        self._always: dict[str, set[str]] = {}
        grants = raw.get("grants")
        for dest, cl in (grants.items() if isinstance(grants, dict) else ()):
            if dest in CLOUD and isinstance(cl, list):
                self._always[dest] = {c for c in cl if c in CLASSES}
        self._session: dict[str, set[str]] = {}
        self.hosts: dict[str, str] = {}         # kullanıcının kendi yazdığı sunucu (yalnızca telefon)
        self.refused: set[str] = set()          # bu oturumda "sorma" denen hedefler

    # ---- durum ----
    def granted(self, dest: str) -> set[str]:
        """Bu hedefe ŞU AN sorulmadan gidebilecek veri sınıfları."""
        if dest not in DESTS:
            return set()
        if not DESTS[dest]:
            return set(CLASSES)
        if self.lock:
            return set()
        return self._always.get(dest, set()) | self._session.get(dest, set())

    def snapshot(self) -> dict:
        return {"lock": self.lock, "refused": sorted(self.refused), "classes": CLASSES,
                "grants": {d: {"always": sorted(self._always.get(d, ())),
                               "session": sorted(self._session.get(d, ()))} for d in CLOUD}}

    def _changed(self, persist: bool = True) -> None:
        if persist:
            write_json(self._path, {"lock": self.lock, "grants": {d: sorted(c) for d, c in self._always.items() if c}})
        self.bus.publish("privacy.changed", self.snapshot(), src="privacy")

    # ---- yalnızca kullanıcı eylemiyle çağrılır ----
    def grant(self, dest: str, classes: set[str], scope: str) -> None:
        if dest not in CLOUD or not classes <= set(CLASSES) or scope not in ("session", "always"):
            raise ValueError("geçersiz izin")
        (self._always if scope == "always" else self._session).setdefault(dest, set()).update(classes)
        self.refused.discard(dest)
        self._changed()

    def revoke(self, dest: str, classes: set[str] | None = None) -> None:
        for m in (self._always, self._session):
            m[dest] = set() if classes is None else m.get(dest, set()) - classes
        self._changed()

    def refuse(self, dest: str) -> None:
        self.refused.add(dest)
        self._changed(persist=False)

    def ask_again(self, dest: str) -> None:
        self.refused.discard(dest)
        self._changed(persist=False)

    def set_lock(self, on: bool) -> None:
        self.lock = on
        self._changed()

    def ticket(self, dest: str, classes: set[str], body: bytes, ttl: float = 60) -> Ticket:
        return Ticket(dest, frozenset(classes), digest(body), self.clock() + ttl)

    # ---- kapının kendisi ----
    def check(self, dest: str, classes: set[str], url: str, body: bytes, ticket: Ticket | None = None) -> None:
        """İzin yoksa PrivacyBlocked fırlatır. Her karar (içerik OLMADAN) deftere yazılır."""
        reason = self._deny_reason(dest, classes, url, body, ticket)
        if dest in CLOUD or reason:
            self._audit(dest, classes, len(body), reason)
        if reason:
            self.bus.publish("privacy.blocked", {"dest": dest, "classes": sorted(classes), "reason": reason}, src="privacy")
            raise PrivacyBlocked(dest, classes, reason)
        if ticket:
            ticket.used = True

    def _deny_reason(self, dest, classes, url, body, ticket) -> str | None:
        if dest not in DESTS:
            return "tanınmayan hedef"
        if not classes or not classes <= set(CLASSES):
            return "veri sınıfı belirtilmemiş"
        hosts = DESTS[dest]
        if dest == "telefon" and self.hosts.get(dest):
            hosts = frozenset({self.hosts[dest]})
        if not hosts:
            return None if is_loopback(url) else "'yerel' model bu bilgisayarda değil"
        p = urlsplit(url)
        if p.scheme not in ("https", "wss") or (p.hostname or "") not in hosts or p.port not in (None, 443):
            return "adres bu hedefe ait değil"
        if self.lock:
            return "gizlilik kilidi açık"
        if classes <= self.granted(dest):
            return None
        if ticket and not ticket.used and ticket.dest == dest and classes <= ticket.classes \
                and self.clock() <= ticket.expires and ticket.digest == digest(body):
            return None
        return "kullanıcı onayı yok"

    def _audit(self, dest: str, classes: set[str], size: int, reason: str | None) -> None:
        self._log.parent.mkdir(parents=True, exist_ok=True)
        with self._log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": round(self.clock(), 3), "dest": dest, "classes": sorted(classes), "bytes": size,
                                "ok": reason is None, "reason": reason}, ensure_ascii=False) + "\n")

    def audit(self, n: int = 50) -> list[dict]:
        try:
            lines = self._log.read_text(encoding="utf-8").splitlines()[-n:]
        except OSError:
            return []
        out = []
        for l in reversed(lines):
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
        return out
