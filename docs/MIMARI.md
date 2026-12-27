# GAMM v2 mimarisi

## 1. Klasör ağacı

```
gamm-v2/
  pyproject.toml · .env.example · baslat.sh (geliştirici)
  masaustu/            Windows uygulaması: main.js (Electron kabuğu) · paketle.py · kur.nsi
  gamm/
    __main__.py        başlatıcı (--uygulama: masaüstü kabuğu altında)
    eklenti.py         isteğe bağlı katmanları çekirdeğe takar; biri bozulursa yalnızca o kapanır
    kur.py             yerel model kurucusu (yalnızca elle; sabit sürüm + SHA-256)
    core/              hiçbir görsel katmana bağımlı olmayan çekirdek
      app.py · server.py          bileşenleri bağlar · 127.0.0.1 HTTP + WebSocket
      bus.py · events.py          olay veri yolu · olay sözleşmesi (tek kaynak)
      privacy.py · egress.py      gizlilik kapısı · ağa çıkan TEK modül
      permissions.py · approvals.py · consent.py    izin matrisi · onaylar · bulut dışı hedef onayı
      tools.py                    yeteneklerin tek kaydı (kalıp, model, arayüz aynı izinden geçer)
      kabuk.py · pencere.py       masaüstü kabuğuyla özel hat · hesap penceresi
      telemetri.py                gecikme, jeton, maliyet (metin yok)
      persona.py · prefs.py · config.py · store.py · text.py
    brain/
      brain.py · providers.py · quota.py    yönlendirme Groq > Gemini > Ollama · bağdaştırıcılar · sınır
      assistant.py · basics.py    sohbet ve araç döngüsü · temel araçlar
      profil.py · beceri.py       çalışma profilleri · SKILL.md kataloğu
      debate.py · games.py · simulate.py · selfedit.py
    memory/            profile.py · archive.py · learn.py · keeper.py · people.py · karakter.py · bag.py (yakınlık, uyum, işaretler) · ani.py (Anı Odası) · isaret.py (açık kalıplar) · iliski.py (ilişki takibi, yalnızca sayım) · iz.py (öğrenme döngüsü)
    voice/             session.py · stt.py · tts.py · uyan.py (uyandırma sözü) · baglam.py (hitap ve kelime onarımı)
    eye/               world.py · curiosity.py · room.py · canli.py · brifing.py · ajan.py
    bridges/           discord.py · hesap.py + hesap_komut.py + sayfa.js (WhatsApp, Instagram hesabı) · exports.py (sohbet dosyası) · pc.py · mcp.py · hatirlat.py · havuz.py · mesajlas.py · muzik.py · tarayici.py · ekran.py · el.py · uyku.py · disari.py · goz.py · karsila.py · alisveris.py + magazalar.py + magaza.js · telefon.py · oyun.py · arkaplan.py · doktor.py · kurulum.py · common.py
    beceriler/         paketteki hazır beceriler (*.md)
    ui/                index.html · app.css · data/world.json · vendor/three
      js/              çekirdek arayüz · stages/ (ekranlar) · games/ (motorlar)
  tests/               çekirdek (pytest) · js/ (node) · e2e/ (gerçek tarayıcı)
  data/                kullanıcı verisi; git'e girmez
```

**Bağımlılık yönü:** `ui, eye, bridges -> core <- brain, memory, voice`; bağlantıyı `eklenti.py` kurar. `core`, `brain`, `memory` ve `voice` içinden
`eye` ya da `bridges` import edilemez. `tests/test_architecture.py` bunu, `httpx`'in yalnızca `egress.py`'de
kullanıldığını ve hiçbir kaynak dosyanın 20 KB'ı aşmadığını denetler.

## 2. Olay sözleşmesi

Zarf: `{v, id, type, ts, src, corr, data}`. `corr` aynı cevaba ait olayları bağlar.
`publish()` beklemez. Her dinleyicinin kendi kuyruğu vardır; çöken ya da takılan dinleyici diğerlerini etkilemez.
*Kayıplı* olaylar yavaş dinleyicide atılabilir. Diğerleri atılmaz: kuyruğu taşan arayüz koparılır ve `hello` ile yeniden eşitlenir.

