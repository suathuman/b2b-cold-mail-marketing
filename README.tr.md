# B2B Cold Mail Marketing

"Bu mesaj gönderilebilir mi?" sorusunun etrafında kurulmuş, yerelde çalışan bir B2B satış araştırma sistemi. Resmî sicillerden ve ihale ilanlarından şirket bulur, bir ürünün o şirkete uyup uymadığını denetler, mesajı yalnızca kanıtlanmış ürün ifadelerinden hazırlar ve dışarıya etki eden her adımı düz, belirlenimci kodla yazılmış bir izin bekçisinden (Guardian) geçirir.

**23 Aralık 2026 durumu: gerçek mesaj gönderemez.** Gönderim yalnızca deneme sağlayıcısına karşı çalışır; gerçek gönderimin anahtarı kodda bir sabittir (`LIVE_AUTHORIZED = False`). Posta kutusu, takvim ya da ödeme hizmeti bağlı değildir ve hiçbir dil modeli çağrılmaz. Var olan: canlı açık kaynaklarla araştırma yolu, uydurma verilerle bütün satış döngüsü ve ikisinin etrafındaki bekçi.

English: [README.md](README.md) · Kullanım kılavuzu: [docs/KULLANIM.md](docs/KULLANIM.md) · Kod ve belgelerdeki iç ad: Cold Mail Engine (`cme`)

## Kodun zorladığı kurallar

1. **Dışarıya her etkiden önce iki kapı.** Guardian mesajı hazırlanırken ve sağlayıcı çağrılmadan hemen önce, kilit altında, bir kez daha denetler. Arada gelen bir "yazmayın" isteği ya da durdurma böylece geçerli olur.
2. **İzne dil modeli karar vermez.** Guardian, bütçe ve engel listesi testleri olan sıradan koddur. Ülke kuralları [`policies/jurisdictions.yaml`](policies/jurisdictions.yaml) dosyasındadır; yasası asıl kaynaktan okunmamış ülke incelemede kalır.
3. **Bekletilen bekler.** Reddedilen, bekletilen ya da yürütülmeyen bir işlem kendiliğinden yeniden başlamaz. Bir duraklatmayı yalnızca insan bitirir; geri yüklenen yedek acil durdurma açıkken başlar.
4. **Sonucu belirsiz gönderim tekrarlanmaz.** Sağlayıcı cevap vermezse işlem "sonucu bilinmiyor" olur ve bir insanı ya da sağlayıcıdaki kaydı bekler; o kutu bu arada başka mesaj göndermez.
5. **Gönderen kutular kendini korur.** Yeni kutu yavaş başlar. Politika reddi (SMTP 5.7.x) kutuyu ve alan adını, şikâyet ya da çok sayıda geri dönen mesaj kutuyu duraklatır.
6. **Kaynağın koşulları okunmuş olmalı.** Bir veri kaynağı, koşulları asıl sayfasından okunduktan sonra [`policies/sources.yaml`](policies/sources.yaml) içinde etkin olur.
7. **Yapay zekâ aracı onay veremez.** Aracın aldığı anahtar okur, iş başlatır ve durdurur. Mesaj onayı ve kişi serbest bırakma, insanın kendi oluşturduğu ikinci anahtarı ister.

## Nasıl sınandı

- 23 Aralık 2026'da **1373 test ve iki kaos çalıştırması geçti** (`SEED=129 scripts/check.sh`, geliştiricinin Mac'inde; henüz CI yok).
- **110 dondurulmuş senaryo** koddan önce mimari belgeden yazıldı; beklenen sonuçları bir testi geçirmek için değiştirilmez.
- Cevap sınıflandırma, ürün okuma ve şirket eşleştirme, ayrı tutulan veri kümelerinde birer kez ölçüldü.
- Dokuz tur bağımsız denetim, testlerin kaçırdığı hataları buldu; her biri önce başarısız olan bir testle gösterildi, sonra düzeltildi. Açık kalanlar dahil hepsi [PROJECT_STATUS](docs/implementation/PROJECT_STATUS.md) belgesinde yazılıdır. Son üç değişikliği henüz başka kimse incelemedi.

Bütün test verileri uydurmadır.

## Ne yapmaz

- E-posta göndermez. Kutu bağlamak için yasal gönderen, ilk hedef ülke için avukat denetimi ve açık bir karar gerekir; üçü de açık ([USER_DECISIONS](docs/decisions/USER_DECISIONS.md)).
- Kişiye özel metin yazmaz, dil modeli çağırmaz. Mesajlar iki sabit şablondan gelir.
- Hiçbir şey satmadı; ölçülmüş bir cevap ya da dönüşüm oranı yok. Bu depodaki satış sayılarının hepsi uydurma veriden gelir.
- Hukuki tavsiye değildir.

## Denemek için

Kurulum ve komutlar: [README.md](README.md#try-it). Günlük kullanım: [docs/KULLANIM.md](docs/KULLANIM.md).

## Bu depo hakkında

Özel bir çalışma deposunun 23 Aralık 2026 tarihli, tek kayıtlık kopyasıdır. Yayın için çıkarılan ya da kısaltılanlar: geliştiricinin bilgisayarına ait notlar ve kullanım koşulları yeniden kullanımı kısıtlayan bir siteden okunmuş rakam tabloları. Sistem Claude Code ile geliştirildi. Henüz lisans seçilmedi; şimdilik tüm hakları saklıdır.
