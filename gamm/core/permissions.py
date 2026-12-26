"""Tek izin matrisi: EYLEM x KİM İSTEDİ -> allow | ask | deny.

Kullanıcı seviyeyi arayüzden değiştirebilir ama 'floor'un altına indiremez
(ör. dışarı mesaj göndermek hiçbir ayarla onaysız olamaz).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .approvals import Approvals
from .bus import Bus
from .store import read_json, write_json

LEVELS = ("allow", "ask", "deny")
ORIGINS = ("user", "assistant", "remote")     # user: tıklama/kendi komutu · assistant: modelin fikri · remote: köprüden gelen


@dataclass(frozen=True)
class Action:
    label: str
    user: str
    assistant: str
    remote: str
    floor: str = "allow"        # kullanıcı bunun altına inemez


ACTIONS: dict[str, Action] = {
    "note.write":     Action("Not ve karar kaydet", "allow", "allow", "ask"),
    "profile.write":  Action("Profil kartı ekle/değiştir", "allow", "allow", "deny"),
    "memory.delete":  Action("Hafızadan sil", "ask", "ask", "deny", floor="ask"),
    "camera.open":    Action("Kamerayı aç", "allow", "ask", "deny"),
    "pc.read":        Action("Sistem metriklerini oku", "allow", "allow", "ask"),
    "pc.volume":      Action("Ses ve medya", "allow", "allow", "ask"),
    "pc.app":         Action("Uygulama/pencere yönet", "allow", "ask", "deny"),
    "pc.mouse":       Action("Elle fare ve kaydırma", "allow", "deny", "deny"),
    "pc.click":       Action("Söylediğin düğmeye tıkla", "allow", "deny", "deny"),
    "pc.click.risk":  Action("Satın alma, silme, gönderme düğmesine bas", "ask", "deny", "deny", floor="ask"),
    "pc.command":     Action("Komut çalıştır", "ask", "ask", "deny", floor="ask"),
    "screen.read":    Action("Ekranı oku", "allow", "ask", "deny"),
    "world.write":    Action("Haritaya işaret koy", "allow", "allow", "ask"),
    "msg.read":       Action("Mesajları oku/özetle", "allow", "ask", "deny"),
    "msg.draft":      Action("Mesaj taslağı yaz", "allow", "allow", "ask"),
    "msg.send":       Action("Dışarı mesaj gönder", "ask", "ask", "deny", floor="ask"),
    "skill.write":    Action("Beceri ekle/değiştir", "ask", "ask", "deny", floor="ask"),
    "agent.write":    Action("Ajan kur", "allow", "ask", "deny"),
    "mcp.call":       Action("MCP aracını çalıştır", "allow", "ask", "deny"),
    "self.patch":     Action("Kendi kodu için yama öner", "ask", "ask", "deny", floor="ask"),
    "self.apply":     Action("Yamayı uygula", "ask", "ask", "deny", floor="ask"),
}

def _max(*levels: str) -> str:
    return max(levels, key=LEVELS.index)


class Permissions:
    def __init__(self, data: Path, bus: Bus, approvals: Approvals):
        self._path, self.bus, self.approvals = data / "permissions.json", bus, approvals
        self.live: set[str] = set()             # gerçekten bağlı eylemler; gerisi arayüzde görünmez
        raw = read_json(self._path, {}, use_backup=False)
        self._user = {a: l for a, l in raw.items() if a in ACTIONS and l in LEVELS} if isinstance(raw, dict) else {}

    def level(self, action: str, origin: str = "user") -> str:
        a = ACTIONS.get(action)
        if a is None or origin not in ORIGINS:
            return "deny"
        base = getattr(a, origin)
        chosen = self._user.get(action)
        if chosen is None:
            return _max(base, a.floor)
        if origin == "user":
            return _max(chosen, a.floor)
        return _max(chosen, base, a.floor)     # kullanıcı ayarı, model/uzaktan isteği asla gevşetmez

    def set(self, action: str, level: str) -> str:
        a = ACTIONS[action]
        if level not in LEVELS:
            raise ValueError("geçersiz seviye")
        self._user[action] = _max(level, a.floor)
        write_json(self._path, self._user)
        self.bus.publish("settings.changed", {"what": "permissions"}, src="permissions")
        return self._user[action]

    async def allow(self, action: str, origin: str, detail: str, *, preview: str = "", kind: str = "action") -> bool:
        lvl = self.level(action, origin)
        if lvl != "ask":
            return lvl == "allow"
        who = {"user": "", "assistant": "GAMM'ın önerisi. ", "remote": "UZAKTAN gelen istek. "}[origin]
        ans = await self.approvals.ask(ACTIONS[action].label, who + detail, [("yes", "Onayla"), ("deny", "Vazgeç")], preview=preview, kind=kind,
                                       spoken=action not in ("pc.command", "self.patch", "self.apply", "skill.write"))
        return ans.choice == "yes"

    def table(self) -> list[dict]:
        return [{"id": k, "label": a.label, "level": self.level(k), "floor": a.floor,
                 "assistant": self.level(k, "assistant"), "remote": self.level(k, "remote")}
                for k, a in ACTIONS.items() if k in self.live]
