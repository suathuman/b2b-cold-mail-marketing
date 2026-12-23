# Kullanım kılavuzu

Sistem ürününü anlatan belgeyi okur, resmî kaynaklarda talep arar, uygun kurumları ayırır ve mesaj taslağı hazırlar.
**Şu an hiç kimseye gerçek mesaj gönderemez.** Gönderim yalnızca deneme ortamında çalışır.

## Bir kez yapılacaklar
Terminalde proje klasöründe:

    .venv/bin/cme approver

Bu komut senin kişisel anahtarını oluşturur ve yerini ekrana yazar: `~/.config/cold-mail-engine/token-approver-default`. Onay, silme ve anlaşma kaydı yalnızca bununla yapılır. Bu dosyayı hiçbir yapay zekâ aracına verme.
`~/.config/cold-mail-engine/hash.key` dosyasının bir kopyasını güvenli bir yerde sakla. Kaybolursa sistem, yazılmasını istemeyen kişileri tanıyamaz ve çalışmayı reddeder.

## Mac yeniden başladıysa


    scripts/pg.sh start
    .venv/bin/cme serve

Sonra tarayıcıda http://127.0.0.1:47831 adresini aç, anahtar dosyasının içeriğini "Token" alanına yapıştır ve "Bağlan"a bas.

## Yeni ürün: adım adım
1. **Ürününü anlat.** Örnek metni kendi ürününe göre değiştir ya da dosya seç. Hazır, denenmiş ve planlanan şeyleri ayrı yaz.
   - Denediğin özelliğin sonuna `[tested: nasıl denendi]`, faydanın sonuna `[evidence: kanıt]` ekle. Mesajda yalnızca bunlar kullanılır.
   - Almanca mesaj için belge de Almanca olmalı. İfadeler çevrilmeden aynen kullanılır.
   - Sistem neyin eksik olduğunu yazar. Yanlış okuduysa "Belge bölümleri" kısmında başlıkları kendin ata.
   - Okuyucu serbest yazılmış belgelerde çok şey kaçırır. Kaydettikten sonra "Belge bölümleri" kısmında ürününü aç: başlıkları bölümlere ata, altındaki "Ürün bilgileri" alanında durum, dil, sektör ve asgari şartları kontrol et, yanlışsa kendin yaz (onay anahtarı gerekir). Belgeyi değiştirirsen bu bilgiler yeniden sorulur. Kanıt buradan girilemez, belgede yazmalıdır.
2. **Talep ara.** Ülkeyi seç ve o ülkenin dilinde 1-5 kelime yaz (örneğin "Dokumentenmanagement"). Konu kodu isteğe bağlı. "Planlanan alımlar" kutusu, henüz ihale açılmamış planları ve piyasa araştırmalarını arar; erken iletişimin normal olduğu yer burasıdır. Yalnızca AB'nin başvurusu hâlâ açık resmî ihaleleri okunur, yani çoğunlukla kamu kurumları çıkar.
   - "Her gün ara" düğmesi aynı aramayı günde bir kez yeniler (en çok 5 arama). Yalnız sistem açıkken çalışır, kaçan günler toplu olarak telafi edilmez, "Acil durdur" bunu da durdurur. Son 24 saatte ilk kez görülen ihalelerin yanında "YENİ" yazar.
   - Birleşik Krallık için kaynak Find a Tender'dır: İngilizce kelime yaz. "Kaynağın tamamı okunamadı" yazarsa kelimeleri daralt.
3. **Fırsatlar.** Baştaki harf sıradır: A önce bak, B bakmaya değer, C zayıf ya da bilgi eksik, D bekleyebilir. Harf izin değildir. Her kurumda neyin eksik olduğu yazar. Bildiğini kaynağıyla birlikte gir. Kanıtlanmış ihtiyaç olmadan hiçbir kurum "uygun aday" olmaz. Hastane, sigorta ve hukuk gibi sektörler ayrıca durdurulur.
   - Açık bir ihalede doğru yol duyurudaki başvurudur, soğuk e-posta değil. Soruları da duyurudaki resmî yoldan sor.
   - "İlgilenmiyorum" o ihaleyi listeden gizler. Kurumun başka açık ihalesi varsa onun yerine o görünür. Hiçbir şey silinmez.
   - "Başvuracağım" ihaleyi yıldızlar ve üstteki **Başvuracaklarım** listesine kalan süresiyle ekler.
