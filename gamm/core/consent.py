"""Bulut dışı hedefler (deprem akışı, Discord) için tek onay akışı."""
from __future__ import annotations

from .privacy import CLASSES, PrivacyBlocked, Ticket


async def ask(app, dest: str, classes: set[str], title: str, detail: str, body: bytes = b"", once: bool = True) -> Ticket | None:
    """İzin varsa None, tek seferlik izinse bilet döndürür; hayır ise PrivacyBlocked fırlatır."""
    if app.gate.lock:
        raise PrivacyBlocked(dest, classes, "gizlilik kilidi açık")
    if classes <= app.gate.granted(dest):
        return None
    ans = await app.approvals.ask(title, f"{detail}\nGidecek: {', '.join(CLASSES[c] for c in sorted(classes))}.",
                                  [*([("once", "Yalnızca bu kez")] if once else []), ("session", "Bu oturum"), ("always", "Her zaman"), ("deny", "Hayır")], kind="privacy")
    if ans.choice == "deny":
        raise PrivacyBlocked(dest, classes, "onay verilmedi")
    if ans.choice == "once":
        return app.gate.ticket(dest, classes, body)
    app.gate.grant(dest, classes, ans.choice)
    return None
