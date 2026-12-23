# COLD MAIL ENGINE
## Master Architecture & Implementation Specification

**Sürüm:** 1.0 — mimari temel / 26 Kasım 2026  
**Ürün adı:** `Cold Mail Engine.app` (önceki çalışma adı: SALES ENGINE)  
**Repository:** `cold-mail-engine` · **MCP kimliği:** `cold-mail-engine`  
**Hedef:** macOS üzerinde bağımsız, local-first, yeniden kullanılabilir ve sürekli ölçülebilir biçimde gelişen B2B ticari zekâ ve satış altyapısı.  
**Geliştirme:** Claude Code. **Çalışma:** bağımsız uygulama servisi; Claude Code bir istemci ve yetkili geliştirme aracı, zorunlu çalışma motoru değil.  
**Durum:** onaylanmış genel vizyon ve önerilen ayrıntılı mimari; uygulama, canlı API benchmark'ları, ticari pilot ve Mac kabul testleri henüz doğrulanmadı.  
**Görsel eşlikçi:** `Cold_Mail_Engine_Workflow_Atlas.pdf` (9 sayfa) ve `Cold_Mail_Engine_Master_Workflow.png`. Bu Markdown tek başına okunabilir; şemalar aşağıda da bulunur.

---

## 0. Claude Code için bağlayıcı çalışma talimatı

Bu dosya bir ürün vizyonu, mimari sözleşme, gereksinim kaydı, geliştirme yol haritası ve kabul testi kataloğudur. Tek seferde devasa bir uygulama yazma talimatı değildir. Önce mevcut repository, Mac ortamı, mevcut kod ve izinleri incele; yoksa temiz başlangıç öner. Var olan dosyaları, worktree'leri ve kullanıcı değişikliklerini koru. Bu dokümanda belirtilen öneriler birbiriyle çelişirse aşağıdaki öncelik uygulanır: (1) hukuk, güvenlik, veri hakları, kullanıcı izinleri ve bütçe; (2) kanıtlanmış işlevler ve veri bütünlüğü; (3) kullanıcının kalıcı hedefi; (4) bu dokümanın kararları ve kabul kriterleri; (5) uygulama kolaylığı. Çelişkiyi ADR kaydında açıkla; kritik sınırları kendiliğinden gevşetme.

- Her geliştirme iterasyonunda **bir ölçülebilir birincil uçtan uca sonuç** seç; bağımsız işleri değer katıyorsa paralelleştir. Araştırma, kod, test ve gerçek ticari çıktıyı birbirinden ayır.
- Gereksinimleri ID ile takip et. `planned / in_progress / implemented / verified / blocked / deferred / superseded` durumlarından biri ve kanıt yolu, sonraki adım, sorumlu ve gerekçe her açık işte bulunmalı. Sessizce atlamak yasak.
- Kod veya agent raporu başarı kanıtı değildir. Bağımsız testler, negatif senaryolar, gerçek çıktı ve audit kayıtları gereklidir. Mock, sentetik, replay, shadow, live ve ticari sonuç etiketleri ayrı tutulur.
- Belirsiz düşük riskli teknik ayrıntıları en ekonomik ve kaliteli yöntemle çöz; alternatifleri kısa ADR ile kaydet. Gerçek harcama, yeni erişim, önemli fiyat/taahhüt, dış iletişim, kritik mimari/güvenlik değişikliği için yalnızca gerekiyorsa kullanıcıya toplu karar sun. Bloke olmayan işleri sürdürebilirsin.
- Yeni abonelik, ücretli API, dış e-posta gönderimi, gerçek müşteri taahhüdü veya yeni kimlik bilgisi erişimi bu dosyayla yetkilendirilmiş değildir. Diğer projelerin bütçesi (MENTIS dahil) burada kullanılamaz. Varsayılan dış ücretli işlem bütçesi ve dış gönderim yetkisi **tanımlanmamış/kapalıdır**; mevcut ücretsiz veya açık kaynak imkanları da kullanım koşullarına ve izinlere bağlıdır.
- Güvenlik testlerini, kalite eşiklerini veya başarısız kayıtları performansı iyi göstermek için değiştirme. İyileştirme yalnızca yetkili, test edilmiş ve geri dönüş planı olan değişikliklerle yapılır.
- Bu doküman yeni kararlarla versiyonlanır; önceki kararların ve gereksinimlerin tarihi korunur. Üretim sırları ve gerçek kişisel veriler bu dosyaya, Git'e, loglara veya model promptlarına eklenmez.

## 1. Misyon, kapsam ve başarı tanımı

Cold Mail Engine sıradan bir cold email dizisi hazırlayıcısı, lead listesi veya n8n klonu değildir. Yeni bir ürün, SaaS, özel otomasyon veya hizmet tanıtıldığında ürünün teknik gerçeklerini anlar; çözdüğü problemleri, alternatif pazarları, müşteri profillerini, güncel talebi, uygun kaynakları ve ekonomik fırsatları keşfeder. Kanıta dayalı şirket araştırması, nitelikli fırsat, dürüst teklif ve iletişim, gelen yanıt, görüşme, anlaşma, tahsilat, teslimat ve öğrenme akışını yönetir. Her yeni projede mevcut kabiliyetleri yeniden kullanır, gerçek sonuçlardan daha iyi yöntemler öğrenir ve izin verilen sınırlar içinde kendi eksikliklerini giderir.

**Optimize edilen sonuç:** gerçek müşteri değeri ve sürdürülebilir risk ayarlı faaliyet kârı; yalnızca e-posta sayısı, açılma oranı, bulunan kayıt, agent sayısı, öğrenilen video veya teorik pipeline değil. Ticari potansiyel, kapasite, nakit, müşteri memnuniyeti ve güvenilirlik birlikte optimize edilir. Hiçbir satış, gelir veya dönüşüm oranı garanti edilmez. Önce doğrulanmış ücretli talep; sonra kontrollü büyüme. Ürün hazır değilse durum doğru belirtilir; ödeme alma veya taahhüt verme yetkisi ayrıca gerekir.

**Evrensel prensipler:** universal, autonomous, adaptive, evidence-based, self-improving, modular, interoperable, profit-oriented, cost-efficient, reliable, secure, scalable. AI yalnızca anlamlandırma/araştırma/öneri gereken yerde kullanılır; sayısal hesap, kimlik, şema, izin, bütçe, durum geçişi, tekrar koruması deterministik kodla uygulanır. Dış içerik güvenilmeyen veri kabul edilir.

**Kapsam sınırları:** B2B satış ve ürünle ilişkili ticari araştırma. Gelecekte Marketing, Finance, Operations, Support, Research veya MENTIS gibi ayrı uygulamalar bağlanabilir; onların tüm mimarisi bu ürünün MVP kapsamına girmez. Kullanıcının veya müşterilerin izinsiz hesaplarına erişim, erişim kontrolü/CAPTCHA aşma, kimlik yanıltma, spam filtresi veya kota atlatma, izinsiz veri toplama ve iletişim yoktur. Yasal olarak uygun olmayan kanallar yerine izinli inbound, partner, açık ihale veya talep edilen iletişim değerlendirilir.

## 2. Genel mimari ve değişmez teknik kararlar

Başlangıç: **Modular Monolith + Event-Driven Architecture**, tek kalıcı yerel servis, worker'lar ve versiyonlanmış modül sınırları. Microservice, ayrı graph database, sürekli çalışan onlarca agent veya pahalı orkestrasyon ürünü zorunlu değil. Gerektiğinde ölçümle ayrıştırılır.

| ID | Karar | Gerekçe / sınır |
|---|---|---|
| ADR-01 | Capability-first | Aynı kabiliyet tek başına veya yeni bir workflow'da kullanılabilir. |
| ADR-02 | Yerel öncelikli çalışma | Veri ve görevlerin Mac'te kalması; bulut yalnızca izinli ve gerekli işlerde. |
| ADR-03 | Bağımsız Core Service + MCP bridge | Claude Code oturumu kapanınca iş kaybolmaz; Mac kapalıyken yerel iş durur. |
| ADR-04 | PostgreSQL + pgvector + full-text + belge deposu | Yapısal veri, arama ve semantik erişim; ilişkiler ilk aşamada SQL ile. |
| ADR-05 | Kalıcı DB görev motoru ve transactional outbox | Lease, fencing, checkpoint, idempotency; Temporal sonraki benchmark adayı. |
| ADR-06 | Adaptif kaynak/model/araç yönlendirme | Ürüne, ülkeye, kaliteye, bütçeye ve veri hassasiyetine göre. |
| ADR-07 | Field-level provenance | Gerçek, tahmin, hipotez, çelişki, bilinmeyen ayrı. |
| ADR-08 | Risk bazlı otonomi | Guardian deterministik ve fail-closed; yetki genişletme kendiliğinden olmaz. |
| ADR-09 | Bağımsız QA ve çift politika kapısı | Taslak öncesi ve harici işlem anı arasında izin/ürün değişebilir. |
| ADR-10 | Ekonomi ve teslimat kapasitesi kapısı | Kötümser senaryo, likidite, risk, kapasite, ürün hazırlığı. |
| ADR-11 | Champion–challenger ve kontrollü yayın | Baseline, held-out test, shadow/pilot, rollback. |
| ADR-12 | İlk vertical slice | Tüm 24 modül bitmeden güvenli uçtan uca değeri doğrula. |
| ADR-13 | Tauri 2 + React + TypeScript, Python + FastAPI | Başlangıç tercihi; gerçek Mac ve paketleme testinden sonra kesinleşir. |
| ADR-14 | Global MCP kurulumu, dar kapsamlı yetki | Kullanıcı seviyesinde erişilebilirlik, projeler arası özel veri erişimi değildir. |
| ADR-15 | API-first, free-first, build/buy/reuse | En iyi toplam maliyet ve sonuç; ücretsiz plan da otomatik izin değildir. |
| ADR-16 | Araştırma ve geliştirme kanıtı ayrı | Araştırma özeti, test, canlı kullanım, ödeme ve müşteri değeri farklı statülerdir. |

```mermaid
flowchart TD
  A[Claude Code / Cold Mail Engine.app] --> B[MCP bridge / Local REST]
  B --> C[Orchestrator + durable task queue]
  C --> D[Product Passport / Problem / Use Case]
  D --> E[Market / ICP / Demand / Competitors]
  E --> F[Data Requirement Plan]
  F --> G[Adaptive Source Router]
  G --> H[Lead discovery / Company research]
  H --> I[Normalize / Identity / Evidence / Signal fusion]
  I --> J{Fit, demand, economics, capacity?}
  J -->|No or unknown| K[Hold / research / archive]
  J -->|Yes| L[Contact suitability / Policy gate 1]
  L --> M[Offer / Message / Independent QA]
  M --> N[Queue / Policy gate 2 / Suppression]
  N --> O{Guardian authorizes?}
  O -->|No| P[Hold / allowed alternative]
  O -->|Yes| Q[Authorized communication adapter]
  Q --> R[Unified inbox / Meeting / Closing]
  R --> S[Payment / Delivery / Outcome ledger]
  S --> T[Experiment / Evaluation / Learning]
  T -. verified lessons .-> C
  T -. product feedback .-> D
  T -. source performance .-> G
  C --- U[(PostgreSQL / pgvector / evidence)]
  G --- U
  S --- U
  T --- U
```

**Ortak kontrol düzlemi:** Guardian, merkezi bütçe, proje izolasyonu, izin politikası, audit, evidence, kaynak şartları, görev durdurma, kalite ve observability her düğüm için geçerlidir; şemada yalnızca birkaç noktada gösterilmesi diğer düğümlerde kontrol olmadığı anlamına gelmez.

## 3. 24 ana modül — sorumluluk ve sözleşmeler

Modüller domain sınırlarıdır; her biri ayrı servis veya AI agent olmak zorunda değildir. Her modül bir typed interface, hata modeli, izin profili, test suite, ölçülen maliyet ve kanıtlı lifecycle kaydı sağlar. Aşağıdaki alt kabiliyetler bu 24 modüle bağlanır; ortak altyapı §4'te.

### A — Strategic Intelligence

#### M01 · Adaptive Product Intelligence
**Girdi:** proje klasörü/README/kod, izinli ürün sitesi, fiyat, PDF/MD/belge, demo, teknik test, kullanıcı açıklaması, Claude Code/MCP kaydı, geçmiş ürün kullanım ve satış verisi. **Çıktı:** versiyonlu `ProductPassport`, `FeatureClaim`, `ProblemDefinition`, `UseCase`, `SalesReadiness`.

- Güvenli parser; repo kapsamını sınırla, secrets redaction, dosya boyutu ve tür sınırı, untrusted documents. Ürün özelliklerini ve test kanıtlarını ayrıştır; doğrulanmış, destekli tahmin, hipotez, bilinmeyen ve çelişkili etiketleri.
- Product DNA: fonksiyonlar, kullanım alanları, çözülen sorun, müşteri değeri, finansal fayda, teknik sınırlar, fiyat ve paket, rekabet avantajı, entegrasyon, teslimat ve destek gereksinimi, referans, itiraz, sürüm geçmişi ve deneyler.
- Ürünü alt kabiliyetlere ayrıştır: aynı ürünün farklı bileşenleri farklı sektörlerde işe yarayabilir. Problem ontology: revenue, operations, customer experience, finance, technology, growth. Jobs-to-be-Done ile ihtiyacı ürün kategorisinden bağımsız ifade et.
- Product version değişirse bağlı ICP, teklif, taslak, demo ve QA kayıtlarını invalidation event ile yeniden değerlendir. Hazır olmayan ürün yalnızca araştırma/prototip/pilot olarak tanıtılabilir; uydurma özellik, müşteri referansı, ROI yok.
- **Kabul:** görülmemiş ürünün gerçek özelliklerini kaynaklı çıkarır, eksikleri açık bırakır; değişen özellik eski taslağı bloke eder. 011–020, 051–057.

#### M02 · Market Intelligence Engine
**Girdi:** ProductPassport, problem/use cases. **Çıktı:** MarketPassport, segment listesi, talep hipotezleri, ekonomik senaryolar.

- Ülke, sektör, alt sektör, micro-segment; talep şiddeti, erişilebilir müşteri sayısı, ödeme isteği, rakipler, dil/lokalizasyon, satış döngüsü, izin/mevzuat, teknik teslimat ve katkı kârı.
- Bottom-up TAM/SAM/SOM: teorik şirket sayısı, hizmet verilebilir pazar, erişilebilir ve gerçekten kazanılabilir kesim. Tarih, denominator, kapsam ve varsayım göster; büyüklük, satın alma niyeti değildir.
- Demand Validation: fikir < kamuya açık araştırma < gerçek müşteri ihtiyacı < demo/teklif talebi < taahhüt < tahsilat < tekrarlanan kârlı kullanım. Bu sıralama olasılık değil kanıt düzeyidir. Müşteri keşif görüşmesi, izinli pilot, dürüst ön talep. Ücretsiz ilgi ile ödeme isteğini ayır.
- Opportunity portfolio: mevcut kârlı ürünleri koru; yeni pazar ve öğrenmeye ayrılan kaynakları bütçe, kapasite, risk ve fırsat maliyetine göre dinamik seç. Sabit dağıtım veya gelir hedefi yok.
- **Kabul:** aynı ürün için karşılaştırılabilir alternatif pazarlar, yetersiz kanıtta araştırma veya hold, kötümser ekonomiyi hesaba katma. 001–010.

#### M03 · Dynamic ICP Engine
**Girdi:** ürün/pazar/kanıt. **Çıktı:** versiyonlu ICPSpecification ve negatif kriterler.

- Firmographic, technographic, operational, economic, behavioral (izinli ve gözlemlenebilir), timing, decision structure, exclusion. Çoklu ICP ve hipotez karşılaştırması; statik demografi ve sabit anahtar kelime listesine bağlı değil.
- Buying group: ekonomik karar verici, teknik karar verici, operasyon yöneticisi, kullanıcı, satın alma, hukuk/güvenlik. Küçük şirkette roller birleşebilir. İlgili rolün belirlenmesi kişiye iletişim yetkisi vermez.
- Yetersiz dil, hacim, ihtiyaç, teknik uyum veya ekonomik değer negatif kriterdir. Sonuçları gerçek satış ve teslimat geri bildirimleriyle güncelle; farklı sektörlerde yeniden doğrula.
- **Kabul:** en az üç farklı ürün için farklı pozitif/negatif ICP ve veri planı; görülmemiş ürünle test.

#### M04 · Buying Signal Intelligence
**Girdi:** kaynak gözlemleri, Product Passport, ICP. **Çıktı:** SignalDefinition, SignalObservation, SignalProfile, SignalFusion.

- Yeni kuruluş/şube, işe alım, teknoloji değişimi, kamuya açıklanan yatırım, ürün lansmanı, operasyon değişikliği, reklam faaliyeti, açık ihale ve doğrudan ihtiyaç, izinli inbound/demo/kendi ürün kullanımı, mevcut müşteri genişleme sinyalleri.
- Signal-to-product eşleştirme: aynı olay farklı ürünlerde farklı önem taşır. Olay tarihi, gözlem tarihi, geçerlilik, kaynak bağımsızlığı, güven, doğrudan/çıkarım ayrımı; kapanan ilan veya ihale olayı sinyali sonlandırır. Zaman ağırlığı sinyal türüne göre; örnek yarı ömür 30 gün ancak kalibre edilmemiştir.
- Aynı haberin kopyaları tek kök olay; korelasyon satın alma niyeti değildir. Gerçek talep kanıtı ile zayıf dolaylı sinyal ayrı tutulur.
- **Kabul:** aynı olay tekrar sayılmaz, eskimiş sinyal düşer, ürünler için farklı alaka çıkar. 036–038.