| Olay | Zorunlu alanlar | Anlamı |
|---|---|---|
| `chat.user` | session, text | Mesaj diske yazıldı |
| `chat.start` | session | Cevap başladı |
| `chat.token` | text | Akan parça |
| `chat.done` | session, text, status | ok, cancelled ya da error |
| `tool.used` | name, result | Model bir araç kullandı |
| `route.decided` | provider, model, trace | Hangi model, hangi rotalar neden atlandı |
| `route.failed` | trace, message | Cevap verebilecek model yok |
| `privacy.changed` | lock, grants | Kilit ya da izin değişti |
| `privacy.blocked` | dest, classes, reason | Çıkış durduruldu |
| `approval.request` | title, detail, options, timeout | Karar bekleniyor |
| `approval.unclear` | id, text | Görüşmede verilen cevap anlaşılmadı, yeniden sorulur |
| `approval.closed` | id, choice | Karar verildi ya da süre doldu (= hayır) |
| `study.changed` | – | Ders sayacı, ilerleme ya da tekrar listesi değişti |
| `learn.changed` | q, state | Bir konu araştırılıyor ya da bitti |
| `memory.changed` | what | profile, notes ya da archive |
| `people.changed` | | Kişi kartları değişti |
| `live.changed` | | Hava, kur ya da manşet güncellendi |
| `world.changed` | what | İşaret ya da canlı akış değişti |
| `agent.changed` | | Ajan listesi ya da durumu değişti |
| `agent.report` | title, text | Bir ajan haber verdi |
| `bridge.status` | bridge, state | off, connecting, on, error |
| `bridge.message` (kayıplı) | bridge, who, where | Senden söz edildi (metin olayda taşınmaz) |
| `debate.turn` | id, n, side, text | Tartışmada sıradaki söz hazır |
| `debate.done` | id, text | Tartışma bitti ya da neden durdu |
| `shop.changed` | status | Alışveriş araması ilerledi ya da liste değişti |
| `update.changed` | now, new, state | Yeni sürüm bulundu ya da güncelleme ilerledi |
| `wake.changed` | on, awake, game | Uyandırma ya da oyun modu durumu |
| `remind.changed` | | Hatırlatıcı listesi değişti |
| `remind.due` | id, text, kind | Hatırlatma zamanı ya da gelen arama |
| `remind.closed` | id | Arama kapandı |
| `call.state` | id, on | Sesli görüşme başladı ya da bitti |
| `pool.changed` | busy, done, total | Kişi havuzu ilerledi |
| `webcall.ring` | id | Telefon hattını hazırla |
| `webcall.msg` | payload | Telefondaki sayfa arıyor (mühürlü teklif) |
| `guest.offer` | g, c, src, payload | Arkadaşın telefonu ders için bağlanıyor |
| `guest.out` | g, m | Arkadaşın telefonuna gidecek ders haberi; bu ekranda gösterilmez |
| `guest.end` | g | Arkadaş erişimi kapandı |
| `stream.changed` | on | Yayın modu açıldı ya da kapandı |
| `voicefile.progress` | i, n | Ses dosyası hazırlanıyor: kaçıncı parça |
| `webcall.end` | id | Telefon hattını kapat |
| `setup.progress` | part, text, state | Yerel model kurulumu: run, done, error |
| `self.changed` | id, status | Yama atölyesinde durum değişti |
| `state.changed` | state | idle, listening, thinking, speaking, scanning, alert |
| `ui.command` | name | camera.open, camera.close, panel.open, stage.open, camera.mode, corner.set |
| `ui.ready` | | Arayüz bağlandı |
| `visual.status` (kayıplı) | part, ok | Küre ya da kamera ayakta mı |
| `voice.partial` (kayıplı) | utt, text | Erken döküm (ayrıldı, şu an yayınlanmıyor) |
| `voice.final` | utt, text, ms | Kesin döküm |
| `voice.error` | message | Ses tanıma çalışamadı |
| `settings.changed` | what | persona, orb, keys, permissions |
| `health.changed` | items | Sağlık özeti |
| `log.warn` | where, message | Ölümcül olmayan hata |

**Arayüz -> çekirdek:** `{type, id, data}`, cevap `{type:"reply", corr, ok, data|error}`. Komutlar `App.cmd_*` metotları
(`cmd_chat__send` = `chat.send`) ve eklentilerin `app.command(...)` kayıtlarıdır. Ses kareleri aynı bağlantıdan ikili (16 kHz, Int16, 20 ms) akar.

## 3. Gizlilik kapısı

Bir veri dışarı ancak şu soruların hepsi "evet" ise çıkar:

