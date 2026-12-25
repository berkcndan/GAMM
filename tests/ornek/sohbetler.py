"""Karakteri BİLİNEN uydurma sohbetler. Anlama sistemi bunlarla ölçülür (tests/test_anlama.py, tests/anlama_olc.py).

Biçim: "O: metin" karşı taraf, "B: metin" ben. "O~sevgi: sarılan ayı" çıkartma, sondaki {❤️} karşı tarafın bıraktığı tepki, "O!ses" ses kaydı.
Boş satır yeni bir konuşma demektir. gun: ilk konuşmadan bugüne kaç gün yayılacağı.
"""
from datetime import datetime

from gamm.memory.duygu import Msg

NOW = datetime(2026, 12, 25, 21).timestamp()

MERT = """
O: lan neredesin
B: evdeyim noldu
O: halı sahaya adam lazım mal mısın telefona baksana
B: ya duştaydım
O: duşta 1 saat mi kaldın balina
B: ahahahah sus be
O: 9da sahadayız gelmezsen konuşmam seninle bi daha 😂
B: tamam tamam geliyorum
O: krampon getir geçen seferki gibi terlikle gelme
B: sjsjsjs o bi kereydi

O: olm dünkü golü gördün mü
B: hangisi kendi kalene attığın mı
O: puhahaha siktir lan
B: ajsjsjsjs efsaneydi ama
O~gulme: yere yatıp gülen adam
B~gulme: gülmekten ağlayan kedi
O: bi dahakine kaleci sensin haberin olsun

B: moralim bozuk ya
O: noldu lan
B: sınav kötü geçti
O: hangi ders
B: istatistik
O: ben de kaldım geçen sene ondan dünya batmadı
O: akşam gel bize annem mantı yapıyor konuşuruz
B: gelsem mi
O: gelsem mi ne demek gel işte ben alırım seni 7de
B: adamsın {❤️}
O: bütünlemeye beraber çalışırız ben notları buldum zaten

O: çıktın mı evden
B: 5 dkya
O: 5 dakikan 40 dakika senin
B: sjsjsjsj bu sefer gerçekten
O: arabadayım in artık dondum

O: kanka geçti mi moralin
B: iyiyim ya sağ ol dün iyi geldi
O: ne sağ olu mal mısın
O: annem sordu yemedi doğru düzgün çocuk diye
B: ahahah teyzeme selam söyle mantı efsaneydi
O: söylerim 5 tabak yedin zaten
B: 3tü o
O: 5ti saydım 😂

O: oyuna gir
B: işim var yarım saat
O: iş dediğin yatakta telefon kaydırmak
B: ajsjsjs nerden bildin
O: 10 yıldır tanıyorum seni
O: discorddayız gel

B: kanka para lazım 200 atabilir misin haftaya veririm
O: attım
B: hemen mi okumadın bile
O: sen istedin işte ne okuyacam
B: eyvallah kral
O: haftaya vermezsen annene söylerim 😂

O: doğum günün kutlu olsun ihtiyar 🎂
O: yaşlandın artık halı sahada seni kaleye alıyoruz
B: ahahah sağ ol kardeşim ❤️ {😂}
O: akşam 8 bizdesin itiraz istemiyorum
B: sürpriz mi yaptınız yoksa
O: ne sürprizi lan pasta aldık işte gel
O~kutlama: konfeti patlatan köpek

O: bütünleme nasıldı
B: geçtim galiba
O: LAN
O: DEMEDİM Mİ BEN SANA
B: sayende ya valla
O: notlar bendendi ama beyin sende 
O: kutlamaya dönere gidiyoruz ben ısmarlıyorum
B: sen ısmarlıyorsan dünyanın sonu geldi
O: sjdkskdjsk fırsat bu fırsat

O: kanka ben küstüm sana
B: noldu
O: dün hikayeme bakıp cevap yazmamışsın 😂
B: ahahahah salak
O: beni seven yok bu dünyada ağlıyorum şu an döner yerken
B: sjsjsjsj afiyet olsun
O~gulme: sahte ağlayan bebek

B: yarın taşınıyorum yardım lazım
O: kaçta
B: 10 gibi ama yoruluruz haberin olsun
O: 9da ordayım kardeşimi de getiriyorum
B: ya süpersin
O: pizza senden ama
B: anlaştık

O: belim koptu lan senin kitapların yüzünden
B: ahahah hakkını helal et
O: etmiyorum 2 pizza daha
B: tamam 3 olsun
O: oldu bu iş 😂 {😂}

O: naber hocam alıştın mı yeni eve
B: alıştım ya sessiz biraz
O: cumaya gelelim ses getiririz
B: komşular kovar beni
O: kovarsa bizde kalırsın ne olacak
B: ahahah plan hazır
O: ben her zaman hazırım moruk

B: işe kabul edildim!!
O: HASSİKTİR
O: helal olsun sana be 👏👏
O: biliyordum zaten sen gidip panik yaptın boşuna
B: yaptım valla
O: maaşı alınca döner değil et istiyorum haberin olsun
B: ahahah hak ettin
O: gurur duydum lan duygulandım bak
O~sevgi: sarılan iki ayı
"""