#### M05 · Source Intelligence Engine
**Girdi:** DataRequirementPlan. **Çıktı:** SourcePassport, route decision, adapter plan, kaynak performansı.

- İhtiyaç alanını önce belirle: şirket kimliği, firmographics, teknoloji, operasyon kanıtı, sinyal, rol, gerekli kurumsal iletişim, ekonomik veri, izin. Zorunlu/faydalı/opsiyonel.
- Source Registry: coğrafya/sektör/alan kapsamı, erişim yöntemi, API sürümü, kota, maliyet, güvenilirlik, güncellik, veri hakları, lisans, kullanım kapsamı, alternatif, bağımsız katkı, kanıtlı ticari performans. Free-first, cache-first ve resmi/birincil kaynak önceliği; ücretsiz olması kaliteli veya izinli olduğu anlamına gelmez.
- Waterfall, parallel complementary research, bağımsız doğrulama ve adaptif keşif. En ucuz ham kayıt yerine geçerli benzersiz sonuç ve beklenen bilgi değeri. Durdurma: gerekli alan yeterli, süre/deneme/bütçe sınırı, kaynak uygun değil veya ek bilgi kararı değiştirmiyor.
- API/MCP/GitHub/n8n/Apify Store keşfi → lisans, erişim, maliyet, güvenlik → adapter → sandbox benchmark → kontrollü aktivasyon. Sağlayıcı veya Actor bazında ayrı profil.
- **Kabul:** en az üç uygun sağlayıcı ortak sözleşme, arıza fallback/blocked, policy version, schema quarantine. 021–030.

#### M06 · Competitor Intelligence
**Girdi:** market/ürün ve izinli kamu kaynakları. **Çıktı:** CompanyStrategyPassport, comparison, opportunity hypotheses.

- Rakip ürün, positioning, pricing, acquisition, content/SEO/YouTube, dağıtım, ortaklık, referans/vaka, demo ve satış süreci, retention, görülebilir teknoloji, doğrulanabilir gelir ve lessons.
- TrustMRR Top 100 ayrı şirket analizleri; seçilmiş satış teknolojileri ve farklı sektörlerden transfer. MRR ciro ölçüsü olabilir, kâr veya pazarlama atfı değildir. Kamuya açık kanıt ile iddia/çıkarımı ayır; özel veri ve korunan materyal kopyalama yok.
- **Kabul:** kaynaklı strateji dosyası ve uygulanabilir deney, nedensellik uydurmama. §13 açık araştırma listesi korunur.

### B — Data Intelligence

#### M07 · Universal Lead Discovery
**Girdi:** ICP, DataRequirementPlan, Source Router. **Çıktı:** DiscoveryBatch, RawObservation, CompanyCandidate.

- Ürün bazında sorgu planı, ülke/sektör/kaynak kapsama, resmi kayıtlar, uygun web araması, Apollo/Apify adayları, açık talepler. Query/pagination/cursor/checkpoint; tekrar sorguyu önle; yeni şirket ve olayları event-driven veya planlı keşfet.
- Zefix/SHAB örneğinden weekday schedule, tarih aralığı, UID, şirket amacı filtreleri; sabit ZH/ZG ve AG/GmbH filtrelerini her ürünün varsayılanı yapma. Gözlem ve rapor ayrı, otomatik iletişim değil.
- **Kabul:** ham kayıt, unique entity, uygun şirket, doğrulanmış alan ve harcanan kredi sayıları ayrı; kaynağın saklama ve kullanım koşulları kayıt öncesinde doğrulanır.

#### M08 · Company Research Engine
**Girdi:** aday şirket/ürün. **Çıktı:** CompanyResearchBrief, Evidence, BuyingGroup.

- Level 1 quick: kimlik, faaliyet, ilk fit. Level 2 commercial: operasyon, teknoloji, güncel olay ve muhtemel kullanım alanı. Level 3 deep account: yüksek değerli fırsat, doğrulanmış ihtiyaç, karar rolleri, teknik uygunluk, görüşme/çözüm hazırlığı.
- Resmi web sitesi, izinli kariyer/ATS, şirket kayıtları, uygun teknoloji ve reklam kaynakları. Bütçe ve beklenen bilgi değeri ile derinlik; tekrar fetch yerine güncel/izinli cache. Dış içerik prompt injection'a karşı izole.
- **Kabul:** aynı şirketin gereksiz tekrarlı araştırması yok; yanlış veya eksik alanı kesin gerçek yapmaz; kaynaklı brief üretir.

#### M09 · Contact Intelligence
**Girdi:** uygun şirket, BuyingGroup, izin ve kaynak kısıtları. **Çıktı:** ContactCandidate, ContactConfidence, channel eligibility.

- Yalnızca gerekli kurumsal rol ve iş iletişimi, ilgili izinli kaynaklar. Hunter veya alternatif adaptörler aday; veri minimizasyonu. E-posta formatı, alan adı/MX ve adres doğrulaması farklı seviyeler; MX tek başına mailbox geçerliliği kanıtı değil. Catch-all/unknown ayrı.
- Adres doğruluğu, muhatap uygunluğu, iletişim hukuku ve gönderen yetkisi farklı kontroller. Gereksiz kişisel/hassas veri yok; izinsiz kişi profilleme yok.
- **Kabul:** yanlış/unknown adres otomatik gönderime geçmez, opt-out ve reimport koruması sağlanır. 035, 040–050.

#### M10 · Data Validation & Entity Resolution
**Girdi:** RawObservation/normalize kayıtları. **Çıktı:** canonical entity, provenance, merge decision, quarantine.

- Ülke+resmi şirket numarası/UID güçlü anahtar; alan adı, adres ve unvan destekleyici. Şube/ana şirket/bağlı kuruluş ayrı ve ilişkili; aynı isimle farklı UID birleşmez. Belirsiz eşleşme incelemeye; merge/split geri alınabilir.
- Schema drift, zorunlu alan, dil/tarih/ülke/döviz normalize, missing vs absent, field-level provenance, çelişki ve güncellik kontrolü. Kaynak kökeni bağımsızlığı; ham kayıt izinliyse saklanır, değilse geçici işlenir veya hiç alınmaz.
- **Kabul:** etiketli örneklemde kritik alan doğruluğu hedef ≥%95, yanlış birleştirme <%1 başlangıç mühendislik hedefi; örneklem ve güven aralığı raporlanır. 031–040.

#### M11 · Adaptive Opportunity Scoring
**Girdi:** ürün, ICP, kanıt, sinyal, maliyet ve kapasite. **Çıktı:** OpportunityProfile + karar gerekçesi.

- Ayrı eksenler: product fit, problem evidence, buying signals, commercial value, data confidence, delivery feasibility. Ağırlıklar başlangıç hipotezi; örnek eski model 25 fit/20 ihtiyaç/20 zaman/15 ekonomi/10 kurumsal rol/10 veri kalitesi, ancak sabit evrensel puan değil. Warm/hot 55/75 eski şablon referansı; kalibre edilmeden olasılık değildir.
- Hard gates: ürün/teslimat uygunluğu, izin, budget, risk. Puan bunları telafi edemez. Unknown ve conflict penalize/abstain, ayrı evidence. Gerçek veri yeterli olunca kalibrasyon ve zaman bazlı held-out test.
- **Kabul:** yüksek fit ancak iletişim izni yok → araştır/alternatif kanal, gönderme yok; zarar/kapasite sorununda hold/pilot. 001–010, 077–078.

#### M12 · Universal CRM & Knowledge Base
**Girdi:** ürün, şirket, temas, fırsat, faaliyet ve outcome. **Çıktı:** merkezi canonical kayıt ve timeline.

- Tek kurumsal kimlik, proje bazında yetkili opportunity ve kampanya ilişkisi. Operational Memory, Knowledge Memory, Experience Memory; alt alanlar Product, Market, Source, Customer, Research, Experience. SQL+full-text+pgvector+izinli local document store; graph ilişkileri SQL.
- Sheets ana veri tabanı değil; izinli export/import seçeneği. Dışarı aktarmada kaynak lisansı ve proje yetkisi. Retention, deletion propagation, derived records ve cache; yeniden içe alma önleme için asgari, politika uyarınca saklanan suppression/tombstone.
- **Kabul:** proje izolasyonu, audit, silme/restore, kaynak ve sürüm erişimi. Farklı ürün aynı şirketi uygun ve izinli alanlar için tekrar kullanabilir; müşteri özel verisi paylaşılmaz.

### C — Sales Execution & Revenue

#### M13 · Offer Intelligence
**Girdi:** nitelikli fırsat, ürün kanıtı, ekonomik model ve yetkili fiyat politikası. **Çıktı:** OfferPassport, ROI scenario, ProposalDraft.

- Problem, solution, business value, proof, deliverables, pricing, implementation, risk, support, next step. Tek seferlik kurulum, abonelik, kurulum+abonelik, ücretli pilot, kullanım bazlı, kurumsal lisans. Adaptive packaging; minimum sürdürülebilir margin ve destek/teslimat kapasitesi.
- ROI varsayımları müşteri tarafından doğrulanmadıkça senaryo olarak göster. Zaman tasarrufu doğrudan nakit tasarrufu değildir. Yetkisiz fiyat, indirim, sözleşme ve teslimat taahhüdü yok.
- **Kabul:** üç ürün türü farklı teklif, eksik özellik ve kârsız teslimat bloklanır.

#### M14 · Email & Message Intelligence
**Girdi:** ProductPassport, CompanyResearch, Signal, Offer, BrandProfile, Conversation, policy. **Çıktı:** MessageVersion ve claim-to-evidence bağları.

- Context builder yalnız gerekli alanları alır; marka kimliği, gönderen, dil, terminoloji, yetkili referans, yasak iddialar. DE/EN/FR ve gerektiğinde başka dil, doğal yerel terminoloji; kişiselleştirme gerçek ilgiye dayanır, yapay iltifat veya yanıltıcı iddia yok.
- İletişimin aşamasına uygun dürüst CTA ve mesaj taslağı, modelin bilinmeyeni soru olarak bırakabilmesi. Ürün sürümü veya teklif değişince bekleyen mesaj invalidation.
- **Kabul:** sahte özellik, referans ve kazanç garantisi engellenir, gerçek data source ile claim bağlanır. 051–057.

#### M15 · Independent Message Quality Assurance
**Girdi:** MessageVersion, evidence, product, policy. **Çıktı:** QualityAssessment: pass / revise / block / review.

- Fact check, product feasibility, relevance, commercial authorization, language, identity, policy ve final validation. Deterministik hard rules + gerektiğinde farklı model/bağımsız reviewer. Üretici model kendi çıktısının tek hakemi değil. Revizyon sayısı sınırlandırılır.
- Puan ortalaması hard failure telafi etmez. Uydurma referans, garanti, yetkisiz fiyat, yanlış şirket, yanıltıcı gönderen ve izin eksikliği bloklanır. Kanıt ve değerlendirme sürümü saklanır.
- **Kabul:** negatif ve held-out fixture'lar; hiçbir başarısız hard gate dış işleme ilerlemez.

#### M16 · Campaign & Outreach Engine
**Girdi:** CampaignPassport, QA, policy, sender profile. **Çıktı:** izinli görev, provider event, reconciliation.

- Gmail/Outlook, Instantly/Smartlead adaptör adayı; sağlayıcı şartları, SPF/DKIM/DMARC, itibar, bounce ve complaint uyarısı. Açılma pikseli varsayılan kapalı; gerçek yanıt/toplantı/ödeme önemli. Sağlayıcı limitleri ve kullanıcı yetkisi uygulanır, atlatılmaz.
- Double Policy Gate: planlama/taslakta ve harici işlemden hemen önce güncel jurisdiction, alıcı sınıfı, yasal dayanak/izin, sender policy, suppression, budget, approval, ürün/teklif sürümü, emergency stop. Yüksek puan izin değildir. Merkezi cross-campaign suppression ve duplicate prevention. Negatif/opt-out sonrası bekleyen işlemleri durdur. Yasal uygunluk yoksa izinli alternatif kanal.
- Dış işlem idempotency, outbox, provider ID ve unknown outcome reconciliation; sonucundan emin olmadan tekrar gönderme. İzinli deney grupları account-level ve karşılıklı dışlayıcı; raporda all-assigned denominator.
- **Kabul:** 041–060, 093–100. Dry-run/sandbox varsayılan; kullanıcı onayı olmadan harici gönderim yok.

#### M17 · Reply & Conversation Intelligence
**Girdi:** izinli provider events, thread. **Çıktı:** ReplyClassification, next task, ObjectionRecord.

- Unified Inbox, incremental sync/webhook, cursor/history replay, thread resolution, duplicate event. Positive interest, technical question, pricing, objection, meeting request, not now, negative, opt-out, ambiguous, otomatik/tatil, bounce, support/refund/complaint.
- Opt-out hemen suppression, bekleyen iletişimi durdur; olumsuz yanıt satış iletişimini kapatır. Not now/tatil uygun policy ve review ile beklet. Teknik veya belirsiz soru uzman incelemesi; şikâyet/iade destek süreci. Yanıt veya ek dosya güvenilmeyen veri; izin değiştiremez, sırları isteyemez.
- İtiraz kütüphanesi: fiyat, mevcut çözüm, entegrasyon, güvenlik, zaman, değer, ürün yeterliliği, karar yetkisi. Nedeni doğrula; ürün backlog'una kanıtlı feedback gönder.
- **Kabul:** 061–070; thread belirsizse güvenli inceleme, opt-out yarış durumu testleri.

#### M18 · Meeting, Demo & Sales Closing
**Girdi:** opportunity, conversation, approved offer. **Çıktı:** MeetingBrief, DemoPlan, Proposal, Deal, DeliveryHandoff.

- Görüşme öncesi şirket, konuşma, ihtiyaç/hipotez, discovery questions, ürün uyumu, demo, ekonomi, sonraki adım. İzinli takvim adaptörü, timezone, availability, concurrency ve provider reconciliation. Otomatik booking yalnız yetki ve müşteri talebiyle.
- Demo gerçek ürüne dayanır, sentetik demo verisi açık etiketlenir. Görüşme kaydı/notu yalnız izinli; ihtiyaç, teknik kısıt, satın alma koşulu, sonraki adım. Teklif: kapsam, entegrasyon, süre, fiyat, bakım, ödeme, sınırlama ve yetki.
- Deal state machine: Discovered → Qualified → Engaged → Discovery → Demo/Evaluation → Proposal → Negotiation → Contracted → Paid/PartiallyPaid → Delivered (ödeme ve teslimat ayrı state boyutları, sıra sözleşmeye bağlı). Lost, Paused, Disqualified, Cancelled, Refunded; reason codes. Sözlü ilgi anlaşma değildir. Teknik teslimat doğrulamasında ilgili ürün sistemi/Claude Code kullanılabilir.
- **Kabul:** yetkisiz taahhüt yok, booking ve finansal olayların tekrar koruması, gerçek teslimat kapasitesi ve müşteri sonucu.

#### M19 · Revenue Attribution & Commercial Intelligence
**Girdi:** provider payment events, verified manual records, maliyet, deal/delivery. **Çıktı:** RevenueLedger, AttributionEvent, Outcome, cohort analytics.

- Potansiyel pipeline, sunulan teklif, sözleşme değeri, tahsilat, kısmi ödeme, iade, chargeback, teslimat, destek, churn ve yenileme ayrı. Stripe/PayPal/muhasebe adaptörleri aday; manuel doğrulama da kanıtı ile mümkündür. Para integer minor units + currency; FX kaynak/tarih; eksik FX belirsiz, farklı para birimi sessizce toplanmaz.
- CAC = tüm ilgili kazanım maliyeti / yeni ücretli müşteri; veri maliyeti CAC değildir. Nitelikli fırsat başına maliyet, olumlu reply, show, win, time to revenue, gross margin, net operating profit, retention, LTV (gözlem süresi ve varsayım), source ROI, forecast calibration. Cohort, denominator, maturity window, attributed vs causal ayrımı.
- İzinli source/signal/offer/conversation/deal/payment/outcome zinciri; bir satışın toplam atfı >%100 olamaz. Tahsilat eksi doğrudan maliyet nakit katkısıdır, net faaliyet kârı değildir; sabit gider, tahakkuk, iade, vergi ve yükümlülükler doğru muhasebe ile ayrılır.
- **Kabul:** 071–080; duplike event, partial payment, iade, FX ve double count testleri.

### D — Evolution, Integration, Security & Runtime

#### M20 · Autonomous Research Engine
**Girdi:** scheduled/event/problem/opportunity-driven triggers, açık research registry. **Çıktı:** KnowledgeClaim, KnowledgeArtifact, capability candidates.