1. Hedef tanınıyor mu ve adres gerçekten ona mı ait? (`https`, birebir alan adı, yönlendirme takip edilmez)
2. Veri sınıfı belirtilmiş mi? `chat · profile · archive · audio · screen · camera · contact · query · bot · account · place`
3. Kilit kapalı mı? Kilit açıksa hiçbir izin geçmez.
4. **Bu hedefe bu sınıf için** izin var mı?

| İzin | Kapsam | Ömür |
|---|---|---|
| Yalnızca bu mesaj | Gösterilen gövdenin SHA-256 özetine bağlı tek kullanımlık bilet | 60 sn |
| Bu oturum | hedef + sınıf | GAMM kapanana kadar, diske yazılmaz |
| Her zaman | hedef + sınıf | Geri alınana kadar (`consents.json`) |

- Cevapsız kalan onay, bozuk dosya, bilinmeyen sınıf: hepsi **hayır**.
- Profil ve arşiv, onay kartında ayrı kutucuktur ve işaretsiz gelir. İşaretlenmezse gövdeye hiç girmez.
- Cevaplar beslendikleri sınıfla etiketlenir. Ollama'nın profile bakarak yazdığı cevap, profil izni olmayan bulut isteğinin geçmişine girmez.
- Onay verilse bile API anahtarı, kart numarası, IBAN, TC no ve "şifrem: …" kalıpları gövdeden silinir. Bu bir ek önlemdir, kusursuz bir filtre değildir.
- `127.0.0.1` dışındaki Ollama ve Ollama'nın `-cloud` modelleri yerel sayılmaz.
- Mesaj gönderimi ayrıca onaylanır ve onay, gönderilecek gövdenin özetine bağlanır. Genel bir izin bunu atlatmaz.
- Araç sonucu yeni bir veri sınıfı taşıyorsa (ör. arşiv) buluta dönmeden önce o sınıf için yeniden sorulur.
- Başkasının metni ya da ekran içeriği okunduktan sonra modelin istediği eylemler `remote` sayılır; gizlenmiş talimat mesaj gönderemez, komut çalıştıramaz.
- `egress.jsonl` hedefi, sınıfı ve boyutu yazar; içeriği yazmaz.

## 4. Yönlendirme

```
otomatik:        Groq  ->  Gemini  ->  Ollama
kilit / yerel:   Ollama
elle Groq:       Groq  ->  Ollama
elle Gemini:     Gemini -> Ollama
```

| Durum | Davranış |
|---|---|
| Anahtar yok, kota bekliyor, devre kesik | Sormadan sonraki rota |
| Bulut izni yok | Bir kez sor. "Hayır" ise bu mesajda ikinci bulut sorulmaz, Ollama'ya geçilir |
| İlk parça gecikti (Groq 8 sn, Gemini 12 sn) ya da 429/5xx | Sonraki rota |
| 429 | `Retry-After` kadar o rota beklemede |
| Üst üste 3 hata | 60 sn devre kesik |
| Parça geldikten sonra hata | Model değiştirilmez; cevap "yarıda kaldı" diye işaretlenir |

Arka plan işleri (özetleme) yalnızca Ollama kullanır ve asla onay istemez.

## 5. Hafıza ve çürüme

`güç(t) = strength × 2^(−gün / yarı_ömür)`

| Tür | Yarı ömür (gün) | | Güç | Durum |
|---|---|---|---|---|
| Sevmediği | 365 | | ≥ 0,35 | Aktif: modele verilir |
| Tercih | 180 | | 0,12–0,35 | Solgun: verilmez, tekrar geçerse canlanır |
| Tarz, bilgi | 120 | | < 0,12 | Süzülür: profilden çıkar, arşive yazılır |
| Proje | 45 | | sabit | Hiç çürümez |

- Açıkça söylenen bilgi 1,0 ile başlar. Sohbetten çıkarılan 0,6 ile başlar ve yarı ömrü yarıdır.
- Tekrar edilince `güç + (1−güç)/2` olur, yarı ömür 1,4 kat uzar (en çok 4 kat).
- "Kahve severim" sonrası "kahve sevmem" eskisinin yerine geçer.
- Arşivde not ve karar öncelik kaybetmez. Sohbetin arama önceliği 30 günde yarılanır, 3 gün sonra özetlenir; ham metin silinmez.
- Kullanıcının "unut" dediği şey arşive taşınmaz, gerçekten silinir.

## 6. İzin matrisi

`user`: kendi komutun · `assistant`: modelin fikri · `remote`: başkasının metninden etkilenmiş olabilecek istek