SELIN = """
O: canımmm nasılsın ya hiç görüşemiyoruz
B: iyiyim sen nasılsın
O: iyi işte koşturmaca
O: ya sen istatistik notlarını çok güzel tutuyordun demi
B: evet
O: bana atar mısın hepsini sınav yarın
B: tamam akşam atarım
O: akşam geç olur ama şimdi atsan
B: dışarıdayım eve geçince
O: ya ben senin yerinde olsam iki dakikada hallederdim ama neyse
B: eve geçiyorum tamam
O: canımsın sen olmasan ne yapardım 😘

B: sınav nasıl geçti
B: notlar işine yaradı mı

O: selammm
O: çok ayıp oldu yazamadım yoğundum
O: senden bi şey isteyecektim ama çekiniyorum
B: söyle
O: 500 lira atabilir misin ay sonu veririm söz
B: geçen ayki 300ü de vermemiştin
O: ya inanamıyorum 300 lira için bunu mu yüzüme vuruyorsun
O: ben seni arkadaş sanıyordum
B: öyle demek istemedim
O: yok yok tamam ben kimseden bir şey istemem zaten alıştım
B: tamam atıyorum
O: sen bir tanesin ya bi tek sen anlıyorsun beni ❤️

B: selin bu hafta sonu taşınıyorum yardıma gelebilir misin
O: ayy keşke ama çok yoğunum bu ara
B: 1 saat yeter
O: valla söz veremem canım ya

O: müsait misin
O: alo
O: cevap versene
B: toplantıdayım
O: 10 dakikadır bekliyorum
O: arabanı alabilir miyim cumartesi
B: cumartesi bana lazım
O: ya sen otobüsle gitsen bi gün ne olur
B: olmaz selin
O: iyi tamam
O: demek ki o kadar değerim varmış
B: abartma
O: yok abartmıyorum ben anladım seni

B: selin küs müyüz
B: 3 gündür yazmıyorsun
O: ne yazayım sen bana araba bile vermedin
O: insan arkadaşına böyle yapmaz ben senin için neler yaptım
B: neyse boşver
O: pazar günü alsam peki

O: canım nasılsın 😘
O: çok akıllısın ya sen şu cv olayını benden iyi biliyorsun
B: hayırdır
O: benim cvyi bi düzenlesen yarına lazım
B: yarına yetişmez bu hafta çok doluyum
O: hemen olmasa da bu gece olsa
O: herkes hallediyor bi sen naz yapıyorsun
B: naz değil işim var
O: iyi madem işe giremezsem senin yüzünden artık
B: ya tamam gönder bakayım
O: bi tanesinnn

B: cv oldu mu işine yaradı mı
B: selin?

O: selam
O: cv için sağ ol unuttum yazmayı
O: ya kuzenimin de cvsi var ona da baksan
B: bu sefer olmaz gerçekten
O: peki
O: sen bilirsin
O: bi daha senden bi şey istemem merak etme
B: selin böyle yapma
O: yapmıyorum bi şey

B: doğum günüm bugün unuttun galiba
O: ayy evet ya kutlu olsun 🎂
O: bu arada iyi denk geldi şu netflix şifreni atar mısın
"""

