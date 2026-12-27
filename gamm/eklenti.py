"""İsteğe bağlı katmanlar çekirdeğe BURADAN takılır; çekirdek onları tanımaz.

Bir modül yüklenemezse yalnızca o özellik kapanır ve sağlık listesinde görünür; asistan çalışmaya devam eder.
Her modül `register(app)` sunar: app.command(ad, fn), app.tools.add(Tool), app.checks, app.starts, app.stops.
"""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger("gamm.eklenti")
MODULES = {
    "eye.world": "Dünya", "eye.canli": "Canlı veri", "eye.brifing": "Brifing", "eye.curiosity": "Merak penceresi", "eye.room": "3B oda", "eye.sekil": "3B atölye", "eye.eldeki": "Elimde ne var", "bridges.el": "Elle kontrol",
    "memory.people": "Kişiler", "memory.iliski": "İlişki takibi", "memory.ogren": "Öğrenme modu", "brain.simulate": "Simülasyon", "brain.debate": "Tartışma",
    "brain.games": "Oyun öğretmeni", "brain.ders": "Ders çalışma", "brain.ders_soz": "Ders komutları", "brain.ogretmen": "Ders öğretmeni", "brain.notlar": "Ders notları", "brain.profil": "Profiller", "brain.beceri": "Beceriler", "memory.iz": "Öğrenme döngüsü", "eye.ajan": "Ajanlar", "bridges.mcp": "MCP", "brain.selfedit": "Kendini geliştirme",
    "brain.beat": "Beat öğretmeni", "voice.sesdosya": "Ses dosyası", "bridges.yayin": "Yayın modu", "bridges.ekran_ders": "Ekran öğretmeni", "bridges.misafir": "Arkadaş erişimi", "bridges.discord": "Discord", "bridges.hesap_komut": "WhatsApp ve Instagram hesabı", "bridges.mesajlas": "Mesaj yazdırma", "bridges.muzik": "Müzik", "bridges.cikartma": "Çıkartmalar", "bridges.havuz": "Kişi havuzu", "eye.kose": "Köşe kartları", "memory.ani": "Anı Odası", "bridges.exports": "Sohbet dosyaları", "bridges.ekran": "Ekran komutları", "bridges.alisveris": "Alışveriş", "bridges.tarayici": "Tarayıcıda site açma", "bridges.pc": "Bilgisayar kontrolü", "bridges.kurulum": "Kurulum", "bridges.doktor": "Sorun giderici", "bridges.guncelle": "Güncelleme", "bridges.uyku": "Uyku kipi", "bridges.hatirlat": "Hatırlatıcı ve arama", "bridges.telefon": "Telefon araması", "bridges.web_ara": "Telefonla konuşma", "bridges.disari": "Dışarıdayken haber", "bridges.goz": "Telefon kamerası", "bridges.karsila": "Karşılama", "bridges.oyun": "Oyun modu", "bridges.arkaplan": "Arka plan",
}


def attach(app, modules: dict[str, str] = MODULES) -> None:
    for name, label in modules.items():
        try:
            importlib.import_module(f"gamm.{name}").register(app)
        except Exception as e:
            log.exception("%s yüklenemedi", name)
            why = f"yüklenemedi: {type(e).__name__}: {e}"
            app.checks.append((name, label, lambda why=why: why))