4. **Başvuracaklarım listesini takip et.** Kurumlar tarihleri sık değiştirir: 22 Aralık'ta kayıtlı 18 açık ihalenin 4'ü birkaç gün içinde yeniden yayımlanmıştı.
   - "Değişiklik var mı, şimdi bak" yeni tarihi, iptali ve sonuç duyurusunu arar. "Her gün kendiliğinden bak" bunu günde bir kez yapar, yalnız sistem açıkken.
   - "DEĞİŞTİ": bilgiler yeni duyurudan alındı. "İPTAL YA DA DEĞİŞİKLİK BİLDİRDİ" ve "DURDURULMUŞ OLABİLİR": karar vermeden duyuruyu oku.
   - "SAATİ BİLİNMİYOR": ihale o gün sabah da kapanabilir.
   - "son kontrol" tarihi eskiyse gösterilen bilgi de eski olabilir. Başvurmadan önce her zaman duyurunun kendisine bak. Kurumun yalnızca kendi sitesinde yaptığı değişiklikleri sistem göremez.
   - "Takvim dosyası indir" son tarihleri takvimine eklemen için dosya verir (7 ve 2 gün önce hatırlatır). Tarih değişirse yeniden indir.
5. **Mesajı önizle.** Metni ve ülke kuralını gösterir, hiçbir şey göndermez.
6. **Anlaşmalar.** Aşama, imza ve gelen ödemeyi elle kaydedersin. Sistem para hareketi yapmaz. Tutarı ayırıcısız yaz: `25000` ya da `25000,50`.

## Arada bakılacaklar
- **Bakman gereken cevaplar:** Sistemin emin olamadığı cevaplar. Metin saklanmaz, posta kutusunda okuman gerekir.
- **Aynı şirket mi?** Benzer kayıtlar. Emin değilsen karar verme. Karar geri alınabilir.
- **Kişisel veriler:** Biri silinmek isterse adresini buraya yaz. Bu silme geri alınamaz.

- **Göndericiler:** Gerçek gönderim kapalı. Burada alan adının yaşı, başlangıç günü ve günlük üst sınır girilir; duraklatılan göndericiyi yalnız sen, nedenini yazarak yeniden açarsın.

## Durdurma ve yedek
- Ekrandaki "Acil durdur" düğmesi ya da `.venv/bin/cme stop-all "neden"` her şeyi durdurur. Yeni gönderim o andan sonra başlamaz. O sırada yola çıkmış bir mesaj varsa ekran bunu söyler.
- Yeniden açmak için: ekrandan durdurduysan "Durdurmayı kaldır", terminalden durdurduysan `.venv/bin/cme clear-stop-all`.
- Yedek: `.venv/bin/cme backup`. Yedekler şifreli değildir ve `.runtime/backups` içindedir.

## Bilinen sınırlar
- Serbest yazılmış belgeleri zayıf okur: son kör ölçümde kanıtlı ifadelerin 7/22'sini buldu, başlıklar elle atanınca 17/22'sini. Olgunluk bilgisini 15 belgenin 3'ünde, asgari şartların 21'inden 2'sini doğru okudu. Bu yüzden kaydettikten sonra "Ürün bilgileri" alanını mutlaka kontrol et.
- İsviçre ve Almanya'ya izinsiz soğuk e-posta kurallar gereği engellenir. Kurallar bir avukat tarafından kontrol edilmedi.
- Ayrıntılı durum: `docs/implementation/PROJECT_STATUS.md`.