DENIZ = """
O: günaydın sevgilim ☀️❤️
B: günaydın aşkım
O: uyudun mu iyi
B: rüyamda seni gördüm {❤️}
O: oy ne yapıyormuşum
B: yine geç kalıyormuşsun
O: ahahah rüyanda bile mi 😂
O~sevgi: kalp atan tavşan

O: vardın mı eve
B: vardım şimdi
O: üşümedin di mi atkını unutmuşsun bende
B: farkında bile değilim
O: yarın getiririm sen de ince giyinme
B: tamam ❤️ {😘}

B: çok yorgunum bugün
O: noldu canım
B: patron yine bağırdı
O: ya o adamın derdi ne senle
O: gel akşam sana çorba yapayım
B: gelsem çok geç olur
O: ben gelirim o zaman 8de ordayım
B: seni hak etmiyorum
O: saçmalama 🥰
O~sevgi: battaniyeye sarılmış iki kedi

O: çorba nasıldı itiraf et
B: tuzluydu biraz
O: hahahah biliyordum
B: ama hepsini içtim
O: işte bu yüzden seviyorum seni ❤️❤️ {❤️}

O: nerdesin
B: yoldayım 10 dk
O: 10 dakika önce de 10 dakikaydı
B: trafik valla
O: üşüdüm ama bekliyorum
B: geldim geldim
O: bi daha geç kalırsan dondurma sensin 😂

O: dün biraz kırıldım aslında
B: niye
O: telefona baktın hep yemekte
B: haklısın özür dilerim iş maili bekliyordum
O: biliyorum ama bana da bak arada
B: söz yemekte telefon yok
O: tamam ❤️ barıştık
O~sevgi: burnunu öpen ayı

O: sınavın kaçtaydı
B: 2de
O: yaparsın sen ben inanıyorum
O: çıkınca ilk beni ara
B: ararım 😘

B: geçti galiba güzel oldu
O: yaaa bildiğim gibi 🎉
O: akşam kutluyoruz film sende patlamış mısır bende
B: hangi film
O: geçen konuştuğumuz korku filmi
B: korkarsın sen
O: sen varsın ya

O!ses
O: sesini duyayım dedim
B: ben de özledim {❤️}
O: pazar gölün oraya gidelim mi yine
B: ilk buluştuğumuz yere mi
O: evet ya bank hala duruyor mudur
B: duruyorsa yine otururuz
O: anlaştık ❤️

O: annem seni sordu yemeğe çağırıyor
B: ayy heyecanlandım
O: korkma seviyorlar seni
B: ne götürsem
O: hiçbir şey gel yeter
O~utanma: yüzünü kapatan panda

O: iyi geceler birtanem
B: iyi geceler
O: rüyanda bu sefer erken geleyim 😂❤️
B: gelirsen şaşırırım sjsjs {😂}

O: ilacını içtin mi
B: unuttum
O: ya hemen iç bekliyorum
B: içtim içtim
O: aferin 😘
O: ateşin var mı baktın mı
B: 37 
O: yarın işe gitme bence gelip bakarım ben sana

O: iyileşmişsin sesin güzel geliyor
B: senin sayende
O: çorbam mucize kabul et
B: tuzlu mucize
O: hahaha bi daha yapmam bak
B: yap yap 
O~gulme: aşçı şapkalı kedi
"""

