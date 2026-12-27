"""Modüller arası TEK sözleşme. Burada olmayan bir olay yayınlanamaz.

lossy=True: kaybolması zararsız, yavaş dinleyicide en eskisi atılır (görsel/akış).
lossy=False: kaybolamaz; kuyruğu dolan dinleyici koparılır ve yeniden eşitlenir.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    required: tuple[str, ...]
    doc: str
    lossy: bool = False


EVENTS: dict[str, Spec] = {
    # sohbet
    "chat.user": Spec(("session", "text"), "Kullanıcı mesajı diske yazıldı"),
    "chat.start": Spec(("session",), "Cevap üretimi başladı (corr = cevap kimliği)"),
    "chat.token": Spec(("text",), "Akan cevap parçası"),
    "chat.done": Spec(("session", "text", "status"), "Cevap bitti. status: ok | cancelled | error"),
    "tool.used": Spec(("name", "result"), "Model bir araç kullandı"),
    # yönlendirme
    "route.decided": Spec(("provider", "model", "trace"), "Hangi beyin, neden (trace: denenen/atlanan rotalar)"),
    "route.failed": Spec(("trace", "message"), "Hiçbir rota cevap veremedi"),
    # gizlilik ve izin
    "privacy.changed": Spec(("lock", "grants"), "Kilit ya da bulut izinleri değişti"),
    "privacy.blocked": Spec(("dest", "classes", "reason"), "Dışarı çıkmak isteyen veri durduruldu"),
    "approval.request": Spec(("title", "detail", "options", "timeout"), "Kullanıcı kararı bekleniyor (id = onay kimliği)"),
    "approval.unclear": Spec(("id", "text"), "Görüşmede verilen cevap anlaşılmadı, yeniden sorulacak"),
    "approval.closed": Spec(("id", "choice"), "Onay cevaplandı ya da süresi doldu"),
    # hafıza
    "study.changed": Spec((), "Ders çalışma: sayaç, ilerleme ya da tekrar listesi değişti"),
    "learn.changed": Spec(("q", "state"), "Öğrenme: araştırma başladı ya da bitti (state = ariyor | bitti)"),
    "memory.changed": Spec(("what",), "Profil, not veya arşiv değişti: what = profile | notes | archive"),
    "people.changed": Spec((), "Kişi kartları değişti"),
    # görünüm
    "state.changed": Spec(("state",), "idle | listening | thinking | speaking | scanning | alert"),
    "ui.command": Spec(("name",), "Arayüzden bir şey iste: camera.open, camera.close, panel.open, stage.open, camera.mode, corner.set"),
    "ui.ready": Spec((), "Bir arayüz bağlandı"),
    "visual.status": Spec(("part", "ok"), "Görsel katman raporu: orb/camera ayakta mı", lossy=True),
    # ses
    "voice.partial": Spec(("utt", "text"), "Erken (spekülatif) döküm", lossy=True),
    "voice.final": Spec(("utt", "text", "ms"), "Kesinleşen döküm; ms = konuşma bitişinden dökümün hazır oluşuna"),
    "voice.error": Spec(("message",), "Ses tanıma çalışamadı"),
    # katmanlar
    "live.changed": Spec((), "Hava, kur ya da manşet güncellendi"),
    "world.changed": Spec(("what",), "Haritadaki işaret ya da akış değişti"),
    "agent.changed": Spec((), "Ajan listesi ya da durumu değişti"),
    "agent.report": Spec(("title", "text"), "Bir ajan haber verdi"),
    "bridge.status": Spec(("bridge", "state"), "Köprü durumu: off | connecting | on | error"),
    "bridge.message": Spec(("bridge", "who", "where"), "Köprüden mesaj geldi (metin olayda taşınmaz)", lossy=True),
    "debate.turn": Spec(("id", "n", "side", "text"), "Tartışmada bir tur hazır"),
    "debate.done": Spec(("id", "text"), "Tartışma bitti: özet ya da neden durduğu"),
    "update.changed": Spec(("now", "new", "state"), "Yeni sürüm bulundu ya da güncelleme ilerledi"),
    "wake.changed": Spec(("on", "awake", "game"), "Uyandırma ya da oyun modu durumu değişti"),
    "remind.changed": Spec((), "Hatırlatıcı listesi ya da arama ayarı değişti"),
    "remind.due": Spec(("id", "text", "kind"), "Hatırlatma zamanı geldi ya da GAMM arıyor"),
    "remind.closed": Spec(("id",), "Arama kapandı"),
    "call.state": Spec(("id", "on"), "Sesli görüşme başladı ya da bitti"),
    "shop.changed": Spec(("status",), "Alışveriş araması ilerledi ya da liste değişti"),
    "pool.changed": Spec(("busy", "done", "total"), "Kişi havuzu ilerledi"),
    "webcall.ring": Spec(("id",), "Telefon hattını hazırla"),
    "webcall.msg": Spec(("payload",), "Telefondaki sayfa arıyor (mühürlü teklif)"),
    "guest.offer": Spec(("g", "c", "src", "payload"), "Arkadaşın telefonu ders için bağlanıyor (mührü açılmış teklif)"),
    "guest.out": Spec(("g", "m"), "Arkadaşın telefonuna gidecek ders haberi; bu ekranda gösterilmez"),
    "guest.end": Spec(("g",), "Arkadaş erişimi kapandı"),
    "stream.changed": Spec(("on",), "Yayın modu açıldı ya da kapandı"),
    "voicefile.progress": Spec(("i", "n"), "Ses dosyası hazırlanıyor: kaçıncı parça"),
    "webcall.end": Spec(("id",), "Telefon hattını kapat"),
    "setup.progress": Spec(("part", "text", "state"), "Yerel model kurulumu ilerledi: run | done | error"),
    "self.changed": Spec(("id", "status"), "Yama atölyesinde durum değişti"),
    # sistem
    "settings.changed": Spec(("what",), "persona | orb | keys | permissions"),
    "health.changed": Spec(("items",), "Sağlık özeti"),
    "log.warn": Spec(("where", "message"), "Yutulmamış ama ölümcül olmayan hata"),
}
