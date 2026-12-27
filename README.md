# GAMM v2

Bilgisayarında çalışan kişisel asistan. Verin, sen izin vermeden dışarı çıkmaz.

## Kur

1. [GAMM-Kur.exe](https://github.com/berkcndan/GAMM/raw/main/indir/GAMM-Kur.exe) dosyasını indirip çalıştır. Kalan parçaları kendisi indirir, internetin açık olsun. Python ya da başka bir şey gerekmez, yönetici izni istemez.
2. Windows “bilinmeyen yayıncı” uyarısı verebilir, çünkü dosya ücretli bir sertifikayla imzalı değil: **Ek bilgi > Yine de çalıştır**.
3. Masaüstündeki **GAMM** simgesiyle aç. `Ctrl+Alt+G` pencereyi öne getirir ya da küçültür, `F11` tam ekran yapar.
4. Bir model bağla (en az biri):
   - **Groq** ya da **Gemini**: Panel > Gizlilik bölümüne API anahtarını yapıştır.
   - **Ollama** (yerel): [ollama.com](https://ollama.com) üzerinden kur, sonra `ollama pull gemma3:4b` çalıştır.

Ses, ekrandan yazı okuma ve el takibi için **Panel > GAMM > Yerel özellikler** bölümünde **Kur** düğmesine bas.

**Güncelleme:** bir kez kurman yeter. Panel > GAMM > **Denetle** deyip “Her zaman” izni ver; yeni sürüm çıkınca üstte “Güncelleme var” görünür, **Güncelle** düğmesi üstüne kurup yeniden açar. Sohbetlerin ve ayarların durur; yeni sürüm açılamazsa eskisi geri gelir. Yama atölyesiyle kendi yaptığın kod değişiklikleri ise silinir. Kaldırmak için Windows Ayarlar > Uygulamalar.

## Neler söyleyebilirsin?

| | |
|---|---|
| Hafıza | `not al: süt` · `karar: açılış cuma` · `hatırla: kahve sevmem` · `unut: kahve` |
| Harita | `haritada İzmir'i göster` · `İzmir'e işaret koy: tatil` · `İzmir çevresini tara` |
| Bilgisayar | `sesi kıs` · `Spotify'ı aç` · `bilgisayar nasıl` · `komut: ipconfig` (her seferinde onay ister) |
| Discord | `discord genel özetle` · `discord genel yaz: geliyorum` (her seferinde onay ister) |
| Mesajlar | `whatsapp kim yazmış` · `whatsapp Ece özetle` · `whatsapp Ece nasıl biri` · `instagram deniz yaz: harika` (her seferinde onay ister) |
| Canlı bilgi | `aydınlat beni` · `dolar kaç` · `Ankara'da hava nasıl` · `gündemde ne var` |
| Ajanlar | `her sabah 8:30 özet ver` · `dolar 50 geçince haber ver` · `hızlı tren haberlerini izle` |
| Beceriler | `beceriler` · `#karar-analizi …` · `araştırma moduna geç` |
| Ekranlar | `satranç oynayalım` · `tavla oynamayı öğret` · `tartış: …` · `simüle et: …` · `odayı aç` |
| Diğer | `kamerayı aç` · `saat kaç` · `dur` · `gizli mod` · `kendine şunu ekle: …` |

Hepsi yazıyla ve sesle çalışır. Diğer ekranlar **+** menüsündedir. `Esc` cevabı keser ya da ekranı kapatır.

## Köprüler

**Discord:** [Geliştirici sayfasında](https://discord.com/developers/applications) kendi botunu oluştur, **Message Content Intent** ayarını aç, botu sunucuna davet et. Anahtarı Panel > Köprüler'e yapıştır ve dinlenecek kanalları seç.

**WhatsApp ve Instagram:** Panel > Köprüler > **Bağlan**. GAMM ayrı bir penceresinde gerçek siteyi açar. WhatsApp'ta QR kodunu telefonundan okutursun, Instagram'da orada giriş yaparsın; GAMM şifreni görmez. Oturum hatırlanır.

- **Özetle, taslak yaz, gönder:** gönderim her seferinde metni gösterip onay ister.
- **Nasıl biri?** Seçtiğin sohbetteki son 220 mesaja kadar okur; konuşma tarzını, neye önem verdiğini ve ona nasıl yazmanın iyi gideceğini çıkarır. Her yorumda kaç mesaja dayandığı yazar. Sonuç Kişiler sekmesine kaydedilir, mesajlar kaydedilmez.
- **Risk:** iki site de otomasyonu yasaklar; hesabın kısıtlanabilir ya da kapatılabilir. GAMM bu yüzden yalnızca istediğin sohbeti açar, toplu mesaj atmaz.
- Sohbet açılınca karşı tarafta “okundu” görünebilir. “Kim yazmış” sorusu sohbet açmaz.
- Pencereyi kapatınca gizlenir, bağlantı sürer. Kesmek için Köprüler'de **Kapat** de. Sesli mesaj ve fotoğraf içerikleri okunmaz.
- Bağlanmak istemezsen aynı yerden dışa aktarılmış sohbet dosyası da yükleyebilirsin.

## Canlı bilgi kutusu

**+** menüsünün yanında açılır: hava, USD/TRY, EUR/TRY, manşetler ve son notun. **Canlı veriyi aç** deyince Open-Meteo, TCMB ve haber sitelerine bağlanır; giden tek bilgi seçtiğin şehrin yaklaşık konumudur. Anahtar istemez. Veri çekilemezse son bilinen değer “Güncellenemedi” notuyla kalır. **Demo göster** internetsiz örnek veri açar.

## El hareketleri

Elinin çevresinde kaç parmak açık, ne kadar uzakta ve (nesne tanıma kuruluysa) elinde ne olduğu yazar. Çimdik: tut ve sürükle. Başparmak (1 sn): aydınlat beni. Zafer (0,9 sn): mikrofon. Yumruk (1,6 sn): sustur. Yenisini eklemek için `gamm/ui/js/kontroller.js` dosyasına bir satır yaz. Onaylar elle verilemez.

## Başka bilgisayarda sürdürmek

Panel > Arşiv > **Başka cihazda sürdür**: açık sohbeti parolanla şifreli tek dosyaya çevirir. Diğer bilgisayarda aynı yerden aç. GAMM ağa kapı açmadığı için iki cihaz kendiliğinden eşitlenmez.

## Gizlilik

- Buluta gidecek her veri türü için ayrı izin istenir. Cevap vermezsen “hayır” sayılır.
- Panel > Gizlilik > **Dışarıya kapat**: hiçbir şey çıkmaz, yalnızca Ollama kullanılır.
- Neyin ne zaman gittiği aynı paneldeki çıkış defterinde görünür.
- Verin `%APPDATA%\GAMM` klasöründedir. Yedeklemek için kopyala.
- Uygulama penceresi internete hiç çıkamaz; dışarıya yalnızca izin kapısından geçen istekler ve senin açtığın WhatsApp/Instagram pencereleri gider.

## Sorun olursa

| Belirti | Çözüm |
|---|---|
| “Model kurulu değil” | Panel > Gizlilik bölümünde her modelin sorunu yazar |
| Ses tanıma cümleyi yanlış yazıyor | Mikrofona yaklaş, gürültüyü azalt |
| WhatsApp/Instagram “okuyamadım” diyor | Site görünümünü değiştirmiş olabilir; düzeltilecek tek dosya `gamm/bridges/sayfa.js` |
| El takibi durdu | Işığı artır |
| Bir şey çalışmıyor | **+ > Sorun gider**: hepsini denetler, düzeltme yerine götürür |
| GAMM açılmıyor | Çıkan penceredeki **Günlüğü aç** ile `gamm.log` dosyasına bak |

## Geliştirici

```
pip install -e ".[ses,pc,hesap,test]"
python -m gamm --kontrol
pytest -q
node --test "tests/js/*.mjs"
node tests/e2e/arayuz.mjs
node tests/e2e/sahneler.mjs
ELECTRON=<electron> node tests/e2e/uygulama.mjs
python3 masaustu/paketle.py <önbellek klasörü> GAMM-Kur.exe
```

Tarayıcı testleri Playwright, paketleme `makensis` ve `npm` ister. Yapı ve kurallar: [docs/MIMARI.md](docs/MIMARI.md)

## Kullanılan açık kaynaklar

Electron ve Chromium (MIT, BSD), Python (PSF), three.js (MIT) ve Natural Earth haritası (kamu malı) pakettedir. İsteğe bağlı inenler: Whisper (MIT), sherpa-onnx (Apache-2.0), Piper “fahrettin” sesi (ses verisi CC0), espeak-ng verisi (GPL-3.0), MediaPipe (Apache-2.0), Tesseract (Apache-2.0). WhatsApp sayfa seçicileri webcli (MIT) ve YapYap projelerinin bulgularıyla karşılaştırıldı. Telemetri, iz döngüsü, beceri ve ajan kalıpları OpenJarvis'ten (Apache-2.0) esinlenerek yeniden yazıldı. halilozat/jarvis deposunun lisansı olmadığı için kodu kullanılmadı; yalnızca davranış fikirleri alındı.

## Uyandırma, hatırlatıcı ve arama

- **Uyandırma sözü:** Panel > GAMM > Uyandırma sözü. Mikrofon açıkken söz duyulmadan hiçbir şeye cevap verilmez; Türkçe konuşma ve dinleme kurulu olmalı. İki üç kelimelik söz seç, tek kelime çoğu zaman duyulmaz.
- **Hatırlatıcı:** `20 dakika sonra ocağı hatırlat`, `her gün sabah 8'de ilacımı hatırlat`.
- **Arama:** `yarın 9'da beni ara: toplantı`, `Ece yazınca beni ara`. Önce bilgisayarda çalar; açılmazsa ve bağladıysan telefona [ntfy](https://ntfy.sh) bildirimi gider. Bu gerçek bir telefon araması değildir.
- **Oyun modu:** yalnızca önde ve tam ekran duran oyunu sayar.

`gamm/voice/silero_vad.onnx`: [Silero VAD](https://github.com/snakers4/silero-vad), MIT lisansı.

## İlişki takibi

Panel > Köprüler > WhatsApp'ta sohbetin altındaki **Takip et** ya da `Ece'yi takip et`. Günde bir kez sayar: sana eskisinden az mı yazıyor, geç mi cevap veriyor, konuşmayı hep sen mi başlatıyorsun, yalnızca bir şey isterken mi yazıyor. Sorular: `Ece beni kullanıyor mu`, `Ece ile aramız nasıl`, `insanları değerlendir`. Bilgisayarında sayılır, mesaj metni saklanmaz; niyet okumaz. Instagram mesaj tarihi göstermediği için yalnızca WhatsApp.

## Ekranı düzenleme

`havayı sağ üst köşeye koy`, `saati sol alta al`, `köşeye şunu yaz: …`, `köşeleri temizle`. `kamera modu` ekranı yalnızca kameraya çevirir (Esc ya da `kamera modundan çık`). `kendini kapat` uygulamayı kapatır, `arka plana geç` gizler.

## El, ekran ve 3B

- **Elle gezinme:** `el takibini aç`. İşaret parmağı imleç, kısa çimdik tık, açık eli savurmak kaydırma, yumrukla çekmek sayfayı kaydırma. `elle fareyi aç` bunu bütün bilgisayara taşır (Windows). Onaylar elle verilemez.
- **3B oda:** `odamı tara` ya da **+ > 3B oda > Etrafını çevir**. Olduğun yerde yavaşça bir tur dön; eşyaları ve duvarları yaklaşık yerlerine koyar. Kareler modele gider, önce sorulur.
- **Eşyayı 3B yap:** `bunu 3d tara` ya da **+ > Eşyayı 3B yap**. Nesneyi kameranın önünde bir tur çevir; model bu bilgisayarda çıkarılır.
- **3B atölye:** `3b atölyeyi aç`, `3b kırmızı araba yap`. Çimdikle tut, iki elle büyüt ve çevir, havada çiz, STL indir.
- **360° tarama:** `bunu tara`. Boş görüntüyü al, nesneyi koy, halkayla aynı hızda bir tur çevir. İçi görünmeyen çukurlar dolu çıkar; ölçü gerçek boyut değildir.
- **Elimde ne var:** `elimde ne var`. Fiyat modelin tahminidir.
- **Ekran komutları (Windows):** `barış manço videosunu aç`, `abone ol'a tıkla`, `ikinci videoya tıkla`, `aşağı kaydır`, `geri dön`. Satın alma, silme ve gönderme düğmeleri onay ister.
- **Uyku:** `ben uyuyorum` de; gece yeni sürüm çıkarsa kendini günceller, `günaydın` deyince anlatır.

- **Kişi havuzu ve Anı Odası:** `kişi havuzu oluştur` WhatsApp ve Instagram listelerini baştan sona tarar, kişileri sırayla okur (turda 12 kişi). Aynı kişinin iki hesabı varsa Anı Odası'nda kürelerini tutup üst üste bırak: tek kişi sayılır, iki sohbeti birlikte değerlendirilir. Kişinin sayfasındaki **Ayır** geri alır.
- **Alışveriş:** `arduino uno almak istiyorum en ucuzunu bul` ya da `proje için arduino uno, hc-sr04, servo motor lazım`. Mağazalarda arar, fiyatları dizer, seçtiğini o mağazanın sepetine koyar; listeler saklanır, `sepetlerimi göster` ya da + > Alışveriş'ten tek tuşla sepet açılır. Giriş ve ödeme sende: GAMM satın almaya dokunmaz, doğrulama ekranını aşmaz.
- **Telefonda onay:** Görüşürken onay isteyen işler telefonunda da çıkar. GAMM okur; `evet, onaylıyorum` ya da `hayır, istemiyorum` de ya da telefondaki düğmeye bas. Komut çalıştırma gibi tehlikeli işler ve çok uzun metinler yalnızca düğmeyle onaylanır.
- **Dışarıdayken haber:** `ben çıkıyorum` de ya da Panel > GAMM > Dışarıdayken haber ver'i aç. Hatırlatmalar, sana kimin yazdığı ve ajan raporları telefonuna şifreli gelir. Bilgisayar açık kalmalı.

## Telefonla konuşma

**Android (normal arama gibi çalar):** Panel > GAMM > Beni ara > **Telefonu eşle** de, karekodu telefonunun kamerasıyla okut. Açılan sayfadan **Uygulamayı indir**, kur, sayfaya dönüp **Uygulamayla eşle**'ye bas. Uygulamanın istediği izinleri ver. Kaynağı `telefon/` klasöründedir.

**Ders çalışma modu:** `ders modunu aç`, `fotosentez çalışalım`, `40 dakika çalışalım` ya da **+ > Ders çalış**. 10. sınıfın 10 dersi ve 224 konusu MEB'in resmî programından ([tymm.meb.gov.tr](https://tymm.meb.gov.tr)) alınmıştır. Konuya dokun: anlatır; **Test**: beceri temelli sorular yazar, cevaplarını ikinci kez çözüp denetler. Yanlışların 1, 3, 7, 16 ve 35 gün sonra yeniden sorulur. Süre tutar, mola verdirir, çalışırken mesaj bildirimlerini susturur.

**Ekrandan soru çözme:** Her yerde **Ctrl+Alt+S** (ya da `ekrandaki soruyu çöz`, ya da görüntüyü ders ekranına Ctrl+V). Soruyu çerçevele; önce ipucu verir, istersen adım adım çözer. Soru iki kez çözülür, sonuçlar tutmazsa bunu söyler. Yalnızca seçtiğin parça, izin verdiğin modele gider. Anlatım ve çözümler modeldendir, yanlış olabilir.

**Sınavlar, temel, notlar:** Konular dört yazılıya bölünmüştür (1. dönem 1-2, 2. dönem 1-2). Kaynak MEB ÖDSGM'nin konu soru dağılım tablolarıdır; o yılın tablosu yayımlanmamışsa geçen yılınki, o da yoksa tahmin kullanılır ve ekranda yazar. Okulun farklıysa konuyu taşı. **Yazılı provası** açık uçlu sorar ve puanlar. Yanlışta **Nerede hata yaptım?** hatanın yerini, altındaki eksik konuyu bulur; bilmediğin konuya dokundukça en temele iner. **Notlarım**: yazdığın notta yanlış anladığın yeri gösterir, kabul edersen düzeltir, hepsini PDF yapar.

**Görsel sor:** Yazı kutusunun yanındaki resim düğmesi, Ctrl+V ya da sürükle bırak. Okur, anlatır, sorunu cevaplar. Görsel ancak sen gönderince modele gider.

**Yayın modu:** `yayını aç` ya da **+ > Yayın modu**. GAMM küçülür, ekranın altında küçük bir çubuk kalır. `kaydete dokun`, `dosyaya dokun sonra yeni projeye dokun`, `buraya merhaba yaz` de ya da ekranla ilgili soru sor. Sürekli kayıt yoktur: yalnızca sen bir şey isteyince o anki tek kare alınır. Satın alma, silme, gönderme her seferinde sorulur. `yayını kapat` izni de kapatır.

**Beat öğretmeni:** `beat öğret` ya da **+ > Beat stüdyosu**. Tarzı seç; parlayan kutulara dokunarak beat'i adım adım kur, nedenini öğren. **Ne eksik?** beat'ini dinler, **Daha kaliteli yap** değişiklik önerir, öncesini ve sonrasını dinletir. WAV olarak alırsın. FL Studio gibi kendi programında öğrenmek için `ekranda beat öğret`: ekranına bakar, sıradaki adımı yerinde çerçeveler. Başka programlar için `ekranda photoshopta arka plan silmeyi öğret` gibi söyle.

**Ses dosyası:** `ses dosyası yap: metin`, `cevabını ses dosyası yap` ya da **+ > Ses dosyası**. WAV olarak İndirilenler'e yazılır, metin bilgisayarından çıkmaz.

**Arkadaşına ders erişimi:** Panel > GAMM > **Arkadaşına ders erişimi**. Bir ad yaz, anahtarı ya da bağlantıyı arkadaşına gönder; telefonundan [GAMM Ders](https://berkcndan.github.io/GAMM/ders/) sayfasını açar. Yalnızca ders kısmını kullanır, çalıştıkları ayrı tutulur ve sana gösterilmez. Cevapları senin bilgisayarındaki GAMM hazırlar (açık olmalı) ve senin Groq/Gemini kotandan düşer; anahtarların bilgisayarından çıkmaz. İstediğin an kapat ya da sil.

**Ses seçimi:** Panel > GAMM > *GAMM'ın sesi*: beş doğal erkek sesten birine dokun, hem seçilir hem bir cümle söyler (ilk seferde 125 MB iner, sonra internetsiz çalışır).

**Öğrenme modu:** Güncel ya da bilmediği bir şey sorulunca GAMM Groq'un veya Gemini'nin web aramasıyla araştırır, bulduğunu kaynağıyla Panel > Hafıza > *Öğrendiklerim*'e yazar ve sonra oradan kullanır. `şunu araştır: …`, `şunu bil: …`, `ne öğrendin`, `unut: …`, `öğrenme modunu kapat`. Fiyat, skor gibi bilgiler dört saat sonra yeniden araştırılır.

**Sesi gelmiyorsa:** `sesini duyamıyorum` yaz; GAMM sesini baştan kurup dener. **+ > Sorun gider > Sesi dene** de aynı işi yapar ve nedenini gösterir.

**Sen GAMM'ı ara:** Telefondaki uygulamada **GAMM'ı ara**. Bilgisayar açık ve GAMM çalışıyor olmalı. Panel > GAMM > Beni ara > *Telefonumdan GAMM'ı arayabileyim* açıkken GAMM, PeerJS buluşma sunucusuna bağlı kalır; yalnızca eşleşmiş telefonun arayabilir.

**Analiz modu:** Bilgisayarda `analiz modunu aç` de ya da **+ > Analiz modu**'na bas; kapatmak için `analiz modunu kapat` ya da Esc. Telefonda, görüşürken `kamerayı aç`, sonra `analiz modunu aç` de. Halka baktığın nesneye kilitlenir, çevresinde bilgi kutucukları açılır; birine dokun ya da `bu ne` de, anlatsın. Kutuları bilgisayarındaki model bulur (ilk seferde yaklaşık 20 MB iner). Tam ad, kısa bilgi ve "bu ne" için tek kareler, yalnızca izin verdiğin modele gider. İnsanlar tanınmaz, yalnızca "İnsan" yazar.

**iPhone ya da uygulamasız:** Panel > GAMM > Beni ara > **Telefonu eşle**: telefonuna ntfy uygulamasını kur, gösterilen kanalı ekle, karekodu telefonunun kamerasıyla okut. Sonra `telefonumu ara` de ya da hatırlatma kur: bildirime basınca açılan sayfada karşılıklı konuşursun. Ses iki cihaz arasında uçtan uca şifreli gider; doğrudan bağlantı kurulamazsa PeerJS'in aktarma sunucusundan geçer. Anahtar yalnızca karekoddadır. Bilgisayarın açık olmalı. Sayfa bu depodan yayınlanır: Settings > Pages > Deploy from a branch > `main`, `/docs`.

Başka yol: Linphone ya da SIP hizmetiyle gerçek numara (aynı panelde).

## Anı Odası

+ menüsünde ya da `anı odasını aç`. WhatsApp'taki herkes bir dal: nasıl biri, yakınlık, uyum, ilgi ve baskı işaretleri, anılar. Yazıya ek olarak emoji, tepki ve çıkartmalar da okunur; +18 görünen çıkartma bilgisayarda elenir. Her yorum mesajla kanıtlanır ve ikinci bir denetimden geçer; yine de tahmindir. Sorular: `Ece beni seviyor mu`, `Ece beni manipüle ediyor mu`, `Ece ile uyumlu muyuz`, `en yakınlarım kim`. Anı eklemek: `Ece'nin dalına ekle: …`.

Üçüncü taraf: `gamm/bridges/suzgec.npz` [NSFWJS](https://github.com/infinitered/nsfwjs) MobileNetV2Mid modelinden dönüştürülmüştür (MIT); `gamm/ui/vendor/qrcode.mjs` [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) (MIT).