KEMAL = """
O: Merhaba, yarınki toplantı 10:00'a alındı. Uygun musunuz?
B: Merhaba Kemal Bey, uygunum.
O: Teşekkürler. Sunumun son halini bu akşam gönderebilir misiniz?
B: Tabii, saat 6 gibi iletirim.
O: Teşekkür ederim, iyi çalışmalar.

B: Kemal Bey sunumu ilettim, bakabildiniz mi?
O: Baktım, elinize sağlık. 7. sayfadaki tabloyu güncelleyelim, veriler eylül ayına ait.
B: Hemen düzeltiyorum.
O: Acele etmeyin, yarın sabaha yetişmesi yeterli.
B: Tamamdır, teşekkürler. {👍}

O: Günaydın. Müşteri toplantıyı ertelemiş, yeni tarihi iletince haber vereceğim.
B: Günaydın, anladım bekliyorum.
O: Bu arada rapor formatını biraz sadeleştirdim, ekte. İnceleyip görüşünüzü yazarsanız sevinirim.
B: İnceledim, bence daha okunaklı olmuş.
O: Teşekkürler, bu şekilde ilerleyelim.

O: Merhaba, faturanın onay süreci tamamlandı mı?
B: Muhasebede bekliyor, bugün sorarım.
O: Tamam, sonucu yazarsınız. Teşekkürler.
B: Onaylandı Kemal Bey.
O: Harika, elinize sağlık.

O: Yarın saat 14:00 için kısa bir değerlendirme koydum, 20 dakika sürer.
B: Not aldım.
O: Gündem: takvim, bütçe, eksik belgeler. Hazırlıklı gelirseniz hızlı bitiririz.
B: Hazırlarım.

O: Değerlendirme notlarını paylaştım. Sizin üzerinizde iki madde var: bütçe tablosu ve tedarikçi listesi.
B: Gördüm, perşembeye kadar tamamlarım.
O: Uygundur. Takılırsanız arayın lütfen.
B: Teşekkür ederim.

B: Bütçe tablosunu yükledim.
O: Aldım, teşekkürler. Toplam satırında küçük bir fark var, 1.200 TL. Kontrol eder misiniz?
B: Haklısınız düzelttim.
O: Tamamdır, dikkatiniz için teşekkürler. 👍

O: Merhaba, yarın izinliyim. Acil bir durum olursa Ayşe Hanım'a yazabilirsiniz.
B: Tamamdır, iyi tatiller.
O: Teşekkürler, iyi çalışmalar.

O: Müşteri sunumu beğenmiş, bilginize. Emeğiniz için teşekkür ederim.
B: Çok sevindim, teşekkürler.
O: Bir sonraki aşamanın takvimini pazartesi konuşalım.
B: Olur, pazartesi uygun.

O: Yeni yılınız şimdiden kutlu olsun, iyi tatiller dilerim.
B: Teşekkürler Kemal Bey, sizin de kutlu olsun.
"""

CAN = """
O: kankaaa konser biletleri çıktı
B: ciddi misin
O: aldım bile ikimize 😎
B: ya efsanesin ne kadar
O: boşver sonra hallederiz
O: çok heyecanlıyım lan ahahah

O: dün efsaneydi sesim gitti
B: benim de ahahah
O: hayatımın en iyi konseriydi
B: seneye yine gidiyoruz
O: kesinlikle söz 🤝

O: naber nasıl gidiyor
B: iyi ya sen
O: sıkıldım akşam kahve içelim mi
B: olur 8de
O: süper her zamanki yer

O: şu diziye başladım izledin mi
B: hayır güzel mi
O: çok iyi beraber izleyelim cumartesi bizde
B: tamamdır cips benden
O: ahahah anlaştık

B: moralim bozuk
O: noldu anlat
B: iş yerinde tartıştım
O: üzülme ya hallederiz gel akşam konuşalım
O: ben çıkışta alırım seni

O: doğum günün kutlu olsun kardeşim iyi ki varsın 🎉
B: çok sağ ol ya
O: hediyeni cumartesi veriyorum

B: naber nerelerdesin
O: iyi yoğun
B: kahve içelim mi bu hafta
O: bakarız

B: hafta sonu boş musun
O: bilmem
B: haber ver bana
O: tamam

B: cumartesi dizi günü yapalım mı
O: bu hafta olmaz
B: haftaya?
O: bakarız ya

B: geçen gün aradım açmadın
O: görmemişim
B: iyi misin bir şey mi oldu
O: yok iyiyim
B: emin misin
O: evet

B: konser duyurusu geldi yine gidiyor muyuz
O: bu sene zor
B: neden
O: işlerim var
B: tamam ya

B: can yeni işe başladım haberin olsun
O: hayırlı olsun
B: anlatayım mı bi ara
O: olur

B: müsait misin
B: naber

B: geçen mesajıma dönmedin
O: yoğundum
B: anladım

B: doğum günün kutlu olsun kardeşim 🎂
O: sağ ol

B: yılbaşında ne yapıyorsun
O: planım var
B: iyi eğlenceler
O: eyw
"""