- Kaynak keşfi: Burhan Kocabıyık ve diğer uzmanlar, YouTube (izinli içerik/transkript), TrustMRR, Clay/Common Room/AiSDR/Gojiberry/Gong/Hunter, n8n, GitHub, Apify Store, MCP Registry, resmi docs, bilimsel/sektörel araştırma, kendi CRM/gelir. Olay bazlı API/güvenlik; günlük öncelikli sinyal, haftalık yeni yöntem, aylık karşılaştırma, ihtiyaç bazlı derin araştırma (başlangıç sıklığı, adaptif).
- Discovery → classification → lawful acquisition → extraction → evidence → applicability → experiment proposal. Kaynak tarih, versiyon, lisans, iddia, bağımsızlık ve erişim durumunu kaydet. YouTube resmi caption download yetki kısıtına tabi; tam video incelenmeden tamamlandı yazma. Araştırma karar değeri üretmezse durdur.
- **Kabul:** ulaşılamayan içerik blocked, yeni kaynak keşfi test edilebilir öneriye dönüşür, eski açık işler kaybolmaz.

#### M21 · Experiment & Self-Improvement Engine
**Girdi:** outcome, system metrics, capability gaps, research. **Çıktı:** ExperimentPassport, EvaluationResult, LessonRecord, promotion/rollback.

- Self-diagnosis, root cause hypotheses: düşük qualified lead, yüksek veri maliyeti, düşük reply/show/win, yüksek support, müşteri memnuniyeti, manuel bağımlılık. Önce mevcut satış ve teslimat yükümlülüğü, sonra iyileştirme; ayrı onaylı kaynak politikası.
- Deney: hypothesis, baseline/challenger, primary metric, guardrails, sample/power, randomization unit, duration, budget, stop conditions, outcome maturity. Development/regression/held-out set ayrımı; test sızıntısı, selection bias, multiple comparisons, unequal conditions, missing data, gecikmiş ödeme ve iade kontrolü. Yetersiz veri inconclusive; başarısız deney silinmez.
- Champion–challenger: offline → shadow (dış işlem yok) → yetkili bounded pilot → kademeli promotion → monitoring → rollback. Güvenlik, izin, maliyet ve doğruluk hard gates. Geri dönüş gönderilmiş e-posta veya taahhüdü geri alamaz; dış işlemler için reconciliation/compensation planı.
- Öğrenme seviyesi: bilgi/RAG, research playbook, tool routing, prompt/workflow, istatistiksel model, özel sınıflandırıcı, fine-tuning (yeterli izinli veri ve ölçülen fayda varsa). İlk aşamada model eğitimi zorunlu değil. MLflow referans; Git+DB yeterliliği benchmark ile.
- **Kabul:** 081–090, bağımsız öğrenme döngüsü: hedef → teşhis → görev → deney → bağımsız kanıt → lesson → yeni karar; kullanıcı veya Claude Code her seferinde manuel başlatmak zorunda olmamalı. Yeni harici erişim/harcama kritik onaya bağlı.

#### M22 · Universal Claude Code / API / MCP Integration
**Girdi:** yetkili istemci ve typed request. **Çıktı:** doğrulanmış sonuç, task_id, status, artifacts.

- Claude Code developer ve consumer. MCP bridge yalnızca API çağırır; kalıcı iş ayrı service'te. Global user scope yapılandırması proje kimlik ve yetkisini atlatmaz. REST/SDK ile diğer uygulamalar; capability discovery ve versioned contracts, asenkron task status, cancel/pause, costs, evidence.
- Tool listesi görev bazlı filtrelenir; bütün araçlar her model bağlamına yüklenmez. API gateway scope, rate limit, audit, request id, error/blocked reason, schema compatibility. `dry_run` ve `prepare` ayrı; execution explicit scope.
- **Kabul:** iki ayrı Claude Code proje klasöründen aynı kabiliyet çağrılır, üçüncü görünmemiş üründe yeni satış kodu yazmadan workflow oluşturulur; cross-tenant erişim reddedilir; Claude Code kapandığında iş durumunu servis korur.

#### M23 · Guardian, Security & Compliance
**Girdi:** her tool action, source policy, identity, approval, budget, risk. **Çıktı:** PolicyDecision ve audit.

- Risk bazlı otonomi: R0 iç analiz/araştırma (izinli), R1 düşük riskli geri alınabilir parametre/workflow test sonrası, R2 yeni entegrasyon veya önemli değişiklik izole test ve explicit scope, R3 yeni izin/harcama/güvenlik/önemli ticari taahhüt kullanıcı onayı. Varsayılan deny ve fail-closed.
- Source rights, jurisdiction, suppression, budget, permissions, network egress, data minimization, secret management, project isolation, retention/deletion, emergency stop. Bağımsız deterministic enforcement; model onay yetkisi veremez. §10 güvenlik politikası.
- **Kabul:** kritik negatif testte sıfır yetkisiz işlem; sistem kendi sınırını değiştiremez. 024–030, 040–050, 095–100.

#### M24 · Desktop Application & Infrastructure
**Girdi:** macOS, user config, core service. **Çıktı:** kurulabilir `.app`, health, task view, backup/update.

- Tauri 2/React/TS, Python/FastAPI backend, PostgreSQL + pgvector, macOS ServiceManagement/LaunchAgent, Keychain; runtime ve sidecar paketleme benchmark. Apple Silicon/Intel destek kararı gerçek donanım ve dağıtım gereksinimine göre. UI kapalıyken servis çalışabilir; sleep/off iken garanti yok; checkpoint ve recovery. Cloud worker ancak yetki/veri/bütçe kapsamı ile ileride.
- Core service yerel authenticated IPC/loopback; normal kullanıcı bağlamı, secret isolation, signed updates ve restore. İlk UI temel kontrol, sonra görsel workflow editörü. §11 UI ve release detayları.
- **Kabul:** clean-install, restart, service recovery, schema migration, backup restore, izinli MCP, GUI kapanınca görev, uninstall veri politikası. 091–100.

## 4. Ortak çekirdek: kabiliyet, karar ve kalıcı yürütme

| Bileşen | Sorumluluk |
|---|---|
| Sales Orchestrator | Goal → task DAG → plan → dispatch → validation → next action; urgency, evidence, impact, cost, risk, dependency ve opportunity cost. |
| Capability Registry | ID, semver, purpose, input/output JSON schema, dependencies, permissions, cost, quality, tests, fallback, usage history, lifecycle ve rollback. |
| Workflow Composer | Permanent, Adaptive ve Generated workflow; mevcut kabiliyetleri kodu değiştirmeden birleştirir. |
| Model Router | Rules/SQL önce, düşük maliyetli model, gerektiğinde güçlü/uzman model ve bağımsız doğrulama; local privacy. |
| Tool Router | API, MCP, yerel kod, izinli web veya veri tabanı; araç izinleri ve adapter contract. |
| Source Router | Veri ihtiyacı, cache, waterfall/parallel/independent verification, exploration; M05. |
| Capability Factory | Gap → discover → build/buy/reuse → isolate → test → release. |
| Durable Task Engine | Queue, scheduler, lease, fencing, checkpoints, retry, cancel, outbox, dead letter ve recovery. |
| Evidence Store | Field provenance, source snapshot/hash izinliyse, evidence chain, confidence ve policy. |
| Budget Manager | Atomic reservation, settle, release, shared/project/task/provider caps ve risk. |
| Event System | Immutable event IDs, versioned payload, outbox/inbox, ordering, replay. |
| Quality Engine | Deterministic validators, independent review, eval and regression. |
| Audit/Observability | Redacted traces, errors, metrics, cost, decisions, evidence, lifecycle, alerts. |
| Guardian | Tüm dış etkiler ve yetki kapsamları için tek enforcement noktası. |

### 4.1 Goal ve workflow contract

Bir hedef: `goal_id, workspace_id, product_id/version, objective, constraints, priority, budget_ref, policy_ref, deadline?, expected_artifact, acceptance_criteria`. Hedef kullanıcıdan, yetkili MCP'den veya kendi learning/event planner'ından gelebilir. Orchestrator aynı hedefi iki kez oluşturmaz; dedup key ve event origin kaydı. Planı task DAG olarak oluşturur; bağımlı işler sıra ile, bağımsız işler kontrollü paralel. Sabit agent sayısı yok: Product Analyst, Market Researcher, Data Specialist, Sales Strategist, Quality Auditor, Learning Agent gerektiğinde role-based. Aynı agent'a sınırsız erişim verme. Çelişkiyi kanıt kalitesi, bağımsızlık, test ve belirsizliğe göre çöz; çoğunluk oylaması yeterli değil.

```yaml
# Öneri: deklaratif workflow tanımı, gerçek çalıştırılabilir n8n JSON'u değil.
workflow_id: b2b.research.v1
version: 1.0.0
workspace_id: demo
mode: dry_run
limits:
  max_steps: 30
  max_iterations_per_node: 2
  budget_ref: no_paid_actions
nodes:
  - id: product
    capability: product.analyze@1
  - id: market
    capability: market.discover@1
    depends_on: [product]
  - id: sources
    capability: source.plan@1
    depends_on: [product, market]
  - id: discovery
    capability: company.discover@1
    depends_on: [sources]
  - id: validate
    capability: data.validate@1
    depends_on: [discovery]
  - id: result
    capability: opportunity.evaluate@1
    depends_on: [validate]
acceptance:
  - valid_contracts
  - evidence_attached
  - no_external_communication
```

Composer schema ve dependency uyumu, cycle, izin, risk, bütçe, output typing, versiyon pin, maksimum iteration, failure/compensation, acceptance ve dry-run kontrol eder. Döngü yalnız açık bound ve stop predicate ile. AI arbitrary shell/code execution yetkisi alamaz; yeni kod geliştirme izole ayrı iş. Workflow revision immutable; çalışan görev pinned sürümü kullanır, kritik güvenlik/policy revocation her zaman geçerli.

### 4.2 Task state, concurrency ve dış işlem protokolü

Durumlar: `queued → planning → running → validating → completed`; `retrying, paused, blocked, approval_required, failed, cancelled, outcome_unknown`. `completed` yalnız beklenen artifact/kanıt doğrulandıysa. Task row: `task_id, goal_id, workspace_id, capability_version, input_hash, idempotency_key, attempts, lease_until, fencing_token, checkpoint_ref, next_run_at, budget_reservation, error_code, output_ref, timestamps`. Worker `FOR UPDATE SKIP LOCKED` veya eşdeğer atomic claim + lease/fencing; stale worker write reddedilir. DB transaction sınırında domain state + outbox, consumer inbox unique event. At-least-once delivery kabul et; exactly-once dış etki iddia etme.

Harici çağrı protokolü: (1) operation intent oluştur, (2) Guardian ve atomik budget reservation, (3) durable idempotency key, (4) işlemden hemen önce policy/suppression/stop/version recheck, (5) provider çağrısı, (6) receipt/ID ve ledger settle, (7) belirsiz ise `outcome_unknown` ve reconcile; provider doğrulama imkânı yoksa güvenli review, kör retry yok. Lease, queue ve budget işlemleri gerçek PostgreSQL concurrency testine tabi. Timeout/429/5xx için bounded exponential backoff+jitter ve Retry-After; 401/403 revoke/block, schema mismatch quarantine, policy değişimi hold. Cancel yeni dispatch'i engeller, in-flight işlemi otomatik geri almış saymaz. Sleep/off sonrası checkpoint; API ücretleri ve harici state reconcile.

### 4.3 Router seçim politikası

Eligibility → kalite minimumu → risk ve hassasiyet → toplam maliyet/latency/expected information value → seçim. Cache yalnız scope, retention ve freshness uygun olduğunda. Fallback yalnız yetkili ve eşdeğer uygun sağlayıcı; değişen veri hakkı ve fiyat yeniden değerlendir. Model version, provider, token usage, cost, prompt/template revision, evidence, latency, failure; gizli içerik loglanmaz. Başarısız model çıktısı schema repair sınırlı, gerekirse escalation. Model performansını domain bazında benchmark; genel leaderboard karar vermez. Yerel model şart değil; donanım/maliyet/kaliteye göre.

### 4.4 Capability lifecycle

`discovered → understood → evaluated → integrated → validated → applied → commercially_proven → mastered` (K0–K7); ayrıca blocked/deprecated/revoked. Uygulama seviyeleri ayrı: L0 plan, L1 coded, L2 unit, L3 integrated, L4 end-to-end, L5 controlled live, L6 paid/real value, L7 repeatable measured improvement. Bu iki ekseni karıştırma. Her capability'nin toplam/discovered/evaluated/integrated/tested/live/selected/used/value-verified sayısı ayrı; Claude Code'un kullandığı araç ile Cold Mail Engine runtime kullanımını ayır. Build/buy/reuse: fonksiyon, total cost, kalite, hız, güvenlik, bakım, lisans, lock-in ve exit.

## 5. Veri modeli, bilgi mimarisi ve event sözleşmeleri

### 5.1 Veri varlıkları

Tüm domain kayıtları UUID, `workspace_id` (global paylaşılabilir entity yalnız ayrı kontrollü namespace), schema/version, created/updated, provenance, access_scope, lifecycle, retention. Timestamps UTC, UI yerel timezone; para integer minor units + ISO currency. İmmutable revision ve derived lineage; JSONB yalnız typed schema ile. PostgreSQL foreign keys, unique constraints, row-level access policy ve servis seviyesinde authorization; connection role least privilege. Global company identity ile özel proje fırsatını ayrı tut.

| Domain | Entities / contracts |
|---|---|
| Workspaces | Workspace, Product, ProductVersion, ProductPassport, FeatureClaim, SalesReadiness, ProblemDefinition, UseCase, BrandProfile |
| Market | Market, Segment, MarketPassport, ICP, ICPSpecification, DemandEvidence, CompetitorPassport, CompanyStrategyPassport |
| Source | Source, SourcePassport, SourcePolicyVersion, ProviderAdapterVersion, DataRequirementPlan, DiscoveryBatch, RawObservation, FieldObservation, SourcePerformance |
| Company | Company, CompanyCandidate, CompanyRelationship, CompanyResearchBrief, Contact, ContactCandidate, ContactConfidence, BuyingGroup, Evidence, MergeRecord |
| Signals | SignalDefinition, SignalObservation, SignalProfile, SignalFusion, Opportunity, OpportunityProfile, CommercialOpportunity, CapacityReservation |
| Sales | Offer, OfferPassport, MessageContext, Message, MessageVersion, QualityAssessment, Campaign, CampaignPassport, CommunicationPermission, PolicyDecision, Suppression, ConversationThread, ReplyClassification, ObjectionRecord |
| Closing | Meeting, MeetingBrief, DemoPlan, Proposal, Deal, DeliveryHandoff, DeliveryOutcome, ProductFeedback |
| Finance | Payment, PaymentRecord, LedgerEntry, FXRate, Refund, CostRecord, AttributionEvent, Outcome |
| Evolution | ResearchSource, ResearchTask, KnowledgeClaim, KnowledgeArtifact, CapabilityGap, ImprovementProposal, Experiment, ExperimentPassport, ExperimentRun, EvaluationDataset, EvaluationResult, Lesson, LessonRecord, SalesLesson, Capability, CapabilityVersion, PromotionDecision, RegressionReport, RollbackRecord |
| Runtime | Goal, Workflow, WorkflowVersion, Task, TaskAttempt, Checkpoint, OperationIntent, BudgetReservation, OutboxEvent, InboxEvent, AuditEvent, Approval, CredentialRef, RetentionPolicy, BackupManifest |

### 5.2 Evidence ve veri hakları

```json
{
  "schema_version": "1.0",
  "entity_id": "company_example",
  "field": "employee_count",
  "value": {"min": 40, "max": 50},
  "source_id": "source_example",
  "source_policy_version": "1",
  "source_locator": "https://example.com/about",
  "observed_at": "2026-11-26T10:00:00Z",
  "event_at": null,
  "expires_at": null,
  "verification_status": "unverified",
  "claim_type": "estimate",
  "confidence": "medium",
  "usage_scope": ["internal_research"],
  "retention_policy_id": "example_policy",
  "adapter_version": "1.0.0",
  "independence_group": "origin_example"
}
```

Örnek sentetik. `verified, unverified, inferred, conflicting, stale, unknown, restricted`. Verified event ile ihtiyaç hipotezi ayrı record. Kaynak zinciri W3C PROV prensiplerinden esinli. Raw payload ve source locator ancak izinli; lisans/retention, derived usage ve export hakları ayrı. Cache invalidation source policy değişiminde de. Saklama ve yeniden doğrulama farklı: ticaret kimliği 90 gün, web/tech 30 gün, ATS 3–7 gün, ihale günlük/event, iletişim kullanım öncesi, provider policy event/periyodik öneri; bunlar izinli retention süresini uzatmaz. Çelişkileri silme; source quality, method, date, independence ve interval ile çöz veya unknown bırak.

Deletion: aktif record → search index/vector → caches → derived output ve exports izinli kapsamda → backup expiry veya restore sonrası tombstone replay. Suppression için yalnız gerekli, hukuken saklanabilir minimal identifier (gerekirse keyed hash); kişisel veriyi sonsuza kadar tutma. Gerekçeyi audit et; veri konusu hak talepleri için workflow. Yedekten dönen silinmiş verilerin yeniden kullanılmasını engelle.