| Eylem | user | assistant | remote | Taban |
|---|---|---|---|---|
| Not/karar yaz | izinli | izinli | sor | |
| Profil yaz | izinli | izinli | yasak | |
| Hafızadan sil | sor | sor | yasak | sor |
| Kamerayı aç | izinli | sor | yasak | |
| Ekranı oku | izinli | sor | yasak | |
| Sistem metrikleri, ses | izinli | izinli | sor | |
| Uygulama/pencere | izinli | sor | yasak | |
| Haritaya işaret koy | izinli | izinli | sor | |
| Komut çalıştır | sor | sor | yasak | sor |
| Mesaj oku | izinli | sor | yasak | |
| Mesaj taslağı | izinli | izinli | sor | |
| **Dışarı mesaj gönder** | sor | sor | yasak | sor |
| Kendi koduna yama öner/uygula | sor | sor | yasak | sor |

"Taban" kullanıcı ayarıyla bile gevşetilemez. Kullanıcı ayarı, model ve uzaktan isteği hiçbir zaman gevşetmez.

## 7. Eski kırıklar ve çözümleri

| Kırık | Eski koddaki neden | v2 |
|---|---|---|
| Beyaz ekran | Kamera MJPEG `<img>`'i iki kap arasında taşınıyor, 700 ms'lik zamanlayıcı ve birkaç bayrakla eşitleniyordu; resim kaynağı boşken de görünür kalabiliyordu | Tek `<video>`, sabit katman, koyu zemin. İlk gerçek kare çizilmeden görünür olmaz |
| Küre çakışması | Tam ekran tuvalde her karede yeniden konumlandırma | Küre kendi küçük tuvalinde; köşeye yalnızca CSS `transform` ile gider, "açılıyor" anında başlar |
| Arşiv kaybı | Her açılışta yeni ve boş oturum başlatılıyordu; kayıt diskte dursa da ekranda kayboluyordu | Kaldığın oturum açılır; her mesaj cevaptan önce diske yazılır |
| STT gecikmesi | 1,1 sn sessizlik + sonra tüm sesin yüklenmesi | 480 ms; ses konuşurken akar, yerel modelde 200 ms'de erken döküm |
| Lafa girme | Vosk'un kesin sonucu bekleniyor, yoksa kulaklık gerekiyordu | Yaklaşık 80 ms'de susar, sonra doğrular; yankıysa kaldığı yerden sürer |
| Menü kalabalığı | Çok sayıda ayrı panel ve sayfa | Tek ekran, + menüsünden açılan tek sahne, tek çekmece |

## 8. Katmanların kuralları