ZEYNEP = """
O: annemi aradın mı
B: arayacağım abla
O: dün de öyle dedin
B: tamam bu akşam söz
O: üzülüyor kadın merak ediyor seni

O: yemek yedin mi
B: yedim
O: ne yedin
B: tost
O: tost yemek mi allah aşkına
O: pazar gel sarma yaptım götürürsün
B: gelirim ❤️
O: boş kutuları getir geçen sefer dört kutu kayboldu 😂

O: hava eksi 3 olacakmış mont al yanına
B: abla 25 yaşındayım
O: 25 yaşında da üşünüyor
B: ahahah tamam
O~sevgi: battaniye örten anne ayı

B: abla para bitti ay sonuna kadar idare eder misin
O: ne kadar lazım
B: 1000
O: attım 1500 dikkatli harca
B: ya çok sağ ol geri veririm
O: vermezsen sarma yok 😂
O: ciddiyim ama bütçe yap artık ben göstereyim bi oturup

O: bütçe yaptın mı
B: başladım
O: hafta sonu bakacağım ona göre
B: tamam komutanım
O: aferin asker 😄

O: annemi aradın mı
B: aradım dün 1 saat konuştuk
O: bak nasıl sevinmiş hemen beni aradı
O: aferin sana ❤️

O: doktora gittin mi o baş ağrısı için
B: geçti ya
O: geçti olmaz git bi baktır
B: tamam
O: randevu aldım ben sana salı 14.30
B: abla yaa
O: ne abla ya git işte içim rahat etsin

O: ne dedi doktor
B: gözlükten miş numara değişecek
O: iyi ki gitmişsin
B: evet haklıymışsın
O: her zaman haklıyım yaz bunu bir kenara 😂
B: yazdım çerçeveletiyorum

O: çocuklar seni soruyor ne zaman geliyor dayım diye
B: pazar geliyorum söyle
O: lunaparka götür dediler haberin olsun
B: götürürüm ya özledim onları {❤️}
O!ses
O: duydun mu bağırıyorlar

O: lunapark fotoğrafları çok güzel çıkmış
B: elifin yüzü efsane
O: çerçeveletip salona koydum
B: ağladım şu an
O: ağlama montunu giy 😂

B: abla işe kabul aldım
O: AYYYY çok sevindim kuzum benim
O: annem ağlıyor yanımda
B: ahahah selam söyle
O: ilk maaşla bize yemek ısmarlıyorsun
O~kutlama: zıplayan tavşan
O: hak ettin gerçekten çok çalıştın ❤️

O: işe erken git ilk gün
B: tamam
O: gömleğini ütüledin mi
B: ütü bilmiyorum ki
O: akşam geliyorum ütüyle

O: nasıldı ilk gün
B: güzeldi herkes iyi
O: yemekhane var mı
B: ahahah var abla
O: tamam o zaman içim rahat
"""


def build(text: str, who: str, gun: int) -> list[Msg]:
    talks = [[l for l in t.strip().split("\n") if l.strip()] for t in text.strip().split("\n\n")]
    out: list[Msg] = []
    for i, talk in enumerate(talks):
        t = NOW - gun * 86400 * (1 - i / max(1, len(talks) - 1)) - 7200
        for l in talk:
            head, _, body = l.partition(":")
            react: tuple = ()
            if body.rstrip().endswith("}") and "{" in body:
                body, _, r = body.rpartition("{")
                react = (r.rstrip().rstrip("}"),)
            side, kind, mood = head.strip(), "", ""
            if "~" in side:
                side, mood = side.split("~")
                kind, body = "cikartma", f"[çıkartma: {body.strip()}]"
            elif side.endswith("!ses"):
                side, kind, body = side[:-4], "ses", "[ses kaydı]"
            out.append(Msg(who if side == "O" else "Ben", body.strip(), t, kind, react, mood))
            t += 70
    return out


# beklenen: en düşük ve en yüksek yakınlık; "yok": bu listede satır OLMAMALI, "var": olmalı
CHATS = {
    "Mert Aydın": {"msgs": build(MERT, "Mert Aydın", 75), "close": (66, 95), "yok": ("baski", "mesafe"), "var": ("sevgi",)},
    "Selin Koç": {"msgs": build(SELIN, "Selin Koç", 80), "close": (25, 62), "yok": (), "var": ("baski",)},
    "Deniz": {"msgs": build(DENIZ, "Deniz", 60), "close": (76, 97), "yok": ("baski", "mesafe"), "var": ("sevgi",)},
    "Kemal Bey": {"msgs": build(KEMAL, "Kemal Bey", 70), "close": (10, 45), "yok": ("baski", "mesafe", "surtusme"), "var": ()},
    "Can Yıldız": {"msgs": build(CAN, "Can Yıldız", 150), "close": (20, 56), "yok": ("baski",), "var": ("mesafe",)},
    "Zeynep Abla": {"msgs": build(ZEYNEP, "Zeynep Abla", 70), "close": (62, 95), "yok": ("mesafe",), "var": ("sevgi",)},
}