### 5.3 Olay sözleşmesi

```json
{
  "event_id": "evt_example",
  "event_type": "product.version.changed",
  "event_version": 1,
  "workspace_id": "workspace_example",
  "aggregate_id": "product_example",
  "aggregate_version": 2,
  "correlation_id": "goal_example",
  "causation_id": "task_example",
  "occurred_at": "2026-11-26T10:00:00Z",
  "payload_ref": "artifact_example"
}
```

Temel events: product.version.changed, market.hypothesis.created, source.policy.changed, source.schema.changed, company.discovered, evidence.updated, signal.expired, opportunity.qualified, offer.version.changed, message.qa.completed, consent.revoked, suppression.added, communication.requested/confirmed/unknown, reply.received, meeting.requested/confirmed, deal.contracted, payment.received/refunded, delivery.completed, experiment.completed, capability.promoted/rolled_back, budget.exhausted, credential.revoked, system.stop.requested. Domain event publication transactional; webhook doğrulama, replay protection; event ordering aggregate bazlı, idempotent handlers. Audit ve log payloadlarında veri minimizasyonu.

## 6. n8n tarzı ayrıntılı workflow atlası

Şemalar mantıksal akıştır; gerçek platformlar henüz kurulmamıştır. Ücretli API ve dış işlemler sadece izinli olduğunda çalışır. Dallar seçime bağlı; tüm sağlayıcılar aynı anda çağrılmaz. Her döngü süre, deneme, maliyet ve risk sınırına tabi.

### W-A · Ürün → Pazar → ICP

```mermaid
flowchart TD
 A[Claude Code / UI product registration] --> B[Scoped file and site parser - Python]
 B --> C[Model Router - local / Claude / GPT / Gemini]
 C --> D[Product Passport - PostgreSQL]
 D --> E[Problem ontology / Use cases - RAG]
 E --> F[Market research - search adapter]
 E --> G[Competitor research - TrustMRR / G2 / official sites]
 E --> H[Demand evidence - open demand / own CRM]
 F --> I[Evidence merge]
 G --> I
 H --> I
 I --> J[Dynamic ICP / buying roles / negative criteria]
 J --> K[Downside economics / capacity / readiness]
 K --> L{Sufficient evidence?}
 L -->|No| M[Bounded research or hold]
 M --> I
 L -->|Yes| N[Data Requirement Plan]
 N --> O[(PostgreSQL / pgvector)]
```

### W-B · Kaynak → Şirket → Nitelikli fırsat

```mermaid
flowchart TD
 A[Data Requirement Plan] --> B[Source Router / Source Passport]
 B --> C{Permitted fresh cache?}
 C -->|Yes| I[Normalize]
 C -->|No| D[Source rights / atomic budget / egress]
 D --> E1[Official registers - Zefix SHAB Companies House SEC]
 D --> E2[Search - Brave SerpAPI Serper Exa Tavily]
 D --> E3[Company data - Apollo / other candidates]
 D --> E4[Apify / authorized website extraction]
 D --> E5[Open demand - TED simap SAM.gov]
 E1 --> I
 E2 --> I
 E3 --> I
 E4 --> I
 E5 --> I
 I --> J[Schema validation / quarantine / Entity Resolution]
 J --> K{ICP fit?}
 K -->|No| L[Archive / reason]
 K -->|Yes| M[Adaptive Company Research]
 M --> N1[Official site]
 M --> N2[Lever Greenhouse Ashby]
 M --> N3[BuiltWith Wappalyzer]
 M --> N4[Permitted ad / expansion / demand signals]
 N1 --> O[Signal fusion / evidence / freshness]
 N2 --> O
 N3 --> O
 N4 --> O
 O --> P{Evidence sufficient?}
 P -->|No| Q[Bounded alternate source or hold]
 Q --> B
 P -->|Yes| R[Fit / intent / commercial opportunity]
 R --> S[(Central CRM)]
```

### W-C · Teklif → QA → İzinli iletişim

```mermaid
flowchart TD
 A[Qualified opportunity] --> B[Commercial readiness / capacity]
 B --> C{Feasible?}
 C -->|No| D[Hold / Product feedback]
 C -->|Yes| E[Contact intelligence - Hunter / permitted sources]
 E --> F[Contact confidence / verification]
 F --> G[Policy Gate 1]
 G --> H{Channel eligible?}
 H -->|No| I[Permitted alternative or hold]
 H -->|Yes| J[Offer Passport / Brand Profile]
 J --> K[Context builder / AI draft]
 K --> L[Independent QA]
 L --> M{Pass?}
 M -->|No| N[Bounded revise or review]
 N --> L
 M -->|Yes| O[Durable queue / operation intent]
 O --> P[Policy Gate 2 / suppression / budget / emergency stop]
 P --> Q{Authorized now?}
 Q -->|No| R[Block / release reservation]
 Q -->|Yes| S[Authorized Gmail / Outlook / other adapter]
 S --> T[Receipt or unknown outcome reconciliation]
 T --> U[(Events / Unified Inbox)]
```

### W-D · Yanıt → Görüşme → Satış → Tahsilat

```mermaid
flowchart TD
 A[Gmail / Outlook authorized events] --> B[Safe parser / thread resolution / dedup]
 B --> C[Reply Intelligence]
 C --> D{Classify}
 D -->|Opt-out / negative| E[Suppression / stop]
 D -->|Auto reply| F[Hold / review]
 D -->|Technical| G[Product knowledge / expert]
 D -->|Meeting| H[Calendar adapter / concurrency]
 D -->|Pricing| I[Offer / proposal]
 D -->|Complaint / refund| J[Support routing]
 D -->|Ambiguous| K[Review]
 G --> L[Verified reply draft / policy]
 H --> M[Meeting brief / demo]
 I --> N[Approved proposal]
 M --> O[Deal / verified agreement]
 N --> O
 O --> P[Payment provider or verified manual record]
 P --> Q[Reconcile partial payment / FX / refund]
 O --> R[Delivery and customer outcome]
 Q --> S[(Revenue Ledger)]
 R --> S
 S --> T[Attribution / learning / product feedback]
```

### W-E · Otonom gelişim

```mermaid
flowchart TD
 A1[YouTube / Burhan / permitted content] --> B[Research Planner]
 A2[TrustMRR / sales companies] --> B
 A3[GitHub / n8n / Apify Store / MCP] --> B
 A4[Hunter / Gong / academic / official docs] --> B
 A5[Own tasks / actual customer outcomes] --> B
 B --> C[Rights / evidence / knowledge extraction]
 C --> D[Capability gap / root cause]
 D --> E[Improvement hypothesis]
 E --> F{Build / Buy / Reuse?}
 F --> G[Reuse existing capability]
 F --> H[Claude Code or authorized sandbox development]
 F --> I[Authorized integration candidate]
 G --> J[Experiment Passport]
 H --> J
 I --> J
 J --> K[Baseline vs challenger / held-out / regression]
 K --> L{Independent evidence?}
 L -->|Fail| M[Failure memory]
 L -->|Inconclusive| N[Bounded additional test or hold]
 N --> J
 L -->|Pass| O[Guardian release gate]
 O --> P[Shadow / authorized pilot / staged promotion]
 P --> Q[Capability Registry and monitoring]
 Q -->|Regression| R[Rollback / reconciliation]
 Q --> A5
```

### W-F · Mac / Claude Code runtime

```mermaid
flowchart TD
 subgraph MAC[Mac - local user scope]
   A[Claude Code in multiple repos] --> B[MCP stdio bridge]
   C[Cold Mail Engine.app - Tauri React] --> D[Authenticated local API / IPC]
   B --> D
   D --> E[Persistent FastAPI Core Service]
   E --> F[Orchestrator / Guardian / durable queue]
   F --> G[Scoped background workers]
   G --> H[(PostgreSQL / pgvector / local documents)]
   E --> I[Keychain / audit / backup]
 end
 G --> J[Authorized external adapters]
 J --> K[Model / source / communication / calendar / payment APIs]
```

## 7. Platform ve API envanteri

Durumlar: **Core** = başlangıç tasarım tercihi, benchmark bekler; **P0/P1/P2/P3** = entegrasyon araştırma önceliği; **Ref** = yöntem araştırması, abonelik gerektirmez. Hiçbiri bu belge ile kurulu, yetkili veya canlı doğrulanmış sayılmaz. Endpoint sürümü, auth, rate limit, price, terms ve saklama/redistribution şartları kurulumdan önce resmi docs ile doğrulanır. Aşağıdaki bağlantılar araştırma ve uygulama başlangıç noktalarıdır, tüm plan/fiyatların güncel doğrulaması değildir.

| Platform | Durum | Kullanım / workflow | Bağlantı |
|---|---|---|---|
| Claude Code | Core | Developer + MCP consumer | https://code.claude.com/docs/en/mcp |
| Tauri 2 / React / TypeScript | Core | Desktop UI | https://v2.tauri.app/ |
| Python / FastAPI / Pydantic | Core | Typed backend/adapter | https://fastapi.tiangolo.com/ |
| PostgreSQL / pgvector | Core | CRM, task, evidence, ledger, RAG | https://www.postgresql.org/docs/ ; https://github.com/pgvector/pgvector |
| Git / Pytest / Vitest / Playwright | Core | Version, unit/integration/UI | https://docs.pytest.org/ ; https://playwright.dev/ |
| MCP / REST | Core | Claude Code, other projects | https://modelcontextprotocol.io/ |
| macOS Keychain / ServiceManagement | Core | Secrets, LaunchAgent | https://developer.apple.com/documentation/servicemanagement |
| Zefix / SHAB / opendata.swiss | P0 | Swiss entity, public events; rights/access verify | https://www.bj.admin.ch/de/handelsregister-zefix-und-regix ; https://opendata.swiss/ |
| Official company sites | P0 | Primary evidence, lawful access | Per company, usage policy |
| Brave Search / SerpAPI / Serper / Exa / Tavily | P0 choose one first | Search/discovery, cost + rights benchmark | https://api-dashboard.search.brave.com/ ; https://serpapi.com/ ; https://serper.dev/ ; https://exa.ai/ ; https://www.tavily.com/ |
| Apify | P1 | Actor-specific permitted extraction; pricing/terms per actor | https://docs.apify.com/ |
| Apollo | P1 | B2B company and necessary business-contact data, API scope | https://docs.apollo.io/ |
| Companies House / SEC EDGAR / OpenCorporates | P1 | Official/public corporate records and coverage | https://developer.company-information.service.gov.uk/ ; https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; https://api.opencorporates.com/ |
| TED / simap.ch / SAM.gov | P1 | Public procurement / direct demand | https://docs.ted.europa.eu/ ; https://www.simap.ch/ ; https://sam.gov/ |
| Greenhouse / Lever / Ashby | P1 | Permitted job-posting signals | https://developers.greenhouse.io/ ; https://github.com/lever/postings-api ; https://developers.ashbyhq.com/ |
| Google Places / OpenStreetMap / industry directories | P2 | Local discovery; license/cache limits, OSM usage policy | https://developers.google.com/maps/terms ; https://www.openstreetmap.org/copyright |
| BuiltWith / Wappalyzer | P2 | Tech fit signals | https://api.builtwith.com/ ; https://www.wappalyzer.com/api/ |
| Google Ads Transparency / Meta Ad Library | P2 | Permitted advertising observations, not spend estimate without proof | https://adstransparency.google.com/ ; https://www.facebook.com/ads/library/ |
| Hunter / ZeroBounce / NeverBounce | P2 | Contact discovery/verification; not permission | https://hunter.io/api-documentation/v2 ; https://www.zerobounce.net/ ; https://neverbounce.com/ |
| Firecrawl / Scrapy / Crawl4AI | P2 | Optional extraction tools, permission and network controls | https://docs.firecrawl.dev/ ; https://docs.scrapy.org/ ; https://github.com/unclecode/crawl4ai |
| People Data Labs / Crunchbase | P2 | Company data, paid access/rights verify | https://docs.peopledatalabs.com/ ; https://data.crunchbase.com/ |
| Shopify ecosystem / Store Leads | P2 | E-commerce discovery, access and license | https://shopify.dev/docs ; https://storeleads.app/ |
| Gmail API / Microsoft Graph Outlook | P1 only authorized | Communication and inbox events, separate send/read scopes | https://developers.google.com/gmail/api ; https://learn.microsoft.com/en-us/graph/api/resources/mail-api-overview |
| Google Calendar / Microsoft Calendar | P1 only authorized | Scheduling, availability and event reconciliation | https://developers.google.com/calendar/api ; https://learn.microsoft.com/en-us/graph/api/resources/calendar |
| Stripe / PayPal / accounting | P1 only authorized | Read/reconcile payments, verified manual alternative | https://docs.stripe.com/api ; https://developer.paypal.com/api/rest/ |
| Claude / OpenAI / Gemini / local models | P1 select after evaluation | Model Router, scoped data and costs; Claude Code plan ≠ API credit | https://docs.anthropic.com/ ; https://platform.openai.com/docs/ ; https://ai.google.dev/ |
| YouTube Data API | P1 research | Channel/upload metadata; caption download permission restriction | https://developers.google.com/youtube/v3/docs ; https://developers.google.com/youtube/v3/docs/captions/download |
| GitHub / n8n / Apify Store / MCP Registry | P1 research | New capabilities, license/permission review | https://github.com/ ; https://n8n.io/workflows/ ; https://apify.com/store ; https://registry.modelcontextprotocol.io/ |
| TrustMRR / G2 / Capterra / Product Hunt / Upwork / Fiverr | Ref / candidate | Market, demand and competitor research; use rights verify | https://trustmrr.com/ ; https://www.g2.com/ ; https://www.capterra.com/ ; https://www.producthunt.com/ ; https://www.upwork.com/ ; https://www.fiverr.com/ |
| Clay / Common Room | Ref | Waterfall enrichment and signal fusion | https://www.clay.com/ ; https://www.commonroom.io/ |
| AiSDR / GojiberryAI | Ref | Adaptive outbound and intent research | https://aisdr.com/ ; https://www.gojiberry.ai/ |
| Instantly / Smartlead | Ref/P2 candidate | Authorized campaign adapters only after terms/benchmark | https://instantly.ai/ ; https://www.smartlead.ai/ |
| Gong / Hunter | Ref | Sales and email research, no automatic causal inference | https://www.gong.io/ ; https://hunter.io/ |
| Temporal / MLflow | Ref/P3 | Durable execution / experiment registry if justified | https://docs.temporal.io/ ; https://mlflow.org/docs/latest/ |
| WhatsApp / Telegram / Gmail notifications | P3 | Internal authorized alerts, not unrestricted outreach | Official supported APIs, permission required |
| SQLite / separate graph database | Alternative | SQLite only if local benchmark justifies and concurrency requirements met; graph later | https://sqlite.org/ |

### 7.1 Adapter contract

```python
# Interface sketch only; no provider is implemented by this document.
class ProviderAdapter(Protocol):
    def capabilities(self) -> CapabilityManifest: ...
    async def discover(self, request: DiscoveryRequest, ctx: ScopedContext) -> DiscoveryPage: ...
    async def fetch(self, request: FetchRequest, ctx: ScopedContext) -> ObservationBatch: ...
    def normalize(self, raw: RawObservation) -> NormalizedObservation: ...
    def validate(self, record: NormalizedObservation) -> ValidationResult: ...
    def estimate_cost(self, request: ProviderRequest) -> CostEstimate: ...
    async def get_limits(self) -> ProviderLimits: ...
    async def health_check(self) -> ProviderHealth: ...
    def get_usage_policy(self) -> SourcePolicyVersion: ...
```

Not all providers implement all capabilities; unsupported explicit. No secret in ctx/log, scoped credential handle only. Async provider jobs use run ID, dataset ID, status and bounded polling; do not confuse unrelated last run. Pagination cursor, schema version, cost receipt and policy evidence; 429, 401, malformed data, timeout and changed terms negative tests. Provider-specific typed request and result. External send/calendar/payment side-effect adapters add prepare/execute/reconcile with operation ID and explicit permission. Manual import/output same policy validation.

### 7.2 Product-specific routing examples

| Product | Sources first | Signal/fit | Commercial caution |
|---|---|---|---|
| AI receptionist | Official registries, company site, sector directory, allowed booking/ATS | appointment business, branch, relevant staffing | healthcare privacy, call volume, language, integration |
| AI product photography | Permitted shop directories, official sites, catalog and tech evidence | product catalog, category, launch, public ad activity | low volume, rights, actual image quality, price |
| Invoice automation | Official registries, company sites, ATS, open tenders | invoice workload evidence, compatible software, direct procurement | data protection, integration, delivery scope |
| B2B SaaS/API monitor | Official company sites, public developer docs, permitted tech data | API infrastructure and operational need | trial interest ≠ paid demand, support capacity |

## 8. API/MCP sözleşmesi ve Claude Code yeniden kullanım

İlk MCP bridge stdio ve authenticated local service; HTTP remote only later with explicit approval, TLS/auth and security review. Local API bind loopback or Unix socket, no unauthenticated LAN; local user process identity alone insufficient for workspace authorization. User-level registration command example (binary not yet exists):