| Katman | Kural |
|---|---|
| Dünya | Yer adları pakettedir. Canlı akış (USGS, EONET) yalnızca sen “Yükle” deyince ve onayla çekilir. Kişi haritaya yalnızca senin yazdığın yerle konur |
| El takibi | Algılama ayrı iş parçacığında, en çok 25 fps; çizim ekran hızında ve ara değerli. Elle onay verilemez. Elle fare (`bridges/el.py`) yalnızca sen açınca çalışır, yazı yazamaz, el kaybolunca basılı düğmeyi bırakır; model açamaz |
| Merak penceresi | Tek kare alınır, paylaşım hemen biter. Yazı tarayıcıda okunur. Model kartları “doğrulanmadı” etiketlidir |
| 3B oda | Görüş konisi + engel hesabı. Tek kareden ölçüm yaklaşıktır ve öyle yazılır |
| Kişiler | Ham mesaj diske yazılmaz. Her satır veri, tahmin ya da senin notun diye etiketlidir; 20 mesajdan az veriden alışkanlık çıkarılmaz |
| Uygulama | Kabuk çekirdekle stdin/stdout üzerinden konuşur; uzaktan denetim portu yoktur. Arayüz oturumu yalnızca kendi adresine bağlanabilir. Uygulama kapanınca ya da çökünce çekirdek de kapanır |
| Hesaplar | Gerçek site, ayrı oturumlu GAMM penceresi; girişi kullanıcı yapar. WhatsApp Web Electron adını görünce açılmadığı için pencere kendini Chrome olarak tanıtır. Arka planda yalnızca sohbet listesine bakılır; sohbet ancak istenince açılır. Göndermeden hemen önce açık sohbetin adı ve kutudaki metin onaylananla karşılaştırılır, uymazsa gönderilmez. Kilit pencereyi kapatır |
| Nasıl biri | En az 12 mesaj ister. Yorum, o kişinin en az iki mesajını dayanak göstermezse atılır. Sağlık, inanç, siyaset, köken, cinsellik etiketleri elenir |
| Canlı veri | Tek onay, yalnızca şehir konumu gider. Hata olursa son veri işaretli gösterilir; başka şehrin verisi asla gösterilmez. DOCTYPE/ENTITY içeren XML reddedilir |
| Brifing | Anlatımı veri kurar, model yazmaz. Verisi olmayan sahne açılmaz |
| Ses kimliği | Ses, hız ve motor cevabın ilk cümlesinde kilitlenir. Bozuk ses bir kez daha istenir; yine olmazsa başka sese geçilmez, altyazı sürer |
| Telemetri ve iz | İkisi de metin tutmaz. Öneri en az 3 tekrar ve 0,6 ortalama puan ister; uygulamak kullanıcı onayıdır |
| Beceriler | Yetki vermez, yalnızca yönerge ve araç önerisi taşır. Kaydetmeden önce tam metin gösterilir |
| Güncelleme | GitHub deposundan, izinle denetlenir. Paket özeti doğrulanır, ayrı klasörde boş veriyle sınanır, yeniden başlatmada yerleştirilir. Yeni sürüm açılamazsa eskisi kendiliğinden geri gelir |
| Uyandırma sözü | Uykuda önce insan sesi aranır, döküm yalnızca yerelde yapılır, söz yoksa metin hiçbir yere yazılmadan atılır. Bulut motoru uykuda kullanılmaz |
| Oyun modu | Yalnızca öndeki tam ekran pencere ve bilinen oyun klasörü ya da kullanıcının listesi; 8 saniye sabit kalmalı |
| Telefonla konuşma | bridges/web_ara.py · ui/js/hat.js, web-ara.js · docs/ara (telefonda açılan sayfa). Anahtar karekodla geçer; teklif ve cevap AES-GCM mühürlü, ses WebRTC (doğrudan ya da PeerJS aktarması) |
| Telefon hattı | core/sip.py (SIP) · core/hat.py (RTP, ICE) · core/srtp.py (şifreleme); yalnızca egress.phone() açar |
| Telefon | SIP ile yalnızca kayıtlı tek hedef. Linphone: TLS + SRTP + ICE; SIP hizmeti: UDP ya da TLS. Biri konuşmadan neden söylenmez, telesekreterde kapatılır; günde 12 arama, 15 dakika sınırı; izin kalkınca hat kapanır |
| Arama | Önce bilgisayarda çalar; açılmazsa ntfy bildirimi. İçerik varsayılan olarak gönderilmez, kişi mesajı içeriği hiç gönderilmez |
| MCP | Her başlatma komutu onaylanır; anahtarlar ortamdan silinir; dönen metin yabancı veridir. Kilit açılınca durdurulur |
| Ajanlar | Arka planda onay sormaz: izni yoksa çalışmaz ve nedenini yazar. Yalnızca yeni bulguyu bildirir |
| Simülasyon | Model yalnızca taslak kurar. Formüller aritmetikle sınırlıdır; aynı tohum aynı sonucu verir. Sayı senin cümlende geçmiyorsa “varsayım”dır |
| Tartışma | Tur en çok 45 kelime. Bir tur önden hazırlanır; araya girersen hazırlanan atılır |
| Oyunlar | Yasal hamleyi ve kazananı motor belirler, model değil |
| Yama atölyesi | Ayrı kopya, değişikliği gösterme, onayla test, ikinci onayla uygulama, geri alma. Gizlilik ve izin dosyaları ile var olan testler korunur |

## 9. Fazlar

| Faz | İçerik | Nasıl denendi |
|---|---|---|
| 1 | Çekirdek, hafıza, tek ekran, kamera/küre | pytest + gerçek tarayıcı |
| 2 | Yerel ses tanıma ve konuşma, lafa girme | Gerçek modeller, sentetik Türkçe ses |
| 3 | Dünya, el takibi, merak penceresi | Gerçek tarayıcı, gerçek OCR ve el modeli, örnek görüntüler |
| 4 | 3B oda, kişiler, simülasyon | Elle çözülmüş örnekler |
| 5 | Discord, WhatsApp, Instagram, bilgisayar | Sahte sunucu; hesaplar için gerçek tarayıcıda sitelerin yapı taklidi |
| 6 | Tartışma, oyunlar, yama atölyesi | Satranç perft sayıları, kaba kuvvetle nim, gerçek proje kopyası |