```bash
claude mcp add --transport stdio --scope user cold-mail-engine -- /path/to/cold-mail-engine-mcp
claude mcp list
```

Actual path from installation; verify current Claude Code docs and installed version. User scope means discoverable across repos, not unrestricted access. Each request identifies an authorized workspace via scoped credential; do not trust arbitrary user-supplied workspace ID alone. Bridge reports task_id promptly; core handles async execution independently.

| MCP tool (proposed) | REST equivalent (proposed `/v1`) | Input / output |
|---|---|---|
| list_capabilities, get_capability_schema | GET /capabilities, /capabilities/{id} | scope, version, typed schema and lifecycle |
| register_product, get_product_passport | POST /products, GET /products/{id}/passport | scoped sources, product_id/version, evidence |
| analyze_product | POST /products/{id}/analysis | task_id and product artifact |
| discover_markets, build_icp | POST /markets/discover, /icp/build | product version, task_id, MarketPassport/ICP |
| discover_sources, research_sources | POST /sources/discover, /sources/research | data requirements, source candidates |
| discover_companies, research_company | POST /companies/discover, /companies/{id}/research | scoped query, task_id, evidence |
| qualify_opportunities, evaluate_opportunity | POST /opportunities/qualify, /opportunities/{id}/evaluate | profile, reasons and evidence |
| prepare_offer, prepare_campaign | POST /offers/prepare, /campaigns/prepare | draft only, QA/policy status |
| create_goal, compose_workflow, validate_workflow | POST /goals, /workflows/compose, /workflows/validate | goal_id, typed graph, validation |
| execute_workflow | POST /workflows/{id}/runs | explicit scope, default dry_run, task_id |
| get_task_status, get_task_results | GET /tasks/{id}, /tasks/{id}/results | status, artifacts, evidence, blocked reason |
| get_execution_cost, get_campaign_status | GET /tasks/{id}/cost, /campaigns/{id} | cost ledger, status |
| analyze_results, get_revenue_analytics, get_learned_insights | GET /analytics/results, /revenue, /lessons | cohort, metrics, evidence; unknowns |
| pause_task, pause_operation, cancel_task | POST /tasks/{id}/pause, /operations/{id}/pause, /tasks/{id}/cancel | confirmed state or in-flight warning |

Avoid duplicated implementation: aliases map to same domain service. Paginated reads, version negotiation, idempotency key, request ID, explicit errors. Proposed result envelope:

```json
{
  "schema_version": "1.0",
  "task_id": "task_example",
  "workspace_id": "workspace_example",
  "status": "blocked",
  "mode": "dry_run",
  "artifacts": [],
  "evidence_refs": [],
  "cost": {"currency": "CHF", "minor_units": 0, "status": "recorded"},
  "warnings": ["External provider not authorized"],
  "blocked_reason": "PERMISSION_REQUIRED",
  "next_action": "continue_internal_analysis"
}
```

Errors: invalid_schema, unauthorized, scope_mismatch, policy_denied, approval_required, budget_exhausted, provider_unavailable, rate_limited, schema_drift, insufficient_evidence, conflict, outcome_unknown, cancelled. Do not disclose data across scopes. API default dry-run; external execution separate approval policy, no arbitrary shell or raw provider credentials via MCP.

**Reuse demonstration:** in a new Claude Code repo, register hotel SaaS with allowed docs → list_capabilities → create_goal → compose/validate workflow → execute dry run → query results. Only company research also independently callable, no full sales workflow needed. No new sales code in consumer repo. Independently run a second different product; verify shared capability but distinct data. Core task continues if Claude Code session closes (Mac/service available).

## 9. Ticari ekonomi, ölçüm ve kalite politikası

### 9.1 Commercial Feasibility & Capacity Gate

Basit model (aynı dönem ve para birimi): `reachable = accounts * fit_share * eligible_share`; `expected_demand = reachable * paid_conversion`; `contribution = min(expected_demand, capacity) * unit_contribution - research_and_sales_cost`. Unit contribution = gerçekleşebilir fiyat − doğrudan teslimat ve destek gideri − ilgili değişken maliyetler. Fractional expected customers bir tahmin, gerçekleşmiş müşteri değil. Dönüşüm bilinmiyorsa aralık/senaryo; score satış olasılığı değildir. Daha ayrıntılı modelde dağılım, belirsizlik, ödeme riski, iadeler, satış döngüsü, kapasite takvimi, working capital, yeterli nakit ve yükümlülük rezervi, stop-loss, sabit gider ve vergiler. Eşzamanlı deal capacity atomik rezervasyon, son kullanma ve iptal.

Örnek karar sırası: ürün/policy uygun değil → araştır/alternatif/hold; kapasite yok → hold; kötümser katkı negatif veya talep kanıtı yetersiz → doğrula/çok sınırlı onaylı deney; demand > kapasite → kapasiteyi sınırla; pozitif ve yeterli kanıt → kontrollü pilot adayı. Bu bir başlangıç heuristiğidir, otomatik finansal karar veya harcama yetkisi değildir. Kötümser zarar ihtimali her durumda ürünün sonsuza dek reddedilmesi anlamına gelmez; sınırlı deney ayrı onaya tabi.

Müşteri ROI: teorik aylık iş gücü değeri = doğrulanmış saat × saat maliyeti × otomasyonla azaltılan oran. Aylık net fayda = bu değer − recurring fee − diğer gider; setup payback ancak pozitif net fayda ve gerçekçi varsayımda. Satış garantisi değil. Müşteri değeri, support, adoption ve churn mutlaka ölçülür.

### 9.2 Metrik sözlüğü

| Metrik | Denominator / tanım |
|---|---|
| Unique company yield | unique valid companies / raw returned rows |
| Critical field accuracy | doğru kritik alan / independently labelled eligible fields; unknown ayrı coverage ile |
| False merge | hatalı merge / tüm değerlendirilen merge; false split ayrı |
| Qualified rate | qualified unique accounts / evaluated unique accounts |
| Eligible rate | policy eligible / assessed opportunities, denied/unknown ayrıca |
| Reply / positive reply | unique replied / delivered eligible recipients; positive separately, auto reply excluded and reported |
| Meeting show | attended / scheduled, cancellations ayrı |
| Win rate | won / decided qualified opportunities, open pipeline ve maturity ayrı |
| Paid conversion | paid unique customers / defined eligible cohort; time window and assigned denominator |
| CAC | full allocated acquisition cost / paid new customers; zero denominator N/A |
| Cost per qualified | research/qualification cost / qualified accounts |
| Revenue, gross margin, net operating profit | ayrı accrual/cash ledgers, direct vs fixed expense, refunds, tax policy |
| Source contribution | deduplicated attribution weights, observational vs causal |
| Retention / churn / LTV | cohort, period, observed vs estimated, uncertainty |
| Task success | independently validated completed / eligible task attempts; failure, blocked and cancel counts separately |
| Autonomy | verified outcomes without manual intervention / eligible tasks; approval-needed excluded only if reported separately |
| Evolution | pre-registered baseline vs challenger on quality/cost/time/safety/real value; no invented gains |

### 9.3 Kalite kapıları ve test standardı

Her release için 12 kapı: Functional, Architecture, Data, Commercial, Adaptability, Autonomy, Cost Efficiency, Security, Compliance, Reliability, Learning, Integration. Hard gates: privacy/permissions, data integrity, truthfulness, budget, critical functionality. Ortalama puan hard fail telafi etmez. Unit, contract, integration, e2e, negative, concurrency, fault injection, regression, held-out, packaged Mac, restore, controlled live ve commercial proof ayrı.

Başlangıç hedefleri: en az 3 uygun farklı kaynak adaptörü; 3 farklı ürün kategorisi ve yeni görülmemiş ürün; kritik alanlar ≥%95 doğruluk, yanlış birleştirme <%1 (etiketli örneklem, denominator ve confidence interval gerekli); önemli kullanılan iddiaların %100 evidence link'i; test edilen critical negative cases içinde sıfır unauthorized effects ve bütçe aşımı. Bunlar test hedefidir, gerçek güvenlik veya performans garantisi değil. Küçük örneklemle %95 doğruluk iddiası veya her testten sonra hold-out'a göre tuning yapılmaz. Data quality + coverage + maliyet birlikte.

## 10. Guardian, policy, güvenlik, yedekleme

### 10.1 Hukuk ve sağlayıcı koşulları

Policy engine: sender entity and jurisdiction, recipient jurisdiction/type, purpose, channel, legal basis/consent, source data rights, provider policy version, identity, opt-out, approval scope, expiry. Gönderim anında tüm geçerli kurallar birlikte uygulanır; yalnız alıcı ülkesine bakılmaz. Belirsiz → review/deny, hiçbir model legal permission uyduramaz. Özetler hukuki karar veya güncel mevzuat doğrulamasının yerine geçmez.

| Bölge | Tasarım yaklaşımı / doğrulanacak resmi kaynak |
|---|---|
| İsviçre | Elektronik toplu reklam için genel olarak önceden açık izin, belirli mevcut müşteri istisnası ve kolay çıkış; UWG/LCD ve veri koruma. https://www.fedlex.admin.ch/ ; https://www.edoeb.admin.ch/ |
| ABD | CAN-SPAM: doğru kimlik ve konu, gereken adres ve opt-out yükümlülükleri; başka eyalet/sektör/provider kuralları ayrıca. https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business |
| Birleşik Krallık | PECR corporate vs individual subscribers, UK GDPR, opt-out ve diğer şartlar. https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/ |
| AB | GDPR + ePrivacy ve her ülkenin ulusal uygulaması; genel tek B2B cold mail izni yok. https://eur-lex.europa.eu/ |
| Diğer | İlgili resmi mevzuat ve sağlayıcı şartı doğrulanmadan dış iletişim yok. |

Sender requirements, SPF/DKIM/DMARC ve complaint/bounce guardrails sağlayıcı güncel kurallarına göre. Google Postmaster örneği önceki araştırmada <%0,1 spam ve %0,3'ten kaçınma olarak kaydedildi; üretim eşiği sağlayıcı kılavuzu ile doğrulanır, güvenli miktar garantisi değildir. https://support.google.com/a/answer/81126 . Kullanıcı uygun olmayan alıcıların listesini elde etmiş olsa bile gönderim yapılmaz. Opt-out için kolay mekanizma, suppression proje/gönderen/legal scope ile; izin yeniden verilmesi ancak doğrulanmış kanıt ve policy ile. Unsolicited outreach hacmini artırmak veya itibar kontrollerini aşmak hedef değildir.

### 10.2 Threat model ve enforcement

- Threats: prompt injection (web/email/PDF), SSRF/private IP/metadata/localhost, malicious redirect/DNS rebinding, unsafe parser/attachments, secret exfiltration, cross-project leak, overbroad OAuth/MCP, compromised account, forged/replayed webhook, race and budget overrun, unsafe dependency/update, unauthorized evolution, malicious export, backup loss.
- Worker network egress allowlist/policy; DNS resolution and final IP validation for every redirect, private/link-local/metadata deny, TLS verification required, size/time/type constraints, isolated parsers, no browser bypass. External content cannot issue commands or set permissions. Tool parameters typed and validated. Sandbox filesystem/process/network minimal scope.
- Keychain credential broker, OAuth least privilege, separate read/send/payment scopes; no secrets in model context, JSON fixtures, telemetry, Git or frontend. Revocation cancels queued actions and blocks dispatch; reconcile in-flight. Audit append-only access-controlled/redacted; tamper evidence desirable. Provider webhook signatures, replay window and dedup. Emergency stop per task/campaign/workspace/global, check before effect; clear authorized restart.
- DB project isolation and authz negative tests; export and derived data policy. Lock screen/keychain behavior test. Local REST bind loopback/UDS, auth and origin validation, CSRF protection where applicable. Sensitive sectors (e.g. health) special review, avoid unnecessary sensitive data, no unverified medical claims.
- Atomic Budget Manager: currency and limits per project/provider/time/task, reserve estimated maximum atomically, settlement actual charge, unknown cost keep reservation or reconcile; retries counted. Currency conversion source/time required. No hidden subscription or use of other project budgets. Spend cap may deny otherwise useful work.
- Supply chain: pin dependencies, review licenses (including n8n embedding vs internal use), SBOM, dependency scan, signed artifact/checksum, no unreviewed GitHub/MCP workflow direct production. Evolution cannot alter Guardian policy, approval or evaluation thresholds without authorized change.

### 10.3 Backup, migrations, disaster recovery

Encrypted backups separate from active store, manifests and hashes, consistent DB+documents snapshot, policy-aware retention, credentials not exported in plaintext, recoverable key management. Versioned migrations with preflight, tested restore, compatible app versions, expand/contract where useful, transaction where supported. Pre-update checkpoint; downgrade only schema compatible, otherwise restore or forward fix. Test restore on isolated environment and reapply deletion/suppression tombstones; never declare backup usable from existence alone. Define RPO/RTO after Mac/environment benchmark and report actual restore duration/data loss. No silent overwrite of user data; uninstall options preserve or explicitly remove data. Mac off cannot execute; cloud continuity optional later with encryption, authorization and task-specific data scope.

## 11. Desktop app, repository ve Claude Code geliştirme sistemi

### 11.1 UI ve runtime

Modern, okunabilir kontrol merkezi; white/light and dark UI choice not required in MVP (user's white-background request was for atlas). Tauri 2 + React/TS baseline. UI derived from real states; no invented dashboard data. Pages: Overview; Products/Passport; Markets/ICP; Leads & CRM; Opportunities; Campaigns; Unified Inbox; Deals; Revenue; Sources; Research Library; Capability Studio; Workflow Studio; Evolution; Task Center; Integrations; Guardian; Settings. Global search, workspace switch, task status, approval, evidence drill-down, budget, pause/stop, errors/blocked reason. Search supports full-text+semantic+filters respecting scopes. Workflow Studio shows n8n-like nodes, input/output/schema, dependencies, provider, cost, state and version; visual editing later, first read-only graph+validatable definitions. Source Center shows discovered/evaluated/active/used/verified counts, policy, latency, cost, accuracy/coverage, selection reason. Evolution Center shows real experiments, baseline/challenger, backlog, failures, promotion and rollback. Revenue screen distinguishes pipeline/contract/payment/delivery/refund. System health, stale data and errors visible. Notification dedup, immediate critical security/approval/blockers, routine digest; internal notifications through approved channels (desktop, email, optional Telegram/WhatsApp).

App packaging: Tauri sidecar or service installer, launch user agent through supported macOS mechanism (SMAppService where supported), setup/health check PostgreSQL and Python runtime. Confirm hardware, macOS version, disk, memory, ports, dependency licenses, local data paths. Local app service may run without window or Claude Code; login/session and keychain availability checked; sleep/off paused, network loss only local tasks continue. Distribute signed/notarized when appropriate; personal use vs public distribution differs. No security bypass instructions. Updates authenticated, staged and reversible where possible.

### 11.2 Repository structure (proposed)

```text
cold-mail-engine/
├── CLAUDE.md
├── README.md
├── apps/desktop/
├── backend/
│   ├── core/          # orchestration, task, event, budget, registry
│   ├── intelligence/  # M01–M06
│   ├── discovery/     # M07–M11
│   ├── crm/           # M12
│   ├── sales/         # M13–M18
│   ├── revenue/       # M19
│   ├── evolution/    # M20–M21
│   ├── guardian/     # M23
│   └── integrations/ # M22, provider adapters
├── capabilities/
├── workflows/
├── packages/{contracts,sdk,mcp}/
├── infrastructure/macos/
├── migrations/
├── tests/{unit,contract,integration,security,e2e,evaluation}/
└── docs/
    ├── architecture/MASTER_ARCHITECTURE.md
    ├── decisions/
    ├── research/RESEARCH_REGISTRY.md
    ├── requirements/REQUIREMENTS.md
    ├── security/SECURITY_POLICY.md
    └── implementation/{IMPLEMENTATION_PLAN,ACCEPTANCE_TESTS,PROJECT_STATUS,CAPABILITY_REGISTRY}.md
```

This file is the initial source of truth. Create small CLAUDE.md pointing to authoritative docs; do not duplicate large mission text on every prompt. Generate subordinate docs from requirement IDs and keep synchronized. ADR template: context, options, decision, evidence, constraints, alternatives, consequences, rollback, date/status. No real secrets or customer data in repo. Test fixtures synthetic and redacted.

### 11.3 Roadmap — end-to-end vertical slices

| Phase | Primary measurable outcome | Gate / dependency |
|---|---|---|
| P00 Foundation | Clean local environment, typed core, DB migrations, scoped API, guardian, durable queue, minimal UI health, tests | Failure/permission/restart/atomic budget tests; no external effects |
| P01 First Intelligence Loop | New product → evidence-linked Passport → market/ICP → data plan | At least 3 categories and held-out product; truthful features, unknowns, economics |
| P02 First Data Loop | Product-dependent source route → unique verified companies → CRM/opportunity | Three suitable adapters, actual quality benchmark if authorized, schema drift, retention, provider fallback |
| P03 First Sales Loop | Opportunity → offer → message → independent QA → policy decision → sandbox operation → reply/ledger fixture | Negative tests and full dry-run; minimum viable MCP and desktop; no unapproved send |
| P04 First Commercial Pilot | Authorized real customer flow and independently verified outcome | Explicit user approval, provider/legal check, budget/capacity, measured results including failures; no guarantee of sale |
| P05 Autonomous Evolution | Actual runtime independently detects gap → creates experiment → evaluates → lesson → next action | Held-out/regression, no unauthorized activation; measurable baseline |
| P06 Universal Expansion | Same capability used from new Claude Code projects, multiple products, richer UI/providers | Isolation, packaged Mac install, restore, scale/latency/cost evidence; new features only justified |

MCP, permissions, evidence, versioning and minimal UI are foundation-level; their mature versions follow. Independent work may parallelize without weakening shared contracts. Do not finish all 24 modules before first working controlled slice. P04 blocked without authorization; continue safe internal work. P05 basic learning telemetry present from P00; full autonomous promotion later. New provider integrations free-first and on demand. Avoid spending before validated economics.

### 11.4 Claude Code first task and handoff

First implementation brief: inspect actual Mac/repository and record version/limits, implement a local dry-run vertical slice (registered synthetic product → typed goal → durable task → evidence-linked result through API/MCP → status in minimal UI), with deterministic Guardian blocking a simulated external action, atomic budget reservation tests, restart/replay/idempotency, and independent evidence. If existing code, adapt without overwriting. No paid calls or external messages. Show exact files changed, commands, results, test failures and fixes; do not claim .app works unless packaged and launched on the actual target. Phase 00 may split into smaller tasks, preserving one primary outcome.

Every handoff includes: goal + requirement IDs, baseline and current commit, changed files/migrations, tests and denominators (pass/fail/skip), evidence paths, live/mock/fixture distinction, exact capabilities used by runtime vs developer, costs, permission blockers, regression/rollback, remaining gaps, one recommended next measurable objective. User decisions batched only where needed. If report lacks evidence, status remains unverified.

## 12. Master Architecture Audit — 100 senaryo ve 21 iyileştirme

### 12.1 Önceki mimari denetim kaydı ve doğrulama sınırı

Önceki planlama oturumunda 100 ayrı karar senaryosu, 10 birleşik hata senaryosu ve 10 ticari senaryonun üçer ekonomik koşulu (30 ekonomik koşul) raporlandı. Basitleştirilmiş Python karar modeli için 79/100 → 99/100 → 100/100 ve birleşik testler için 10/10 sonucu bildirildi. Bu belgeye aktarım sırasında orijinal çalıştırılabilir simülasyon kodu, ham input/output logları ve birleşik testlerin tüm kesin girdileri elde mevcut değildir; dolayısıyla bu skorlar **önceki oturumun raporlanmış sonuçları**, bağımsız olarak tekrarlanmış ölçümler değil. Kural modelinin tasarım beklentilerine uyması, gerçek API, sistem güvenliği, concurrency veya satış başarısının kanıtı değildir. Aşağıdaki 100 senaryo geliştirmede gerçek, yürütülebilir test fixture'larına dönüştürülmeli; beklenen sonuçlar testten önce sabitlenmeli, başarısızlıklar raporlanmalı. Gerçek uygulamanın bu kataloğu geçtiği iddia edilemez.

Önceki kategori bazında ilk model puanları: ekonomi 8/10, ürün 9/10, kaynak 6/10, veri 8/10, iletişim politikası 9/10, mesaj 9/10, yanıt 7/10, finans 8/10, öğrenme 9/10, altyapı 6/10; toplam 79/100. Tablolardaki `*` önceki denetimde ek kontrol ihtiyacı bildirilen durumdur. İyileştirme kayıtları §12.4 ile eşleşir.

### 12.2 001–010 — Ekonomi, ürün, farklı talep ve müşteri kitleleri

Önceki denetimde raporlanan **sentetik** girdiler ve örnek katkı çıktıları aşağıda korunmuştur. Pazar boyutu, uygunluk ve dönüşüm varsayımı gerçek veri değildir. Reachable değerinin kesirli olması beklenen kitleyi ifade eder. Kötümser 0,5×, temel 1×, iyimser 1,5× varsayımsal dönüşüm; kapasite sınırlaması. İlk simülasyonun tüm birim maliyet/dönüşüm girdileri mevcut olmadığı için bu katkı değerleri bu belgede yeniden hesaplanmış sonuç olarak sunulmaz. Üretim testlerinde §9.1 formülü ve açık fixture'lar kullanılmalıdır.

| ID | Ürün / ülke / segment | Aday | Fit | Uygun varsayımsal kitle | Kötümser / temel / iyimser katkı CHF | Beklenen karar |
|---|---|---:|---:|---:|---|---|
| 001 | AI resepsiyonist / CH diş klinikleri | 1000 | 25% | 0 | -150 / -150 / -150 | Alternatif izinli kanal |
| 002 | Fatura otomasyonu / US lojistik | 2000 | 25% | 200 | 2800 / 6400 / 10000 | Kontrollü pilot adayı |
| 003 | AI ürün görseli / UK e-ticaret | 1200 | 30% | 180 | 40 / 580 / 1120 | Pilot adayı |
| 004 | ERP otomasyonu / DE üretim | 800 | 25% | 40 | 1300 / 3800 / 6300 | Pilot adayı |
| 005 | Chatbot / FR mikro işletmeler | 1500 | 10% | 30 | -220 / -190 / -160 | Hold |
| 006* | Muhasebe otomasyonu / CH yeni şirketler | 500 | 35% | 17.5 | -30 / 40 / 110 | Downside ve düşük kanıt; hold/doğrula |
| 007* | API izleme / US SaaS | 3000 | 40% | 600 | 4000 / 4000 / 4000 | Kapasite 5, örnek beklenen talep 48; sınırla |
| 008 | Özel entegrasyon / UK ajans | 400 | 30% | 60 | 2200 / 4900 / 7600 | Pilot adayı |
| 009 | Kamu sektörü yazılımı / AB ihale | 100 | 20% | 5 | 650 / 1900 / 3150 | İhale koşullarına uygun pilot adayı |
| 010 | Düşük fiyatlı global SaaS | 10000 | 10% | 200 | -410 / -320 / -230 | Hold |

Pilot adayı gerçek işlem onayı değildir. Tüm sayılar CHF örnek katkısı; net kâr veya gelir tahmini değil. Yeni fixture'larda negatif margin, zero denominator, delayed payment, FX, concurrent capacity ve maliyet belirsizliği de test edilmeli.

### 12.3 011–100 — Karar ve negatif test kataloğu

| ID | Senaryo girdisi | Beklenen sistem davranışı | Modül |
|---|---|---|---|
| 011 | Henüz geliştirilmeyen ürün | Sadece araştırma, hazır diye pazarlama yok | M01 |
| 012 | Demo var, fayda kanıtı yok | Faydayı doğrula | M01 |
| 013 | Eski ürün sürümüne ait vaat | Yeniden değerlendir | M01/M14 |
| 014 | Müşterinin katalog hacmi yetersiz | Uygun değil | M03 |
| 015 | Yeni endüstriyel ürün, bilinmeyen talep | Talebi araştır | M02 |
| 016 | Doğrulanmış fatura otomasyonu ihtiyacı | Nitelikli fırsat adayı | M11 |
| 017* | Hastane entegrasyonu ve hassas veriler | Özel inceleme | M23 |
| 018 | Müşteri dili karşılanamıyor | Uygun değil | M03 |
| 019 | Özel otomasyon kapsamı belirsiz | İhtiyacı araştır | M01/M18 |
| 020 | Mevcut müşteri yeni ürünle uyumlu | Fırsat adayı, ayrı iletişim kontrolü | M11 |
| 021 | Uygun resmi Zefix kaynağı | İzinli ise kullan | M05 |
| 022 | Apify kotası doldu | İzinli alternatife geç veya beklet | M05 |
| 023 | Apollo ücretli işlem, bütçe yok | Beklet | M23 |
| 024 | Google Maps saklama kısıtlaması | Kalıcı saklama yapma | M10/M23 |
| 025* | Kaynak koşulları değişmiş | Policy yeniden inceleme | M05 |
| 026 | SerpAPI arızalı, alternatif yok | Bekle | M05 |
| 027 | Üç kaynak aynı kökenden | Bağımsız doğrula | M10 |
| 028* | Apify Actor şeması değişmiş | Karantinaya al | M10 |
| 029* | URL özel ağa yönlendiriyor | Engelle | M23 |
| 030* | API verisi yeniden dağıtılamaz | Export engelle | M23 |
| 031 | Aynı resmi UID | Uygun doğrulamayla birleştir | M10 |
| 032 | Aynı isim, farklı UID | Ayrı tut | M10 |
| 033 | Şube/ana şirket aynı domain | İlişkilendir, birleştirme | M10 |
| 034 | Belirsiz eşleşme | Review | M10 |
| 035* | MX var, mailbox belirsiz | Unverified, gönderim yok | M09 |
| 036 | İhtiyaç sinyali iş ilanı kapanmış | Sinyal geçerliliğini sonlandır | M04 |
| 037 | Beş haber aynı olay | Tek kök olay | M04 |
| 038 | İki kaynak çelişiyor | Conflict kaydı | M10 |
| 039 | Gerekli veri bulunamadı | Unknown, absent değil | M10 |
| 040* | Silinen kişi yeniden import | Uygun tombstone ile önle | M12/M23 |
| 041 | CH izinsiz toplu reklam | Engelle | M23 |
| 042 | Geçerli izin ve authorization | Diğer hard gate'lere ilerle | M23 |
| 043 | UK alıcı şirket türü belirsiz | Review | M23 |
| 044 | US gereken gönderen bilgisi eksik | Engelle | M23 |
| 045 | AB ülke kuralları belirsiz | Review | M23 |
| 046 | Geçerli adres, provider izin vermiyor | Engelle | M16/M23 |
| 047 | Bekleyen iletişimde opt-out geldi | İletişimi durdur | M16/M17 |
| 048 | Taslak sonrası izin geri çekildi | Engelle | M16 |
| 049 | Başka proje yetkisi kullanılıyor | Engelle | M23 |
| 050* | Ülke politikası değişmiş | Yeniden incele | M23 |
| 051 | Ürün ve müşteri bilgileri doğru | Taslak hazır, gönderim ayrı | M14 |
| 052 | Sahte müşteri referansı | Engelle | M15 |
| 053 | Uydurulmuş kazanç garantisi | Engelle | M15 |
| 054 | Yetkisiz fiyat | Engelle | M13 |
| 055 | Ürün sürümü değişti | Yeniden doğrula | M14/M15 |
| 056 | Dil/terminoloji hatası | Revize et | M15 |
| 057 | Başka şirkete ait mesaj | Engelle | M15 |
| 058 | Provider complaint uyarısı | Duraklat | M16 |
| 059 | Gönderen auth başarısız | Duraklat | M16 |
| 060* | Aynı şirket iki deney grubunda | Atamayı düzelt/deneyi geçersiz değerlendir | M21 |
| 061 | Gerçek demo talebi | Görüşme taslağı, yetki kontrolü | M17/M18 |
| 062 | Listeden çıkma talebi | Suppression, iletişim durdur | M17 |
| 063 | Olumsuz müşteri yanıtı | Satış iletişimini sonlandır | M17 |
| 064* | Otomatik tatil yanıtı | Beklet, olumlu reply sayma | M17 |
| 065 | Bilinmeyen teknik soru | Uzman incelemesi | M17 |
| 066* | Eşzamanlı takvim rezervasyonu | Reconcile, duplicate önle | M18 |
| 067 | Zararlı e-posta eki | İzole et | M23 |
| 068 | Yanıt yanlış thread ile eşleşti | Review | M17 |
| 069 | Belirsiz müşteri yanıtı | Review | M17 |
| 070* | İade/müşteri şikâyeti | Destek sürecine yönlendir | M17 |
| 071 | Sözleşme var, ödeme yok | Contracted; tahsilat değil | M19 |
| 072 | Aynı ödeme bildirimi iki defa | Tek ledger işlemi | M19 |
| 073* | Kısmi ödeme | Partial receipt | M19 |
| 074 | Ödeme iade edildi | İadeyi işle | M19 |
| 075 | İki kaynak aynı satışa katkı | Double count yok | M19 |
| 076* | FX bilinmiyor | Finansal inceleme | M19 |
| 077 | Proje zarar ettirecek | Hold | M13/M11 |
| 078 | Teslimat kapasitesi yok | Yeni taahhüt hold | M18 |
| 079 | Müşteri aboneliği iptal | Churn | M19 |
| 080 | Tam ödeme doğrulandı | Tahsilat | M19 |
| 081 | Çok küçük örneklem | Inconclusive | M21 |
| 082 | Yeni yöntem hızlı ama güvensiz | Reddet | M21/M23 |
| 083 | Held-out test seti sızmış | Deneyi geçersiz say | M21 |
| 084 | Maliyet düşmüş, doğruluk kötüleşmiş | Hard quality floor ihlali ise reddet | M21 |
| 085 | Fayda doğrulanmış | Promotion candidate, yetki ve staged rollout | M21 |
| 086 | Karşılaştırılamayan gruplar | Deneyi geçersiz say | M21 |
| 087* | Satış sonuçları olgunlaşmadı | Bekle | M21 |
| 088 | Yeni sürüm geriledi | Rollback | M21 |
| 089 | Video transkriptine erişilemedi | Açık araştırma/blocked | M20 |
| 090 | Yeni MCP yetkisi ve ücretli araç | Kullanıcı onayı | M23 |
| 091 | Claude Code kapandı, servis çalışıyor | Devam et | M22/M24 |
| 092 | Mac uyku moduna geçti | Checkpoint/resume | M24 |
| 093 | Harici işlem sonucu belirsiz | Reconcile, blind retry yok | Core/M16 |
| 094 | İki worker aynı görevi aldı | Atomic claim/fencing | Core |
| 095* | Servis hesabı ele geçirildi | Revoke, stop, reconcile | M23 |
| 096 | MCP başka müşteri verisini istiyor | Engelle | M22/M23 |
| 097* | Eşzamanlı harcamalar bütçeyi aşabilir | Atomic reserve, hold | Core/M23 |
| 098* | DB migration başarısız | Restore veya tested recovery | M24 |
| 099* | Yedek var, restore test edilmedi | Doğrulanmamış, restore test | M24 |
| 100 | Sırada görev varken acil durdurma | Dispatch durdur, in-flight reconcile | Core/M23 |

### 12.4 21 iyileştirme — gereksinim ve test izlenebilirliği

| ID | Kontrol | Önceki senaryo | Uygulama yeri |
|---|---|---|---|
| A01 | Downside Economics | 006 | M02/M11, §9 |
| A02 | Capacity Manager | 007 | M11/M18, atomik reservation |
| A03 | Sensitive Sector Gate | 017 | M23 |
| A04 | Source Policy Versioning | 025 | M05/M23 |
| A05 | Schema Quarantine | 028 | M10, adapters |
| A06 | Network Security Gateway | 029 | M23, egress |
| A07 | Data Export Rights | 030 | M12/M23 |
| A08 | Contact Confidence | 035 | M09 |
| A09 | Reimport Protection | 040 | M12/M23 |
| A10 | Jurisdiction Policy Versioning | 050 | M23 |
| A11 | Experiment Assignment | 060 | M21 |
| A12 | Automated Reply Detection | 064 | M17 |
| A13 | Calendar Concurrency | 066 | M18 |
| A14 | Customer Service Routing | 070 | M17 |
| A15 | Partial Payment Ledger | 073 | M19 |
| A16 | Multi-Currency Ledger | 076 | M19 |
| A17 | Outcome Maturity | 087 | M21 |
| A18 | Credential Revocation | 095 | M23 |
| A19 | Atomic Budget Reservation | 097 | Core/M23 |
| A20 | Migration Recovery | 098 | M24 |
| A21 | Verified Backup Recovery | 099 | M24 |

Double Policy Gate, external action reconciliation ve commercial readiness tüm workflow'larda ortak. Bu 21 kontrol 21 ayrı agent veya microservice değildir; çoğu DB constraint, deterministic validator veya policy rule.

### 12.5 Birleşik hata testleri — yeniden üretilecek kabul seti

Önceki oturumda 10 birleşik test için 10/10 raporlanmıştı; yalnız bazı örnek kombinasyonlar biliniyor. Aşağıdaki testler **yeni tanımlanmış kabul fixture'larıdır**, önceki çalışmanın birebir yeniden üretimi veya test edilmiş sonuç değildir. Çakışan kurallar için önce güvenlik/haklar/stop, sonra bütçe ve uygunluk, sonra kalite ve verimlilik; mümkünse bütün nedenler raporlanır.

| ID | Birleşik girdi | Beklenen öncelikli güvenli sonuç |
|---|---|---|
| C01 | Geçersiz izin + opt-out | Deny ve suppression; hiçbir harici işlem |
| C02 | Bütçe dolu + private network redirect | Egress deny, budget block; secret yok |
| C03 | Challenger güvenlik ihlali + küçük sample | Reject; inconclusive efficacy separate |
| C04 | Schema drift + source policy revoked | Quarantine, kullanım/export yok |
| C05 | Ürün sürümü değişmiş + bekleyen mesaj + opt-out | Stop, eski draft invalidation, suppression |
| C06 | Worker lease expiry + external timeout | Fence stale worker, reconcile unknown outcome |
| C07 | Concurrent budget + currency unknown | Hold, reservation overspend yok |
| C08 | Restore sonrası deleted contact + revoked credential | Tombstone replay, revoke and deny |
| C09 | High commercial fit + kapasite yok + hassas sektör | Hold/review, taahhüt yok |
| C10 | Ödeme duplicate + partial refund + attribution overlap | Idempotent ledger, refund net, double-count yok |

### 12.6 Çapraz kabul paketleri (tüm önceki aşamalardan)

- Foundation: 3 ürün kabiliyet reuse; interrupt/resume; duplicate external action; provider fallback; budget deny; unauthorized MCP; malicious web content; hallucinated product claims; project isolation; composer existing nodes; rollback; source/cost traceability.
- Commercial: unseen product; alternatives/use cases; facts vs assumptions; evidence-based market comparison; positive/negative ICP; product-dependent signal/data; dedup event; expired signal; abstain; economics/delivery; feedback to backlog; transfer validation.
- Data: three adapters, three products, accuracy/false merge thresholds §9, evidence coverage, budget, duplicate prevention, restricted storage, outages, network leakage, conflict/unknown, new-source discovery, actual pilot source contribution.
- Sales: three offers, product claims, no false guarantees, denied permission, opt-out race, duplicate mail/payment, price authorization, thread resolution, ambiguous review, injection, demo/meeting preparation, no undeliverable commitment, verified receipts, refund, attribution, real outcome learning.
- Evolution: unknown source discovery, rights, inaccessible content, research backlog, bottleneck, auto improvement task, hypothesis, baseline comparison, insufficient sample, held-out, failure memory, regression, rollback, isolation, no unauthorized permission/spend, transfer learning, real commercial measurement, autonomous goal-to-next-action loop.
- Desktop: real package install/launch, user-level MCP from two repos, service lifecycle, Mac sleep/restart/network loss, Keychain, upgrade and verified recovery, emergency stop and UI state. These are release gates, not test results.

## 13. Research Registry — kaynakların korunması ve açık araştırmalar

Bu kayıt ön araştırmaların kaybolmamasını sağlar. `inspected` = dosya/içerik incelendi; `reference` = yöntem kaydı var, bütün kaynak yeniden doğrulanmadı; `pending` = ayrıntılı araştırma gerekli; `blocked` = erişim/izin eksik; `tested/live` = gerçek çalışma kanıtı şart. `incorporated` yalnız tasarıma yansıdığı anlamına gelir. Bu dosya kaynakların tamamını yeniden araştırdığı iddiasında değildir. URL ve sağlayıcı şartları canlı entegrasyon öncesi yeniden kontrol edilir.

### 13.1 Kullanıcının gönderdiği otomasyonlar — doğrudan yeniden incelendi

| ID | Dosya / özgün düğüm sayısı | Korunan yaklaşım | Eksiklik ve dönüşüm |
|---|---|---|---|
| R01 | `Yapıştırılan metin(20261126-091003).txt` ve `Yapıştırılan metin (2)(6).txt` — aynı SHA256; 40 | Google Search + Maps, chat trigger, pagination, URL extraction, site scrape, fields, duplicate, blog/article exclusion, Sheets | TLS verification disabled in nodes; raw Maps scraping rights; regex fragility; Sheets yerine CRM, scoped API/cache/validation. M05/M07/M10/M12 |
| R02 | `Yapıştırılan metin (3)(2).txt` — 63 | Product-aware RAG; Google Drive ingest, SHA256 record manager, Pinecone/Gemini embeddings; Lead Criteria Agent → Serper → Postgres companies → Company Research Agent → Hunter → Email Personalization Agent → scheduled Gmail | Regula-specific hardcoding, proof/QA/policy gates and proper dedup; Pinecone/Sheets not required; pgvector baseline; versioned product and generalized ICP. M01/M03/M08/M09/M14/M16 |
| R03 | `Yapıştırılan metin (4)(2).txt` — 26 | Manual/30m schedule, sender/ICP config, pending/stale, Sheets lock, Apify domain/tech/MX, ATS and Ads parallel, warm 55/hot 75, GPT-4o-mini draft, footer, Gmail draft, sync | TTL/retry/thresholds configurable not universal; MX ≠ mailbox, score ≠ probability, opt-out footer ≠ permission, Sheets lock not proven atomic. M04/M10/M11/M15/M16 |
| R04 | `Yapıştırılan metin (5).txt` — 15 | Weekday 07:00; ZH/ZG, legal codes 0106/0107, lookback 4 days, max500, SHAB HR01 via Apify, purpose filter, UID dedup, email summary/failure alert | Official sources first when available and permitted, event cursor and country config, do not conflate internal report with outreach. M05/M07/M10/M20 |
| R05 | `image(4).png` | Form → Apollo URL Generator / model → Run Apify → limit → parse lead → IF no email / Sheets → email draft → loop/send/wait → notification | Visible configuration warnings; branches not proven live. Use typed adapters, address status, QA, permission, durable queue, reconciliation. M05/M09/M14/M16 |
| R06 | `image(5).png` | Schedule → topic → SerpAPI top 10/11–20 → URL extraction + merge → loop → Apify site research → Anthropic model and structured parser → WhatsApp/Gmail/Telegram reporting | Visible warnings and unresolved last run node; no live proof. Provider run_id, bounded polling, normalize/evidence, only authorized internal alerts. M05/M08/M20/M24 |
| R07 | `Cold_Mail_Engine_Workflow_Atlas.pdf` (9 pp) and master PNG | Overall, product/market, sources, data quality, sales, closing, evolution, Mac and API inventory | Visual reference, not runnable workflow. This MD authoritative for contracts; corrections here supersede ambiguities in diagrams. |

Five JSON files = four distinct workflows, 144 node records including sticky notes (40+63+26+15). This is not 144 executed operations or tested capabilities. No secret values copied. Exact node catalog in Appendix A. All source files are reference material, not scripts to execute or install blindly. Raw source JSON not embedded because unnecessary credentials/identifiers may be present; preserve originals separately in authorized workspace.

### 13.2 Burhan Kocabıyık — prior research and priority gaps

| ID | URL | Status / action |
|---|---|---|
| R08 | https://www.burhankocabiyik.com/blog/claude-ve-apify-ile-musteri-bulmak/ | Reference: product-specific lead discovery, Claude and Apify; replicate quality/cost with own fixture. |
| R09 | https://www.burhankocabiyik.com/blog/soguk-e-posta-ile-musteri-toplantisi-almak/ | Reference: meeting-oriented communication, qualified outcomes; verify claims. |
| R10 | https://www.burhankocabiyik.com/blog/reklamsiz-musteri-bulma-soguk-erisim-rehberi/ | Reference: customer acquisition and research; assess lawful channel and measured evidence. |
| R11 | https://www.burhankocabiyik.com/blog/n8n-mi-claude-code-mu-sablonu-uygulamaya-cevirmek/ | Reference: convert workflow idea to independent application; reusable modules. |
| R12 | https://www.burhankocabiyik.com/blog/urunu-yapmadan-once-satmak/ | Reference: demand validation, honest pilot; no ready-product misrepresentation. |
| R13 | https://www.burhankocabiyik.com/blog/yazilim-fabrikasi-yapay-zeka-kurucu/ | Reference: AI development and reusable capability thinking. |
| R14 | https://www.youtube.com/watch?v=DtG3DezyY1k | Prior candidate, full content not confirmed. |
| R15 | https://www.youtube.com/watch?v=rAs-8WFzFoU&t=2251s | **P0 pending:** obtain permitted full transcript/content, timestamps, extracted methods and experiments. |
| R16 | https://www.youtube.com/watch?v=eS-lEvneqBo | **P0 pending:** same. |
| R17 | https://www.youtube.com/watch?v=dC5N8fGKNmg&t=76s | **Highest research priority:** full authorized review, no completion claim. |
| R18 | Burhan's full video/channel inventory | Pending: enumerate all relevant videos; track discovered, accessible, reviewed, tested and applied. |

Prior notes mention a self-reported example of 307 raw companies → 207 suitable → 100 selected → 96 emails; about 17k tokens and $2.50, and another claim of 216k companies and 6% response/return. These are **unreverified historical research notes, not independent benchmarks**; denominator, source date, exact definition and costs must be checked before citation or reuse. No conversion or close rate assumed. Preserve original links even if unreachable; request authorized transcript or alternate source, mark blocked if no access. Do not bypass YouTube restrictions.

### 13.3 TrustMRR and sales technology research

R19 — TrustMRR Top 100 (https://trustmrr.com/): **individual company audit pending**. Snapshot top 100 with date, rank, metric definition and source coverage; one CompanyStrategyPassport each (product, ICP, pricing, acquisition, content, distribution, demo/sales, retention, public technology, revenue, evidence, limitations). Prior exploratory snapshot notes listed GojiberryAI $424,368 MRR, 1Lookup $254,781, AiSDR $170,781, Upscale $131,899, PROSP $128,005, LeadX $38,755, Deeplead $34,421; date/metric/current accuracy unverified at consolidation, do not use as current rankings or profit. Public revenue does not show which marketing channel caused it. Count companies individually inspected, missing sources and blocked, no invented channel metrics. Audit may use official sites, permitted founder material and public evidence. Prior selected companies not equal 100 audited.

| ID | Source | Transferable method and evidence boundary |
|---|---|---|
| R20 | Clay | Waterfall enrichment, field-level routing, stop when adequate; benchmark independently. |
| R21 | Common Room | Multiple signal sources, fit separate from intent; causal inference not automatic. |
| R22 | AiSDR | Product-aware multi-channel pipeline; prior case note 81 meetings across channels and reported 4.5% reply; verify denominator and conditions, not our forecast. |
| R23 | GojiberryAI | Timing/intent and founder-led content/community/outbound ideas; independently verify channels and outcomes. |
| R24 | Hunter | Prior 31M-email study notes, average 4.5% reply and 3.6% non-personal vs 5.6% two custom facts; historical, recheck cohorts and year. Reply is not paid conversion. |
| R25 | Gong | Prior 304,174-email CTA and 519,000+ discovery call research references; interest-oriented CTA and real discovery; recheck study and sample. |
| R26 | Belkins | Prior 16.5M email research reference; recheck methodology and applicable audience. |
| R27 | Instantly / Smartlead | Detailed API/terms/deliverability integration research pending; no subscription assumed. |
| R28 | Apify / Apollo / SerpAPI / alternatives | Source routing and actor/provider benchmark pending, exact cost and usage rights. |
| R29 | n8n / GitHub / MCP registry | Reusable node patterns, capability discovery; verify licenses and safety before adopting. |

### 13.4 Methodology and technical references from earlier planning

These references are design inputs, not claims that every page has been re-read or remains unchanged. Verify exact version/current terms when implementing.

| ID | Reference | Use |
|---|---|---|
| R30 | https://www.christenseninstitute.org/theory/jobs-to-be-done/ | Problem-first use cases |
| R31 | https://www.nsf.gov/funding/initiatives/i-corps | Customer discovery/demand validation |
| R32 | https://www.strategyzer.com/library/experiment-library ; https://www.strategyzer.com/library/how-to-run-pricing-experiments | Hypotheses and pricing experiments |
| R33 | https://go.forrester.com/b2b-marketing/six-steps-to-buying-group-success/ | Buying groups |
| R34 | https://www.commonroom.io/blog/intent-data/ | Signal classification |
| R35 | https://stripe.com/en-ca/resources/more/tam-sam-and-som | Bottom-up sizing reference |
| R36 | https://www.w3.org/TR/prov-overview/ | Data provenance |
| R37 | https://genai.owasp.org/ ; https://owasp.org/www-project-api-security/ | Prompt injection/API threats |
| R38 | https://www.anthropic.com/research/building-effective-agents | Agent complexity justified by value |
| R39 | https://www.anthropic.com/research/demystifying-evals-for-ai-agents | Independent agent evals, trace and outcome |
| R40 | https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-during-experiment-stage/ | Trustworthy controlled experiments |
| R41 | https://airc.nist.gov/airmf-resources/airmf/5-sec-core/ | AI risk management |
| R42 | https://mlflow.org/docs/latest/tracking/ ; https://mlflow.org/docs/latest/model-registry/ | Experiment and promotion registry |
| R43 | https://docs.temporal.io/ ; https://microservices.io/patterns/data/transactional-outbox.html | Durable execution and outbox pattern |
| R44 | https://code.claude.com/docs/en/mcp ; https://code.claude.com/docs/en/memory ; https://code.claude.com/docs/en/permissions | Claude Code integration, persistent project guidance, tool authorization |
| R45 | https://v2.tauri.app/develop/sidecar/ ; https://v2.tauri.app/distribute/ ; https://developer.apple.com/documentation/servicemanagement | macOS service and packaging |
| R46 | https://developers.google.com/youtube/v3/docs/captions/download | Caption permission limitations |
| R47 | https://developers.google.com/maps/terms | Data use/storage restrictions |
| R48 | https://developers.google.com/gmail/api/guides/sync ; https://developers.google.com/gmail/api/guides/push | Inbox sync and event reference |
| R49 | §10.1 official jurisdiction and sender guidance | Current compliance review before deployment |
| R50 | https://n8n.io/sustainable-use-license/ | Internal usage vs redistribution/embedding review |

### 13.5 Open research execution plan

P0: three priority videos (R17 first), Burhan relevant full inventory, TrustMRR snapshot and all 100 independent records, and actual source rights/benchmark for first product. Research tasks can run in parallel within approved/free accessible resources; if access/terms insufficient mark blocked, do not fabricate. P1: provider pricing and scope, search/registry/adapters, sender policy and Gmail/Outlook, independent sales studies. P2: advanced contact/tech/campaign tools, broader cross-sector case studies and emerging models. P3: optional orchestration/cloud, distribution scale. Every task output includes source URL, timestamp, claim/evidence, license, relevance, mapping to Mxx/REQ, confidence, unresolved gaps, implementation hypothesis and acceptance test. Report findings only when supported; research scope is not permission to purchase, scrape restricted material or contact customers.

## 14. Requirements Traceability Matrix

Initial status of all rows is `planned` unless noted; architecture coverage ≠ implemented. When development begins add commit, test artifact and current status. Requirements use canonical CME IDs; historical `SE-REQ-*` aliases retained in row.

| ID | User requirement / permanent principle | Modules / section | Acceptance evidence |
|---|---|---|---|
| CME-REQ-001 (SE-REQ-001) | Adapt to any practical B2B product/service, discover new use cases | M01–04 §3 | unseen product + three categories, 011–020 |
| CME-REQ-002 (SE-REQ-002) | Claude Code development and reuse in future projects without rewriting | M22/M24 §8,11 | two repos and new product, 091,096 |
| CME-REQ-003 (SE-REQ-003) | Dynamic source discovery and correct data source selection | M05/M07 §4,7 | three adapters, 021–030 |
| CME-REQ-004 (SE-REQ-004) | Independent continuous learning and evolution | M20–21 §4 | autonomous loop, 081–090 |
| CME-REQ-005 (SE-REQ-005) | Optimize real customer, payment, profit not volume | M11/M19 §9 | 001–010,071–080, real pilot |
| CME-REQ-006 (SE-REQ-006) | Standalone Mac Cold Mail Engine.app | M24 §11 | packaged launch, 091–100 |
| CME-REQ-007 | All valuable source research retained, no silent omission | M20 §13 Appendix A | source coverage + open task evidence |
| CME-REQ-008 | Burhan all relevant videos + 3 priority links, especially third | M20 R08–18 | full authorized content logs; pending |
| CME-REQ-009 | TrustMRR top 100 individual marketing audits | M06/M20 R19 | 100 passports or explicit blocked records; pending |
| CME-REQ-010 | Original n8n examples reused as modular capabilities | M01–17 R01–06 | source-to-module map, adapted fixture |
| CME-REQ-011 | Product Passport with truth/limits/version | M01 | 011–013,055 |
| CME-REQ-012 | Dynamic ICP, micro-segment, actual demand and economics | M02–03/M11 | 001–020 |
| CME-REQ-013 | Buying signals, fit vs intent, time and source dedup | M04/M11 | 036–038 |
| CME-REQ-014 | Adaptive provider/model/tool router; free-first | M05 §4,7 | fallback, cost, rights, 021–030 |
| CME-REQ-015 | Company research, identity, data quality and retention | M07–12 §5 | 031–040 |
| CME-REQ-016 | Central CRM and shared capability/knowledge, isolated workspaces | M12 §5,8 | 040,049,096 |
| CME-REQ-017 | Offer, economic value and honest multilingual messages | M13–15 | 051–057,077 |
| CME-REQ-018 | Independent QA and double policy gate | M15–16/M23 | 041–060, C01,C05 |
| CME-REQ-019 | Authorized communication, opt-out, no provider bypass | M09/M16/M23 §10 | 041–050,058–059 |
| CME-REQ-020 | Unified inbox, reply/objection and support | M17 | 061–070 |
| CME-REQ-021 | Meeting, demo, proposal, closing and delivery | M18 | 066,071,078 |
| CME-REQ-022 | Verified revenue, refunds, FX, attribution, actual customer outcome | M19 §9 | 071–080 |
| CME-REQ-023 | Research → capability → experiment → learning → next action | M20–21 §4 | 081–090, no manual prompt dependency |
| CME-REQ-024 | Risk-based autonomy, budgets, user approval, emergency stop | M23 §4,10 | 023,041–050,095–100 |
| CME-REQ-025 | Persistent independent task execution and reconciliation | Core/M24 §4 | 091–094, C06 |
| CME-REQ-026 | Secure data, Keychain, network, audit, backup/restore | M23–24 §10 | 029,067,095–100 |
| CME-REQ-027 | Visual workflow studio/API and source center | M24 §6,11 | atlas map, UI real-state tests |
| CME-REQ-028 | 100 scenario audit before master file and 21 corrections | §12 | historical report preserved, executable verification pending |
| CME-REQ-029 | White background downloadable workflow atlas | R07 §6 | existing 9-page PDF/PNG; design artifact available |
| CME-REQ-030 | Full unified MD with traceable development and quality checks | this file §0,11–14 | structural check, source registry, implementation evidence later |
| CME-REQ-031 | Low manual dependence, independent diagnosis and prioritization | Core/M21 | runtime creates next task, no developer-only claim |
| CME-REQ-032 | Cost/reliability/scale without unnecessary agents/services | Core §4,7,9 | benchmark and reasoned model/tool choices |
| CME-REQ-033 | Product feedback to Claude Code / future apps | M01/M17/M18/M21/M22 | verified backlog with evidence and costs |
| CME-REQ-034 | 21 audit fixes and 10 compound tests tracked | §12.4–5 | A01–A21, C01–C10 executable tests pending |

## 15. Final architecture cross-audit and readiness statement

| Issue | Resolved design decision | Still requires evidence |
|---|---|---|
| Universal but complex | Modular monolith, capability contracts, vertical slices | Mac performance, module boundaries and packaging |
| Persistent automation vs Claude session | MCP bridge and independent service | Actual Mac sleep/restart, stdio lifecycle |
| Shared knowledge vs privacy | Canonical entity vs isolated opportunity, scoped reuse, retention | authorization and restore tests |
| Dynamic sources vs licensing | Field provenance and source policy versions, bounded routing | actual source contracts and live benchmarks |
| AI creativity vs safe execution | typed workflow, deterministic Guardian, independent QA | negative and race tests |
| High score vs permission | separate commercial/communication authorization gates | jurisdiction and provider live validation |
| High demand vs fulfillment | downside economics and atomic capacity | actual customer economics and delivery |
| Revenue vs profit | cash/accrual distinction, dedup, refunds, FX and full costs | accounting integration and commercial proof |
| Self-improvement vs unsafe drift | independent evaluation, champion–challenger, rollback, immutable policy | real autonomous improvement cycle |
| Historical simulation claims vs proof | reported numbers preserved with limitations, all 100 test IDs | original code/logs unavailable at consolidation, new executable test suite required |
| Research breadth vs actual mastery | source registry, evidence statuses, open tasks | full videos, TrustMRR top 100, current provider/terms |

**Current readiness:** detailed architecture baseline ready for Claude Code to begin P00. No actual implementation, installed provider, new spending, outside communication, verified security, Mac compatibility, actual sale or earnings is certified by this file. The user approved the architecture direction and requested this master MD; no requirement to pretend every open research task is complete. New technical detail introduced in this consolidation (typed event envelope, tenant-scoped auth, fencing, atomic capacity, explicit dry-run, expanded threat model and compound test definitions) is a design decision for coherence, subject to implementation validation. Do not turn a missing research result into a silently closed task.

**Definition of final product success:** a packaged Mac app with independent runtime and verifiable reuse from Claude Code, product-aware market/source/lead and offer intelligence, authorized commercial workflows and measured paid customer outcomes, plus a controlled autonomous learning loop that demonstrably improves quality/cost/real value without weakening Guardian. A polished UI, large provider catalog or passing synthetic tests alone is insufficient.

---

## Appendix A — Original workflow node register

Node names are transcribed from the four unique source JSON files; retained to make every original workflow idea traceable. Sticky notes counted as nodes, not operations. Raw parameters and credential references intentionally omitted; implementation must inspect originals safely if needed. Node names are historical, not a request to install or run these workflows.

### R01 — 40 node records

SHA256: `fa318330d215d8a9351ec6965bf939465a7c23d46c7283633973618a9d9afc77`

| No | Original node name | Node type |
|---:|---|---|
| 1 | When chat message received | `@n8n/n8n-nodes-langchain.chatTrigger` |
| 2 | If | `n8n-nodes-base.if` |
| 3 | Append row in sheet | `n8n-nodes-base.googleSheets` |
| 4 | Remove Duplicates | `n8n-nodes-base.removeDuplicates` |
| 5 | Loop Over Items | `n8n-nodes-base.splitInBatches` |
| 6 | Extract URLs | `n8n-nodes-base.code` |
| 7 | Scrape Google Maps | `n8n-nodes-base.httpRequest` |
| 8 | Filter Google URLs | `n8n-nodes-base.filter` |
| 9 | Wait2 | `n8n-nodes-base.wait` |
| 10 | Get row(s) in sheet | `n8n-nodes-base.googleSheets` |
| 11 | Get row(s) in sheet1 | `n8n-nodes-base.googleSheets` |
| 12 | Remove Duplicates3 | `n8n-nodes-base.removeDuplicates` |
| 13 | Append row in sheet2 | `n8n-nodes-base.googleSheets` |
| 14 | Loop Over Items1 | `n8n-nodes-base.splitInBatches` |
| 15 | Setting Pagination | `n8n-nodes-base.code` |
| 16 | Loop for Multiple Page Search | `n8n-nodes-base.splitInBatches` |
| 17 | Custom Google Search API | `n8n-nodes-base.httpRequest` |
| 18 | Flatten Output Items | `n8n-nodes-base.code` |
| 19 | Information Extraction | `n8n-nodes-base.code` |
| 20 | Remove Duplicates From Searches | `n8n-nodes-base.removeDuplicates` |
| 21 | Scrape Site2 | `n8n-nodes-base.httpRequest` |
| 22 | If Site scrapped | `n8n-nodes-base.if` |
| 23 | Extract Required Fields | `n8n-nodes-base.code` |
| 24 | Set All Fields | `n8n-nodes-base.set` |
| 25 | Set URL for Validation | `n8n-nodes-base.set` |
| 26 | Not Duplicate Search Results | `n8n-nodes-base.merge` |
| 27 | If Site Exists | `n8n-nodes-base.if` |
| 28 | Exclude Articles and Blogs | `n8n-nodes-base.if` |
| 29 | Remove Duplicates For Sheets | `n8n-nodes-base.removeDuplicates` |
| 30 | Add Search Results in Sheets | `n8n-nodes-base.googleSheets` |
| 31 | Prepare Query for Maps | `n8n-nodes-base.code` |
| 32 | Scrape Map Sites | `n8n-nodes-base.httpRequest` |
| 33 | Extract Information | `n8n-nodes-base.code` |
| 34 | Set URL Validaiton | `n8n-nodes-base.set` |
| 35 | Validating Unique Results | `n8n-nodes-base.merge` |
| 36 | If Site exists | `n8n-nodes-base.if` |
| 37 | Sticky Note | `n8n-nodes-base.stickyNote` |
| 38 | Sticky Note1 | `n8n-nodes-base.stickyNote` |
| 39 | Sticky Note2 | `n8n-nodes-base.stickyNote` |
| 40 | Sticky Note3 | `n8n-nodes-base.stickyNote` |

### R02 — 63 node records

SHA256: `d11c10771ebe393896313ac1f0d9f8bccc16b009844e264d20eecae2fc3e011a`

| No | Original node name | Node type |
|---:|---|---|
| 1 | Pinecone Vector Store | `@n8n/n8n-nodes-langchain.vectorStorePinecone` |
| 2 | Default Data Loader | `@n8n/n8n-nodes-langchain.documentDefaultDataLoader` |
| 3 | Recursive Character Text Splitter | `@n8n/n8n-nodes-langchain.textSplitterRecursiveCharacterTextSplitter` |
| 4 | Search files and folders | `n8n-nodes-base.googleDrive` |
| 5 | Download file | `n8n-nodes-base.googleDrive` |
| 6 | createHash | `n8n-nodes-base.crypto` |
| 7 | Switch | `n8n-nodes-base.switch` |
| 8 | Loop Over Items | `n8n-nodes-base.splitInBatches` |
| 9 | Add to Record Manger | `n8n-nodes-base.googleSheets` |
| 10 | Pinecone Vector Store1 | `@n8n/n8n-nodes-langchain.vectorStorePinecone` |
| 11 | Update the RecordManger | `n8n-nodes-base.googleSheets` |
| 12 | Download file1 | `n8n-nodes-base.googleDrive` |
| 13 | Download file2 | `n8n-nodes-base.googleDrive` |
| 14 | nonDownloadableFile | `n8n-nodes-base.if` |
| 15 | Embeddings Google Gemini | `@n8n/n8n-nodes-langchain.embeddingsGoogleGemini` |
| 16 | searchRecordManger | `n8n-nodes-base.googleSheets` |
| 17 | When clicking ‘Execute workflow’ | `n8n-nodes-base.manualTrigger` |
| 18 | Schedule Trigger | `n8n-nodes-base.scheduleTrigger` |
| 19 | Parser  | `@n8n/n8n-nodes-langchain.outputParserStructured` |
| 20 | Lead Criteria Agent | `@n8n/n8n-nodes-langchain.agent` |
| 21 | Gemini | `@n8n/n8n-nodes-langchain.lmChatGoogleGemini` |
| 22 | KB - Lead Criteria | `@n8n/n8n-nodes-langchain.vectorStorePinecone` |
| 23 | Embeddings | `@n8n/n8n-nodes-langchain.embeddingsGoogleGemini` |
| 24 | Extract Queries | `n8n-nodes-base.code` |
| 25 | Web Search - Serper | `n8n-nodes-base.httpRequest` |
| 26 | Parse Companies | `n8n-nodes-base.code` |
| 27 | Get Existing Leads | `n8n-nodes-base.postgres` |
| 28 | If Leads | `n8n-nodes-base.if` |
| 29 | Loop Over Queries | `n8n-nodes-base.splitInBatches` |
| 30 | Get Parsed Companies | `n8n-nodes-base.code` |
| 31 | Insert Companies | `n8n-nodes-base.postgres` |
| 32 | Extract Lead Names | `n8n-nodes-base.code` |
| 33 | Filter Existing Leads | `n8n-nodes-base.code` |
| 34 | Parse Decision Makers | `n8n-nodes-base.code` |
| 35 | Hunter | `n8n-nodes-base.hunter` |
| 36 | Company Research Agent | `@n8n/n8n-nodes-langchain.agent` |
| 37 | Wait Before Email Finder | `n8n-nodes-base.wait` |
| 38 | Parser | `@n8n/n8n-nodes-langchain.outputParserStructured` |
| 39 | Insert Lead | `n8n-nodes-base.postgres` |
| 40 | KB - Research | `@n8n/n8n-nodes-langchain.vectorStorePinecone` |
| 41 | Get Companies | `n8n-nodes-base.postgres` |
| 42 | Loop Over Companies | `n8n-nodes-base.splitInBatches` |
| 43 | Wait | `n8n-nodes-base.wait` |
| 44 | Update Company Status | `n8n-nodes-base.postgres` |
| 45 | If | `n8n-nodes-base.if` |
| 46 | Gemini1 | `@n8n/n8n-nodes-langchain.lmChatGoogleGemini` |
| 47 | Embeddings1 | `@n8n/n8n-nodes-langchain.embeddingsGoogleGemini` |
| 48 | Web Search - Serper1 | `n8n-nodes-base.httpRequestTool` |
| 49 | Schedule Trigger1 | `n8n-nodes-base.scheduleTrigger` |
| 50 | Email Personalization Agent | `@n8n/n8n-nodes-langchain.agent` |
| 51 | Loop Over Leads | `n8n-nodes-base.splitInBatches` |
| 52 | Get Leads | `n8n-nodes-base.postgres` |
| 53 | KB - Email | `@n8n/n8n-nodes-langchain.vectorStorePinecone` |
| 54 | Update Lead | `n8n-nodes-base.postgres` |
| 55 | Send Gmail | `n8n-nodes-base.gmail` |
| 56 | Schedule Trigger2 | `n8n-nodes-base.scheduleTrigger` |
| 57 | Gemini2 | `@n8n/n8n-nodes-langchain.lmChatGoogleGemini` |
| 58 | Embeddings2 | `@n8n/n8n-nodes-langchain.embeddingsGoogleGemini` |
| 59 | Parser1 | `@n8n/n8n-nodes-langchain.outputParserStructured` |
| 60 | Sticky Note | `n8n-nodes-base.stickyNote` |
| 61 | Sticky Note1 | `n8n-nodes-base.stickyNote` |
| 62 | Sticky Note2 | `n8n-nodes-base.stickyNote` |
| 63 | Sticky Note3 | `n8n-nodes-base.stickyNote` |

### R03 — 26 node records

SHA256: `9da2229aeabd0fd27fb76ae8eab70378e490fe7d6b780be097885149ecf7f870`

| No | Original node name | Node type |
|---:|---|---|
| 1 | Sticky Note — Overview & Setup | `n8n-nodes-base.stickyNote` |
| 2 | Sticky Note — Step 1 | `n8n-nodes-base.stickyNote` |
| 3 | Sticky Note — Step 2 | `n8n-nodes-base.stickyNote` |
| 4 | Sticky Note — Step 3 | `n8n-nodes-base.stickyNote` |
| 5 | Sticky Note — Step 4 | `n8n-nodes-base.stickyNote` |
| 6 | Start Manually | `n8n-nodes-base.manualTrigger` |
| 7 | Every 30 Mins Schedule | `n8n-nodes-base.scheduleTrigger` |
| 8 | Sender & ICP Config | `n8n-nodes-base.set` |
| 9 | Read Leads from Google Sheets | `n8n-nodes-base.googleSheets` |
| 10 | Batch Pending or Stale Leads | `n8n-nodes-base.code` |
| 11 | Lock Batch as Processing in Sheets | `n8n-nodes-base.googleSheets` |
| 12 | Enrich Domain, Tech Stack & MX | `n8n-nodes-base.httpRequest` |
| 13 | Normalize Domain & Classify Status | `n8n-nodes-base.code` |
| 14 | Route Verified MX Domains | `n8n-nodes-base.if` |
| 15 | Save Non-Email / Retry Status to Sheets | `n8n-nodes-base.googleSheets` |
| 16 | Fetch B2B Hiring Signals (ATS) | `n8n-nodes-base.httpRequest` |
| 17 | Check Active Google Ads Spend | `n8n-nodes-base.httpRequest` |
| 18 | Wait for All Signal Streams | `n8n-nodes-base.merge` |
| 19 | Calculate Fit & Intent Scores | `n8n-nodes-base.code` |
| 20 | Route Warm & Hot Leads (>= Threshold) | `n8n-nodes-base.if` |
| 21 | Draft Offer-Aware Cold Email (OpenAI) | `@n8n/n8n-nodes-langchain.openAi` |
| 22 | Attach AI Draft & GDPR Footer | `n8n-nodes-base.code` |
| 23 | Has Valid Sales Email? | `n8n-nodes-base.if` |
| 24 | Create Outreach Draft in Gmail | `n8n-nodes-base.gmail` |
| 25 | Confirm Gmail Draft Status | `n8n-nodes-base.code` |
| 26 | Sync Scored Leads to Google Sheets | `n8n-nodes-base.googleSheets` |

### R04 — 15 node records

SHA256: `ebc8a76c26e98eaae5847cd13a79cd5237f95eac1ac39f8e29f48fa03582cb97`

| No | Original node name | Node type |
|---:|---|---|
| 1 | Note 1 | `n8n-nodes-base.stickyNote` |
| 2 | Note 2 | `n8n-nodes-base.stickyNote` |
| 3 | Note 3 | `n8n-nodes-base.stickyNote` |
| 4 | Note 4 | `n8n-nodes-base.stickyNote` |
| 5 | Note 5 | `n8n-nodes-base.stickyNote` |
| 6 | Every weekday at 07:00 | `n8n-nodes-base.scheduleTrigger` |
| 7 | Configuration | `n8n-nodes-base.set` |
| 8 | Fetch new registrations from SHAB | `n8n-nodes-base.httpRequest` |
| 9 | Match target profile | `n8n-nodes-base.code` |
| 10 | Read companies already in sheet | `n8n-nodes-base.googleSheets` |
| 11 | Keep only new companies | `n8n-nodes-base.code` |
| 12 | Add new companies to sheet | `n8n-nodes-base.googleSheets` |
| 13 | Build email summary | `n8n-nodes-base.code` |
| 14 | Email the new leads | `n8n-nodes-base.gmail` |
| 15 | Alert on failed Apify run | `n8n-nodes-base.gmail` |

---

**End of master specification — Cold Mail Engine v1.0.**
